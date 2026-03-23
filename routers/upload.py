"""Upload router for presigned S3 URL generation."""

from fastapi import APIRouter, HTTPException, Request, Query, status

from schema.schemas import (
    UploadFolder,
    PresignedUploadResponse,
    PresignedUploadData,
)
from schema.response import COMMON_ERROR_RESPONSES, BadRequestResponse
from services.s3_service import create_presigned_post, get_full_s3_url
from error import AppException, BadRequestException
from limiter import limiter
from logger import get_logger

logger = get_logger(__name__)

router = APIRouter(prefix="/api/uploads", tags=["Uploads"])


@router.get(
    "/presigned-url",
    response_model=PresignedUploadResponse,
    summary="Get presigned upload URL",
    responses={
        **COMMON_ERROR_RESPONSES,
        200: {
            "model": PresignedUploadResponse,
            "description": "Presigned upload URL generated successfully",
        },
        400: {
            "model": BadRequestResponse,
            "description": "Invalid file type or missing parameters",
        },
    },
)
@limiter.limit("30/minute")
async def get_presigned_upload_url(
    request: Request,
    file_name: str = Query(..., min_length=1, max_length=500, description="Original file name with extension"),
    file_type: str = Query(..., description="MIME type of the file (e.g. image/png, image/jpeg)"),
    folder: UploadFolder = Query(default=UploadFolder.ATTACHMENT, description="S3 folder to upload to"),
    sub_folder: str = Query(default=None, description="Optional sub-folder (e.g. project_id)"),
) -> PresignedUploadResponse:
    """
    Generate a presigned URL for uploading files to S3.

    - **file_name** (str, required): Original file name with extension
    - **file_type** (str, required): MIME type (image/png, image/jpeg, image/webp, video/mp4)
    - **folder** (str, optional): Values: `attachment`, `video`. Default: `attachment`
    - **sub_folder** (str, optional): Sub-folder for organization (e.g. project_id)
    """
    try:
        presigned_data, object_key = create_presigned_post(
            file_name=file_name,
            content_type=file_type,
            upload_folder=folder.value,
            sub_folder=sub_folder,
        )

        if not presigned_data or not object_key:
            raise BadRequestException("Invalid file type or upload failed")

        file_url = get_full_s3_url(object_key)

        return PresignedUploadResponse(
            success=True,
            message="Presigned upload URL generated successfully",
            data=PresignedUploadData(
                base_url=presigned_data["url"],
                fields=presigned_data["fields"],
                object_key=object_key,
                file_url=file_url,
            ),
        )
    except (HTTPException, AppException):
        raise
    except Exception as e:
        logger.error(f"Presigned upload URL error: {str(e)}")
        raise HTTPException(status_code=500, detail="Internal server error")
