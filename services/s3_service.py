"""AWS S3 Service - File Upload/Download with Presigned URLs."""

import uuid
from datetime import datetime, timezone
from typing import Optional, Tuple, List
from urllib.parse import unquote_plus

import boto3
from botocore.exceptions import ClientError

from config import settings
from logger import get_logger

logger = get_logger(__name__)

_s3_client = None


# ==================== CLIENT MANAGEMENT ====================


def get_s3_client():
    """Get boto3 S3 client (singleton pattern)."""
    global _s3_client
    if _s3_client is None:
        _s3_client = boto3.client(
            "s3",
            region_name=settings.AWS_REGION,
            aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
            aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
        )
    return _s3_client


# ==================== FILE TYPE VALIDATION ====================

ALLOWED_IMAGE_TYPES = ["image/png", "image/jpeg", "image/jpg", "image/webp"]
ALLOWED_VIDEO_TYPES = ["video/mp4", "video/webm"]
ALLOWED_FILE_TYPES = ALLOWED_IMAGE_TYPES + ALLOWED_VIDEO_TYPES

MAX_IMAGE_SIZE = 20 * 1024 * 1024  # 20 MB
MAX_VIDEO_SIZE = 500 * 1024 * 1024  # 500 MB

UPLOAD_FOLDER_MAP = {
    "attachment": settings.S3_ATTACHMENT_FOLDER,
    "video": settings.S3_VIDEO_FOLDER,
}


def validate_file_type(content_type: str) -> bool:
    """Validate if the file type is allowed."""
    return content_type in ALLOWED_FILE_TYPES


def get_max_file_size(content_type: str) -> int:
    """Get maximum file size based on content type."""
    if content_type in ALLOWED_VIDEO_TYPES:
        return MAX_VIDEO_SIZE
    return MAX_IMAGE_SIZE


# ==================== PRESIGNED URL GENERATION ====================


def create_presigned_post(
    file_name: str,
    content_type: str,
    upload_folder: str = "attachment",
    expiration: Optional[int] = None,
    sub_folder: Optional[str] = None,
) -> Tuple[Optional[dict], Optional[str]]:
    """Generate a presigned POST URL for file upload."""
    try:
        s3_client = get_s3_client()

        if expiration is None:
            expiration = settings.S3_PRESIGNED_URL_EXPIRY

        if not validate_file_type(content_type):
            logger.warning(f"Invalid file type: {content_type}")
            return None, None

        folder_path = UPLOAD_FOLDER_MAP.get(upload_folder, settings.S3_ATTACHMENT_FOLDER)

        timestamp = str(datetime.now(timezone.utc).timestamp())
        file_extension = file_name.split(".")[-1] if "." in file_name else ""
        unique_filename = f"{timestamp}_{uuid.uuid4().hex[:8]}.{file_extension}"

        if sub_folder:
            object_key = f"{folder_path}/{sub_folder}/{unique_filename}"
        else:
            object_key = f"{folder_path}/{unique_filename}"

        max_size = get_max_file_size(content_type)
        min_size = 1024  # 1KB

        fields = {"Content-Type": content_type}
        conditions = [
            {"Content-Type": content_type},
            ["content-length-range", min_size, max_size],
        ]

        response = s3_client.generate_presigned_post(
            Bucket=settings.AWS_BUCKET_NAME,
            Key=object_key,
            Fields=fields,
            Conditions=conditions,
            ExpiresIn=expiration,
        )

        logger.info(f"Generated presigned POST for key: {object_key}")
        return response, object_key

    except ClientError as e:
        logger.error(f"Error generating presigned POST: {e}")
        return None, None
    except Exception as e:
        logger.error(f"Unexpected error in create_presigned_post: {e}")
        return None, None


def create_presigned_get_url(
    object_key: str,
    expiration: Optional[int] = None,
) -> Optional[str]:
    """Generate a presigned GET URL for file download/viewing."""
    try:
        s3_client = get_s3_client()

        if expiration is None:
            expiration = settings.S3_PRESIGNED_URL_EXPIRY

        url = s3_client.generate_presigned_url(
            "get_object",
            Params={"Bucket": settings.AWS_BUCKET_NAME, "Key": object_key},
            ExpiresIn=expiration,
        )

        logger.info(f"Generated presigned GET URL for key: {object_key}")
        return url

    except ClientError as e:
        logger.error(f"Error generating presigned GET URL: {e}")
        return None
    except Exception as e:
        logger.error(f"Unexpected error in create_presigned_get_url: {e}")
        return None


# ==================== FILE OPERATIONS ====================


def upload_bytes_to_s3(
    data: bytes,
    object_key: str,
    content_type: str = "video/mp4",
) -> bool:
    """Upload bytes directly to S3."""
    try:
        s3_client = get_s3_client()
        s3_client.put_object(
            Bucket=settings.AWS_BUCKET_NAME,
            Key=object_key,
            Body=data,
            ContentType=content_type,
        )
        logger.info(f"Uploaded {len(data)} bytes to S3: {object_key}")
        return True
    except ClientError as e:
        logger.error(f"Error uploading to S3: {e}")
        return False
    except Exception as e:
        logger.error(f"Unexpected error uploading to S3: {e}")
        return False


def delete_s3_object(object_key: str) -> bool:
    """Delete an S3 object by its key."""
    try:
        if not object_key:
            logger.warning("Empty object key provided")
            return False

        s3_client = get_s3_client()
        s3_client.delete_object(Bucket=settings.AWS_BUCKET_NAME, Key=object_key)
        logger.info(f"Successfully deleted S3 object: {object_key}")
        return True

    except ClientError as e:
        logger.error(f"Error deleting S3 object {object_key}: {e}")
        return False
    except Exception as e:
        logger.error(f"Unexpected error deleting S3 object: {e}")
        return False


def delete_s3_objects_batch(keys: List[str]) -> int:
    """Delete multiple S3 objects by their keys."""
    try:
        if not keys:
            return 0

        s3_client = get_s3_client()
        delete_objects = [{"Key": key} for key in keys]

        response = s3_client.delete_objects(
            Bucket=settings.AWS_BUCKET_NAME,
            Delete={"Objects": delete_objects},
        )

        deleted_count = len(response.get("Deleted", []))
        errors = response.get("Errors", [])
        if errors:
            for error in errors:
                logger.warning(f"Error deleting {error.get('Key')}: {error.get('Message')}")

        logger.info(f"Deleted {deleted_count} objects from S3")
        return deleted_count

    except ClientError as e:
        logger.error(f"Error deleting multiple S3 objects: {e}")
        return 0
    except Exception as e:
        logger.error(f"Unexpected error in batch delete: {e}")
        return 0


# ==================== UTILITY FUNCTIONS ====================


def get_full_s3_url(object_key: str) -> str:
    """Get the full S3 URL for an object key."""
    return f"https://{settings.AWS_BUCKET_NAME}.s3.{settings.AWS_REGION}.amazonaws.com/{object_key}"


def get_s3_key_from_url(s3_url: str) -> Optional[str]:
    """Extract S3 key from a full S3 URL."""
    try:
        if not s3_url:
            return None

        bucket_name = settings.AWS_BUCKET_NAME
        key = None

        if f"{bucket_name}.s3" in s3_url:
            key = s3_url.split(f"{bucket_name}.s3")[1]
            if ".amazonaws.com/" in key:
                key = key.split(".amazonaws.com/", 1)[1]
            elif key.startswith(".amazonaws.com/"):
                key = key.replace(".amazonaws.com/", "", 1)

        elif s3_url.startswith(f"s3://{bucket_name}/"):
            key = s3_url.replace(f"s3://{bucket_name}/", "")

        if key:
            key = unquote_plus(key)
            return key

        return None

    except Exception as e:
        logger.error(f"Error extracting S3 key from URL: {e}")
        return None


def get_file_bytes(file_url: str) -> Optional[bytes]:
    """Fetch file content as bytes from S3."""
    try:
        object_key = get_s3_key_from_url(file_url)
        if not object_key:
            logger.warning(f"Could not extract S3 key from URL: {file_url}")
            return None

        s3_client = get_s3_client()
        response = s3_client.get_object(Bucket=settings.AWS_BUCKET_NAME, Key=object_key)
        content = response["Body"].read()
        logger.info(f"Successfully fetched file bytes from: {object_key}")
        return content

    except ClientError as e:
        logger.error(f"Error fetching file from S3: {e}")
        return None
    except Exception as e:
        logger.error(f"Unexpected error fetching file: {e}")
        return None