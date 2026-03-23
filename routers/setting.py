"""Settings router - Manage API keys and rotation configuration."""

from fastapi import APIRouter, HTTPException, Request, status

from models.setting import ApiKey
from schema.schemas import (
    AddApiKeyRequest,
    UpdateApiKeyRequest,
    ApiKeyResponse,
    ApiKeyData,
    ApiKeyListResponse,
    ApiRotationResponse,
    ApiRotationData,
    ToggleRotationRequest,
)
from schema.response import BaseResponse, COMMON_ERROR_RESPONSES, BadRequestResponse, NotFoundResponse, ConflictResponse
from error import AppException, NotFoundException, BadRequestException, ConflictException, validate_uuid
from services.api_key_manager import api_key_manager
from limiter import limiter
from logger import get_logger

logger = get_logger(__name__)

router = APIRouter(prefix="/api/settings", tags=["Settings"])


# ==================== API KEY MANAGEMENT ====================


@router.post(
    "/api-keys",
    response_model=ApiKeyResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Add a new API key",
    responses={
        **COMMON_ERROR_RESPONSES,
        201: {"model": ApiKeyResponse, "description": "API key added successfully"},
        400: {"model": BadRequestResponse, "description": "Invalid input data"},
        409: {"model": ConflictResponse, "description": "Key name already exists"},
    },
)
@limiter.limit("10/minute")
async def add_api_key(
    request: Request,
    data: AddApiKeyRequest,
) -> ApiKeyResponse:
    """
    Add a new Gemini API key (stored encrypted in the database).

    - **key_name** (str, required): A unique label for this key (1-100 chars)
    - **api_key** (str, required): The raw Google Gemini API key
    """
    try:
        existing = await ApiKey.find_by_name(data.key_name)
        if existing:
            raise ConflictException(f"API key with name '{data.key_name}' already exists")

        api_key = await ApiKey.create(key_name=data.key_name, api_key=data.api_key)
        if not api_key:
            raise HTTPException(status_code=500, detail="Failed to add API key")

        # Reload keys in the manager
        await api_key_manager.reload_keys_from_db()

        return ApiKeyResponse(
            success=True,
            message="API key added successfully",
            data=ApiKeyData(**api_key.to_dict()),
        )
    except (HTTPException, AppException):
        raise
    except Exception as e:
        logger.error(f"Add API key error: {str(e)}")
        raise HTTPException(status_code=500, detail="Internal server error")


@router.get(
    "/api-keys",
    response_model=ApiKeyListResponse,
    summary="List all API keys",
    responses={
        **COMMON_ERROR_RESPONSES,
        200: {"model": ApiKeyListResponse, "description": "List of all API keys (masked)"},
    },
)
@limiter.limit("30/minute")
async def list_api_keys(request: Request) -> ApiKeyListResponse:
    """
    List all stored API keys with masked values.

    - Keys are shown masked (first 8 + last 4 chars)
    - Shows active/inactive status for each key
    """
    try:
        keys = await ApiKey.get_all()
        total = len(keys)

        return ApiKeyListResponse(
            success=True,
            message=f"Found {total} API keys",
            data=[ApiKeyData(**k.to_dict()) for k in keys],
            total=total,
        )
    except (HTTPException, AppException):
        raise
    except Exception as e:
        logger.error(f"List API keys error: {str(e)}")
        raise HTTPException(status_code=500, detail="Internal server error")


@router.patch(
    "/api-keys/{key_id}/toggle",
    response_model=ApiKeyResponse,
    summary="Toggle API key active/inactive",
    responses={
        **COMMON_ERROR_RESPONSES,
        200: {"model": ApiKeyResponse, "description": "API key toggled"},
        400: {"model": BadRequestResponse, "description": "Invalid UUID"},
        404: {"model": NotFoundResponse, "description": "API key not found"},
    },
)
@limiter.limit("10/minute")
async def toggle_api_key(
    request: Request,
    key_id: str,
) -> ApiKeyResponse:
    """
    Toggle an API key between active and inactive.

    - **key_id** (path): API key UUID
    - Active keys are used in rotation, inactive keys are skipped
    """
    try:
        validate_uuid((key_id, "key_id"))

        api_key = await ApiKey.find_by_id(key_id)
        if not api_key:
            raise NotFoundException("API key not found")

        await api_key.toggle_active()

        # Reload keys in the manager
        await api_key_manager.reload_keys_from_db()

        api_key = await ApiKey.find_by_id(key_id)

        return ApiKeyResponse(
            success=True,
            message=f"API key {'activated' if api_key.is_active else 'deactivated'}",
            data=ApiKeyData(**api_key.to_dict()),
        )
    except (HTTPException, AppException):
        raise
    except Exception as e:
        logger.error(f"Toggle API key error: {str(e)}")
        raise HTTPException(status_code=500, detail="Internal server error")


@router.patch(
    "/api-keys/{key_id}",
    response_model=ApiKeyResponse,
    summary="Update an API key",
    responses={
        **COMMON_ERROR_RESPONSES,
        200: {"model": ApiKeyResponse, "description": "API key updated"},
        400: {"model": BadRequestResponse, "description": "Invalid input or UUID"},
        404: {"model": NotFoundResponse, "description": "API key not found"},
        409: {"model": ConflictResponse, "description": "Key name already taken"},
    },
)
@limiter.limit("10/minute")
async def update_api_key(
    request: Request,
    key_id: str,
    data: UpdateApiKeyRequest,
) -> ApiKeyResponse:
    """
    Update an existing API key's name and/or key value.

    - **key_id** (path): API key UUID
    - **key_name** (str, optional): Updated label for this key
    - **api_key** (str, optional): New raw Google Gemini API key (re-encrypted)
    """
    try:
        validate_uuid((key_id, "key_id"))

        if data.key_name is None and data.api_key is None:
            raise BadRequestException("At least one of 'key_name' or 'api_key' must be provided")

        api_key = await ApiKey.find_by_id(key_id)
        if not api_key:
            raise NotFoundException("API key not found")

        # Check name uniqueness if changing name
        if data.key_name and data.key_name != api_key.key_name:
            existing = await ApiKey.find_by_name(data.key_name)
            if existing:
                raise ConflictException(f"API key with name '{data.key_name}' already exists")

        await api_key.update(key_name=data.key_name, api_key_raw=data.api_key)

        # Reload keys in the manager
        await api_key_manager.reload_keys_from_db()

        api_key = await ApiKey.find_by_id(key_id)

        return ApiKeyResponse(
            success=True,
            message="API key updated successfully",
            data=ApiKeyData(**api_key.to_dict()),
        )
    except (HTTPException, AppException):
        raise
    except Exception as e:
        logger.error(f"Update API key error: {str(e)}")
        raise HTTPException(status_code=500, detail="Internal server error")


@router.delete(
    "/api-keys/{key_id}",
    response_model=BaseResponse,
    summary="Delete an API key",
    responses={
        **COMMON_ERROR_RESPONSES,
        200: {"model": BaseResponse, "description": "API key deleted"},
        400: {"model": BadRequestResponse, "description": "Invalid UUID"},
        404: {"model": NotFoundResponse, "description": "API key not found"},
    },
)
@limiter.limit("10/minute")
async def delete_api_key(
    request: Request,
    key_id: str,
) -> BaseResponse:
    """
    Permanently delete an API key from the database.

    - **key_id** (path): API key UUID
    """
    try:
        validate_uuid((key_id, "key_id"))

        api_key = await ApiKey.find_by_id(key_id)
        if not api_key:
            raise NotFoundException("API key not found")

        await api_key.delete()

        # Reload keys in the manager
        await api_key_manager.reload_keys_from_db()

        return BaseResponse(
            success=True,
            message="API key deleted successfully",
        )
    except (HTTPException, AppException):
        raise
    except Exception as e:
        logger.error(f"Delete API key error: {str(e)}")
        raise HTTPException(status_code=500, detail="Internal server error")


# ==================== API ROTATION ====================


@router.get(
    "/api-rotation",
    response_model=ApiRotationResponse,
    summary="Get API rotation status",
    responses={
        **COMMON_ERROR_RESPONSES,
        200: {"model": ApiRotationResponse, "description": "Current rotation status"},
    },
)
@limiter.limit("30/minute")
async def get_api_rotation_status(request: Request) -> ApiRotationResponse:
    """
    Get the current API key rotation status.

    - Shows whether rotation is enabled/disabled
    - Shows total and active key counts
    """
    try:
        keys = await ApiKey.get_all()
        active_keys = [k for k in keys if k.is_active]

        return ApiRotationResponse(
            success=True,
            message=f"API rotation is {'enabled' if api_key_manager.rotation_enabled else 'disabled'}",
            data=ApiRotationData(
                rotation_enabled=api_key_manager.rotation_enabled,
                total_keys=len(keys),
                active_keys=len(active_keys),
            ),
        )
    except (HTTPException, AppException):
        raise
    except Exception as e:
        logger.error(f"Get rotation status error: {str(e)}")
        raise HTTPException(status_code=500, detail="Internal server error")


@router.patch(
    "/api-rotation",
    response_model=ApiRotationResponse,
    summary="Toggle API key rotation",
    responses={
        **COMMON_ERROR_RESPONSES,
        200: {"model": ApiRotationResponse, "description": "Rotation toggled"},
        400: {"model": BadRequestResponse, "description": "No active keys for rotation"},
    },
)
@limiter.limit("10/minute")
async def toggle_api_rotation(
    request: Request,
    data: ToggleRotationRequest,
) -> ApiRotationResponse:
    """
    Enable or disable API key rotation.

    - **enabled** (bool, required): `true` to enable, `false` to disable
    - Note: Requires at least 1 active API key to enable rotation
    """
    try:
        if data.enabled:
            active_keys = await ApiKey.get_active_keys()
            if not active_keys:
                raise BadRequestException(
                    "Cannot enable rotation — no active API keys found. Add at least one key first."
                )

        api_key_manager.set_rotation_enabled(data.enabled)

        # Reload keys from DB
        await api_key_manager.reload_keys_from_db()

        keys = await ApiKey.get_all()
        active_keys_list = [k for k in keys if k.is_active]

        return ApiRotationResponse(
            success=True,
            message=f"API rotation {'enabled' if data.enabled else 'disabled'}",
            data=ApiRotationData(
                rotation_enabled=api_key_manager.rotation_enabled,
                total_keys=len(keys),
                active_keys=len(active_keys_list),
            ),
        )
    except (HTTPException, AppException):
        raise
    except Exception as e:
        logger.error(f"Toggle rotation error: {str(e)}")
        raise HTTPException(status_code=500, detail="Internal server error")
