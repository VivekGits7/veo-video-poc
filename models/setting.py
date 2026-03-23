"""API key model with encrypted storage."""

import uuid
from typing import Optional, List

from services.database import execute_query, execute_query_one, execute_command, execute_command_with_return
from services.encryption import encrypt, decrypt, mask_api_key
from logger import get_logger

logger = get_logger(__name__)


class ApiKey:
    def __init__(self, **kwargs):
        self.key_id = kwargs.get("key_id")
        self.key_name = kwargs.get("key_name")
        self.encrypted_key = kwargs.get("encrypted_key")
        self.is_active = kwargs.get("is_active", True)
        self.created_at = kwargs.get("created_at")
        self.updated_at = kwargs.get("updated_at")

    @classmethod
    async def create(cls, key_name: str, api_key: str) -> Optional["ApiKey"]:
        encrypted = encrypt(api_key)
        query = """
            INSERT INTO api_keys (key_id, key_name, encrypted_key, is_active, created_at, updated_at)
            VALUES ($1, $2, $3, true, NOW(), NOW())
            RETURNING *
        """
        result = await execute_command_with_return(query, uuid.uuid4(), key_name, encrypted)
        return cls(**dict(result)) if result else None

    @classmethod
    async def find_by_id(cls, key_id: str) -> Optional["ApiKey"]:
        query = "SELECT * FROM api_keys WHERE key_id = $1"
        result = await execute_query_one(query, uuid.UUID(key_id))
        return cls(**dict(result)) if result else None

    @classmethod
    async def find_by_name(cls, key_name: str) -> Optional["ApiKey"]:
        query = "SELECT * FROM api_keys WHERE key_name = $1"
        result = await execute_query_one(query, key_name)
        return cls(**dict(result)) if result else None

    @classmethod
    async def get_all(cls) -> List["ApiKey"]:
        query = "SELECT * FROM api_keys ORDER BY created_at ASC"
        results = await execute_query(query)
        return [cls(**dict(r)) for r in results]

    @classmethod
    async def get_active_keys(cls) -> List["ApiKey"]:
        query = "SELECT * FROM api_keys WHERE is_active = true ORDER BY created_at ASC"
        results = await execute_query(query)
        return [cls(**dict(r)) for r in results]

    @classmethod
    async def get_active_decrypted_keys(cls) -> List[str]:
        """Get all active API keys, decrypted. Used by ApiKeyManager."""
        keys = await cls.get_active_keys()
        decrypted = []
        for key in keys:
            try:
                decrypted.append(decrypt(key.encrypted_key))
            except ValueError:
                logger.error(f"Failed to decrypt API key: {key.key_name}")
        return decrypted

    @classmethod
    async def count_all(cls) -> int:
        query = "SELECT COUNT(*) as count FROM api_keys"
        result = await execute_query_one(query)
        return result["count"] if result else 0

    async def toggle_active(self) -> bool:
        query = """
            UPDATE api_keys SET is_active = NOT is_active, updated_at = NOW()
            WHERE key_id = $1
            RETURNING is_active
        """
        result = await execute_query_one(query, self.key_id)
        if result:
            self.is_active = result["is_active"]
        return True

    async def update(
        self, key_name: Optional[str] = None, api_key_raw: Optional[str] = None
    ) -> bool:
        encrypted = encrypt(api_key_raw) if api_key_raw else None
        query = """
            UPDATE api_keys
            SET key_name = COALESCE($2, key_name),
                encrypted_key = COALESCE($3, encrypted_key),
                updated_at = NOW()
            WHERE key_id = $1
        """
        await execute_command(query, self.key_id, key_name, encrypted)
        return True

    async def delete(self) -> bool:
        query = "DELETE FROM api_keys WHERE key_id = $1"
        await execute_command(query, self.key_id)
        return True

    def get_decrypted_key(self) -> str:
        return decrypt(self.encrypted_key)

    def to_dict(self) -> dict:
        """Return dict with masked key (never expose full key)."""
        try:
            decrypted = self.get_decrypted_key()
            masked = mask_api_key(decrypted)
        except ValueError:
            masked = "***decryption_failed***"

        return {
            "key_id": str(self.key_id),
            "key_name": self.key_name,
            "masked_key": masked,
            "is_active": self.is_active,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }
