"""Video generation router - Generate and manage videos using Veo API."""

from fastapi import APIRouter, HTTPException, Request, Query, status

from models.project import Project
from models.video import GeneratedVideo
from schema.schemas import (
    GenerateVideoRequest,
    GenerateVideoResponse,
    VideoData,
    VideoListResponse,
    GenerationType,
)
from schema.response import (
    BaseResponse,
    COMMON_ERROR_RESPONSES,
    BadRequestResponse,
    NotFoundResponse,
    BadGatewayResponse,
)
from error import (
    AppException,
    NotFoundException,
    BadRequestException,
    VeoAPIException,
    validate_uuid,
    get_user_friendly_message,
)
from services.veo_service import generate_and_upload_video
from services.api_key_manager import api_key_manager
from config import settings
from limiter import limiter
from logger import get_logger

logger = get_logger(__name__)

router = APIRouter(prefix="/api/projects", tags=["Videos"])


@router.post(
    "/{project_id}/generate",
    response_model=GenerateVideoResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Generate video using Veo API",
    responses={
        **COMMON_ERROR_RESPONSES,
        201: {
            "model": GenerateVideoResponse,
            "description": "Video generated and uploaded successfully",
        },
        400: {
            "model": BadRequestResponse,
            "description": "Invalid input data, missing required images, or malformed UUID",
        },
        404: {
            "model": NotFoundResponse,
            "description": "Project not found",
        },
        502: {
            "model": BadGatewayResponse,
            "description": "Veo API or S3 upload failed",
        },
    },
)
@limiter.limit("10/minute")
async def generate_video(
    request: Request,
    project_id: str,
    data: GenerateVideoRequest,
) -> GenerateVideoResponse:
    """
    Generate an 8-second video using Google Veo API and upload to S3.

    - **project_id** (path): Project UUID
    - **prompt** (str, required): Text prompt for video generation (1-5000 chars)
    - **negative_prompt** (str, optional): What to avoid in the video (max 2000 chars)
    - **generation_type** (str, required): Values: `text_to_video`, `image_to_video`, `frames_to_video`
    - **attachment** (FileAttachment, optional): Reference image (required for `image_to_video`). Fields: `file_name`, `file_url`, `mime_type`, `size`
    - **first_frame** (FileAttachment): First frame image (required for `frames_to_video`). Fields: `file_name`, `file_url`, `mime_type`, `size`
    - **last_frame** (FileAttachment, optional): Last frame image for `frames_to_video` — if provided, generates interpolation between first and last frame
    - **model_type** (str, optional): Values: `fast` (veo-3.0), `quality` (veo-3.1). Default: `fast`
    - **aspect_ratio** (str, optional): Values: `16:9`, `9:16`. Default: `16:9`
    - Note: Video duration is fixed at 8 seconds. Generation takes 1-5 minutes
    """
    try:
        validate_uuid((project_id, "project_id"))

        # Verify project exists
        project = await Project.find_by_id(project_id)
        if not project or project.status == "deleted":
            raise NotFoundException("Project not found")

        # Validate attachment requirements
        if data.generation_type == GenerationType.FRAMES_TO_VIDEO:
            if not data.first_frame:
                raise BadRequestException(
                    "first_frame is required when generation_type is 'frames_to_video'"
                )
        if data.generation_type == GenerationType.IMAGE_TO_VIDEO:
            if not data.attachments or len(data.attachments) == 0:
                raise BadRequestException(
                    "attachments is required when generation_type is 'image_to_video' (1-3 images)"
                )
            if len(data.attachments) > 3:
                raise BadRequestException(
                    "Maximum 3 attachments allowed for image_to_video"
                )

        # Determine model name for DB record
        model_name = (
            settings.VEO_MODEL_QUALITY
            if data.model_type.value == "quality"
            else settings.VEO_MODEL_FAST
        )

        # Extract file_url from FileAttachment objects
        first_frame = None
        last_frame = None
        attachment_urls = None
        if data.generation_type == GenerationType.FRAMES_TO_VIDEO:
            first_frame = data.first_frame.file_url if data.first_frame else None
            last_frame = data.last_frame.file_url if data.last_frame else None
        elif data.generation_type == GenerationType.IMAGE_TO_VIDEO and data.attachments:
            attachment_urls = [a.file_url for a in data.attachments]

        # Create video record in pending state
        video = await GeneratedVideo.create(
            project_id=project_id,
            prompt=data.prompt,
            generation_type=data.generation_type.value,
            model=model_name,
            model_type=data.model_type.value,
            aspect_ratio=data.aspect_ratio.value,
            duration_seconds=settings.VEO_DEFAULT_DURATION,
            negative_prompt=data.negative_prompt,
            first_frame_url=first_frame,
            last_frame_url=last_frame,
        )
        if not video:
            raise HTTPException(status_code=500, detail="Failed to create video record")

        # Update status to processing
        await video.update_status("processing")

        # Reset API key manager to start from key 1
        api_key_manager.reset_to_first_key()

        try:
            # Generate and upload video
            video_url, s3_key, generation_time = await generate_and_upload_video(
                prompt=data.prompt,
                project_id=project_id,
                generation_type=data.generation_type.value,
                first_frame_url=first_frame,
                last_frame_url=last_frame,
                attachment_urls=attachment_urls,
                negative_prompt=data.negative_prompt,
                aspect_ratio=data.aspect_ratio.value,
                model_type=data.model_type.value,
                duration_seconds=settings.VEO_DEFAULT_DURATION,
            )

            # Update video record with success
            await video.update_status(
                status="completed",
                video_url=video_url,
                s3_key=s3_key,
                generation_time_seconds=generation_time,
            )

            # Refresh video data
            video = await GeneratedVideo.find_by_id(str(video.video_id))

            return GenerateVideoResponse(
                success=True,
                message="Video generated successfully",
                data=VideoData(**video.to_dict()),
            )

        except Exception as gen_error:
            # Update video record with failure
            error_str = str(gen_error)
            await video.update_status(status="failed", error_message=error_str)
            logger.error(f"Video generation failed for project {project_id}: {error_str}")

            # Safety filter / content policy → 400 (user can fix by changing prompt/image)
            if "safety filter" in error_str.lower() or "rai_media_filtered" in error_str.lower() or "guardrails" in error_str.lower():
                raise BadRequestException(
                    detail="Video blocked by content safety filters. Try a different prompt or image that doesn't contain copyrighted or third-party content."
                )

            raise VeoAPIException(detail=get_user_friendly_message(gen_error))

    except (HTTPException, AppException):
        raise
    except Exception as e:
        logger.error(f"Generate video error: {str(e)}")
        raise HTTPException(status_code=500, detail="Internal server error")


@router.get(
    "/{project_id}/videos",
    response_model=VideoListResponse,
    summary="List project videos",
    responses={
        **COMMON_ERROR_RESPONSES,
        200: {
            "model": VideoListResponse,
            "description": "Paginated list of generated videos",
        },
        400: {
            "model": BadRequestResponse,
            "description": "Invalid project_id format",
        },
        404: {
            "model": NotFoundResponse,
            "description": "Project not found",
        },
    },
)
@limiter.limit("30/minute")
async def list_project_videos(
    request: Request,
    project_id: str,
    limit: int = Query(default=50, ge=1, le=100, description="Items per page"),
    offset: int = Query(default=0, ge=0, description="Number of items to skip"),
) -> VideoListResponse:
    """
    List all generated videos for a project.

    - **project_id** (path): Project UUID
    - **limit** (query, optional): Items per page (1-100). Default: `50`
    - **offset** (query, optional): Skip items. Default: `0`
    """
    try:
        validate_uuid((project_id, "project_id"))

        project = await Project.find_by_id(project_id)
        if not project or project.status == "deleted":
            raise NotFoundException("Project not found")

        videos = await GeneratedVideo.find_by_project(project_id, limit=limit, offset=offset)
        total = await GeneratedVideo.count_by_project(project_id)

        return VideoListResponse(
            success=True,
            message=f"Found {total} videos",
            data=[VideoData(**v.to_dict()) for v in videos],
            total=total,
            limit=limit,
            offset=offset,
        )
    except (HTTPException, AppException):
        raise
    except Exception as e:
        logger.error(f"List videos error: {str(e)}")
        raise HTTPException(status_code=500, detail="Internal server error")


@router.delete(
    "/{project_id}/videos/{video_id}",
    response_model=BaseResponse,
    summary="Delete a generated video",
    responses={
        **COMMON_ERROR_RESPONSES,
        200: {
            "model": BaseResponse,
            "description": "Video deleted successfully",
        },
        400: {
            "model": BadRequestResponse,
            "description": "Invalid UUID format",
        },
        404: {
            "model": NotFoundResponse,
            "description": "Project or video not found",
        },
    },
)
@limiter.limit("10/minute")
async def delete_video(
    request: Request,
    project_id: str,
    video_id: str,
) -> BaseResponse:
    """
    Delete a generated video (soft delete + S3 cleanup).

    - **project_id** (path): Project UUID
    - **video_id** (path): Video UUID
    """
    try:
        validate_uuid((project_id, "project_id"), (video_id, "video_id"))

        project = await Project.find_by_id(project_id)
        if not project or project.status == "deleted":
            raise NotFoundException("Project not found")

        video = await GeneratedVideo.find_by_id(video_id)
        if not video or video.status == "deleted":
            raise NotFoundException("Video not found")

        if str(video.project_id) != project_id:
            raise NotFoundException("Video not found in this project")

        # Delete S3 object if exists
        if video.s3_key:
            from services.s3_service import delete_s3_object
            deleted = delete_s3_object(video.s3_key)
            if not deleted:
                logger.warning(f"Failed to delete S3 object: {video.s3_key}")

        # Soft delete the video record
        await video.delete()

        return BaseResponse(
            success=True,
            message="Video deleted successfully",
        )
    except (HTTPException, AppException):
        raise
    except Exception as e:
        logger.error(f"Delete video error: {str(e)}")
        raise HTTPException(status_code=500, detail="Internal server error")