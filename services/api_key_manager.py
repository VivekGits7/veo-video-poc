"""Centralized API key manager for Google Gemini with automatic rotation."""

import threading
from typing import Optional

from google import genai

from config import settings
from logger import get_logger

logger = get_logger(__name__)


def is_resource_exhausted_error(error: Exception) -> bool:
    """Check if an error is a RESOURCE_EXHAUSTED quota error."""
    error_str = str(error).upper()
    return "RESOURCE_EXHAUSTED" in error_str


def is_internal_server_error(error: Exception) -> bool:
    """Check if an error is a Google API internal server error (code 13)."""
    error_str = str(error)
    return "'code': 13" in error_str or "'code':13" in error_str


def is_model_overloaded_error(error: Exception) -> bool:
    """Check if an error is a model overloaded error."""
    error_str = str(error).upper()
    return "OVERLOADED" in error_str


class ApiKeyManager:
    """Thread-safe singleton manager for Google Gemini API key rotation."""

    _instance: Optional["ApiKeyManager"] = None
    _lock = threading.Lock()

    def __new__(cls) -> "ApiKeyManager":
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
                    cls._instance._initialized = False
        return cls._instance

    def __init__(self) -> None:
        if self._initialized:
            return
        self._initialized = True
        self._rotation_lock = threading.Lock()
        self._rotation_enabled = settings.API_ROTATION

        # Start with env-based keys (DB keys loaded later via reload_keys_from_db)
        if self._rotation_enabled:
            self._keys = settings.google_api_keys
            if not self._keys:
                self._keys = [settings.GOOGLE_API_KEY] if settings.GOOGLE_API_KEY else []
        else:
            self._keys = [settings.GOOGLE_API_KEY] if settings.GOOGLE_API_KEY else []

        self._current_index = 0
        self._exhausted: set[int] = set()
        self._client: Optional[genai.Client] = None

        if self._keys:
            logger.info(
                f"API Key Manager initialized with {len(self._keys)} key(s), "
                f"rotation={'enabled' if self._rotation_enabled else 'disabled'}"
            )
        else:
            logger.warning("No Google API keys configured (will load from DB on startup)")

    @property
    def rotation_enabled(self) -> bool:
        return self._rotation_enabled

    def set_rotation_enabled(self, enabled: bool) -> None:
        """Toggle rotation at runtime."""
        with self._rotation_lock:
            self._rotation_enabled = enabled
            logger.info(f"API rotation {'enabled' if enabled else 'disabled'}")

    async def reload_keys_from_db(self) -> None:
        """Reload active API keys from the database."""
        try:
            from models.setting import ApiKey
            db_keys = await ApiKey.get_active_decrypted_keys()

            with self._rotation_lock:
                if db_keys:
                    self._keys = db_keys
                    self._current_index = 0
                    self._exhausted.clear()
                    self._client = None
                    logger.info(f"Loaded {len(db_keys)} active API key(s) from database")
                else:
                    # Fallback to env key if no DB keys
                    if settings.GOOGLE_API_KEY:
                        self._keys = [settings.GOOGLE_API_KEY]
                        logger.warning("No active DB keys, falling back to GOOGLE_API_KEY from .env")
                    else:
                        self._keys = []
                        logger.warning("No API keys available (DB empty, no env key)")
                    self._current_index = 0
                    self._exhausted.clear()
                    self._client = None
        except Exception as e:
            logger.error(f"Failed to reload keys from DB: {e}")

    def get_client(self) -> genai.Client:
        """Get a Gemini client with the current active API key."""
        with self._rotation_lock:
            if not self._keys:
                raise RuntimeError("No Google API keys configured")
            current_key = self._keys[self._current_index]
            if self._client is None or self._needs_new_client:
                self._client = genai.Client(api_key=current_key)
                self._needs_new_client = False
            return self._client

    @property
    def _needs_new_client(self) -> bool:
        return not hasattr(self, "_last_key_index") or self._last_key_index != self._current_index

    @_needs_new_client.setter
    def _needs_new_client(self, value: bool) -> None:
        if not value:
            self._last_key_index = self._current_index

    def rotate_key(self) -> bool:
        """Rotate to the next available API key. Returns False if all exhausted."""
        if not self._rotation_enabled:
            logger.warning("API key rotation is disabled, cannot rotate")
            return False

        with self._rotation_lock:
            self._exhausted.add(self._current_index)
            logger.warning(
                f"API key {self._current_index + 1}/{len(self._keys)} marked as exhausted"
            )

            for i in range(len(self._keys)):
                candidate = (self._current_index + 1 + i) % len(self._keys)
                if candidate not in self._exhausted:
                    self._current_index = candidate
                    self._client = None
                    logger.info(f"Rotated to API key {self._current_index + 1}/{len(self._keys)}")
                    return True

            logger.error("All API keys are exhausted (RESOURCE_EXHAUSTED)")
            return False

    def reset_to_first_key(self) -> None:
        """Reset to key 1 and clear exhausted states."""
        with self._rotation_lock:
            self._current_index = 0
            self._exhausted.clear()
            self._client = None
            if self._keys:
                logger.info(f"API key reset to key 1/{len(self._keys)}")

    def reset_exhausted(self) -> None:
        """Reset all keys to available state."""
        with self._rotation_lock:
            self._exhausted.clear()
            logger.info("All API keys reset to available state")


api_key_manager = ApiKeyManager()


def get_gemini_client() -> genai.Client:
    """Get a Gemini client from the key manager."""
    return api_key_manager.get_client()
