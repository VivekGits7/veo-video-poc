"""Veo Video Generation Service - Generate videos using Google Veo API."""

import asyncio
import io
import time
import uuid
from typing import Optional, Tuple

from google.genai import types
from PIL import Image

from config import settings
from logger import get_logger
from services.api_key_manager import get_gemini_client, api_key_manager, is_resource_exhausted_error
from services.s3_service import get_file_bytes, upload_bytes_to_s3, get_full_s3_url

logger = get_logger(__name__)


async def generate_video(
    prompt: str,
    first_frame_image: Optional[bytes] = None,
    last_frame_image: Optional[bytes] = None,
    negative_prompt: Optional[str] = None,
    aspect_ratio: str = "16:9",
    duration_seconds: int = 8,
    model: str = "veo-3.0-generate-preview",
    poll_interval: int = 10,
    timeout_seconds: int = 600,
) -> Tuple[bytes, str, float]:
    """
    Generate a video from prompt with optional frame images.

    Args:
        prompt: Text prompt for video generation
        first_frame_image: Optional first frame image bytes
        last_frame_image: Optional last frame image bytes
        negative_prompt: What to avoid in the video
        aspect_ratio: "16:9" or "9:16"
        duration_seconds: Video duration (4, 6, or 8)
        model: Veo model identifier
        poll_interval: Seconds between polling attempts
        timeout_seconds: Max wait time for generation

    Returns:
        Tuple of (video_bytes, operation_name, request_duration_seconds)
    """
    client = get_gemini_client()
    start_time = time.perf_counter()

    # Build types.Image objects for frame images
    first_frame_img = None
    last_frame_img = None

    if first_frame_image:
        img = Image.open(io.BytesIO(first_frame_image))
        format_map = {"JPEG": "image/jpeg", "PNG": "image/png", "WEBP": "image/webp"}
        mime_type = format_map.get(img.format or "PNG", "image/png")
        first_frame_img = types.Image(image_bytes=first_frame_image, mime_type=mime_type)

    if last_frame_image:
        img = Image.open(io.BytesIO(last_frame_image))
        format_map = {"JPEG": "image/jpeg", "PNG": "image/png", "WEBP": "image/webp"}
        mime_type = format_map.get(img.format or "PNG", "image/png")
        last_frame_img = types.Image(image_bytes=last_frame_image, mime_type=mime_type)

    # Choose generation mode
    if first_frame_img and last_frame_img:
        # Video interpolation: both first and last frames
        operation = client.models.generate_videos(
            model=model,
            source=types.GenerateVideosSource(
                prompt=prompt,
                image=first_frame_img,
            ),
            config=types.GenerateVideosConfig(
                number_of_videos=1,
                duration_seconds=duration_seconds,
                aspect_ratio=aspect_ratio,
                negative_prompt=negative_prompt,
                last_frame=last_frame_img,
                person_generation="allow_adult",
            ),
        )
    elif first_frame_img:
        # Image-to-video: first frame only
        operation = client.models.generate_videos(
            model=model,
            prompt=prompt,
            image=first_frame_img,
            config=types.GenerateVideosConfig(
                number_of_videos=1,
                duration_seconds=duration_seconds,
                aspect_ratio=aspect_ratio,
                negative_prompt=negative_prompt,
                person_generation="allow_adult",
            ),
        )
    else:
        # Text-to-video: no frame images
        operation = client.models.generate_videos(
            model=model,
            prompt=prompt,
            config=types.GenerateVideosConfig(
                number_of_videos=1,
                duration_seconds=duration_seconds,
                aspect_ratio=aspect_ratio,
                negative_prompt=negative_prompt,
                person_generation="allow_adult",
            ),
        )

    # Poll until video is ready
    poll_start = asyncio.get_event_loop().time()
    while not operation.done:
        elapsed = asyncio.get_event_loop().time() - poll_start
        if elapsed > timeout_seconds:
            raise TimeoutError(f"Video generation timed out after {timeout_seconds}s")
        await asyncio.sleep(poll_interval)
        operation = client.operations.get(operation)

    # Check for errors
    if hasattr(operation, "error") and operation.error:
        raise ValueError(f"Video generation failed: {operation.error}")

    if not operation.response or not operation.response.generated_videos:
        rai_reasons = ""
        if hasattr(operation.response, "rai_media_filtered_reasons"):
            if operation.response.rai_media_filtered_reasons:
                rai_reasons = f" {operation.response.rai_media_filtered_reasons}"
        raise ValueError(f"No video generated. May have been blocked by safety filters.{rai_reasons}")

    # Download generated video
    generated_video = operation.response.generated_videos[0]
    client.files.download(file=generated_video.video)
    video_bytes = generated_video.video.video_bytes

    request_duration = round(time.perf_counter() - start_time, 2)
    operation_name = str(operation.name) if hasattr(operation, "name") else str(operation)

    logger.info(f"Video generated successfully | Model: {model} | Duration: {request_duration}s")
    return video_bytes, operation_name, request_duration


async def generate_and_upload_video(
    prompt: str,
    project_id: str,
    attachment_type: str,
    first_frame_url: Optional[str] = None,
    last_frame_url: Optional[str] = None,
    negative_prompt: Optional[str] = None,
    aspect_ratio: str = "16:9",
    model_type: str = "fast",
    duration_seconds: int = 8,
) -> Tuple[str, str, float]:
    """
    Generate a video and upload it to S3.

    Args:
        prompt: Text prompt for video generation
        project_id: Project UUID for S3 folder organization
        attachment_type: "frames" or "ingredients"
        first_frame_url: S3 URL of the first frame image (for ingredients)
        last_frame_url: S3 URL of the last frame image (for ingredients)
        negative_prompt: What to avoid
        aspect_ratio: "16:9" or "9:16"
        model_type: "fast" or "quality"
        duration_seconds: Video duration

    Returns:
        Tuple of (video_url, s3_key, request_duration)
    """
    # Select Veo model
    if model_type == "quality":
        model = settings.VEO_MODEL_QUALITY
    else:
        model = settings.VEO_MODEL_FAST

    # Download frame images from S3 if provided
    first_frame_bytes = None
    last_frame_bytes = None

    if attachment_type == "ingredients":
        if first_frame_url:
            first_frame_bytes = get_file_bytes(first_frame_url)
            if not first_frame_bytes:
                raise ValueError("Failed to download first frame image from S3")
        if last_frame_url:
            last_frame_bytes = get_file_bytes(last_frame_url)
            if not last_frame_bytes:
                raise ValueError("Failed to download last frame image from S3")
    elif attachment_type == "frames" and first_frame_url:
        # For frames mode, the attachment is a reference image used as first frame
        first_frame_bytes = get_file_bytes(first_frame_url)
        if not first_frame_bytes:
            raise ValueError("Failed to download reference image from S3")

    try:
        video_bytes, operation_name, request_duration = await generate_video(
            prompt=prompt,
            first_frame_image=first_frame_bytes,
            last_frame_image=last_frame_bytes,
            negative_prompt=negative_prompt,
            aspect_ratio=aspect_ratio,
            duration_seconds=duration_seconds,
            model=model,
            poll_interval=settings.VEO_POLL_INTERVAL,
            timeout_seconds=settings.VEO_TIMEOUT,
        )
    except Exception as e:
        # On RESOURCE_EXHAUSTED, rotate API key and retry once
        if is_resource_exhausted_error(e) and api_key_manager.rotation_enabled:
            rotated = api_key_manager.rotate_key()
            if rotated:
                logger.warning("RESOURCE_EXHAUSTED during video generation, rotated key. Retrying...")
                video_bytes, operation_name, request_duration = await generate_video(
                    prompt=prompt,
                    first_frame_image=first_frame_bytes,
                    last_frame_image=last_frame_bytes,
                    negative_prompt=negative_prompt,
                    aspect_ratio=aspect_ratio,
                    duration_seconds=duration_seconds,
                    model=model,
                    poll_interval=settings.VEO_POLL_INTERVAL,
                    timeout_seconds=settings.VEO_TIMEOUT,
                )
            else:
                logger.error("All API keys exhausted (RESOURCE_EXHAUSTED)")
                raise
        else:
            raise

    # Upload video to S3
    s3_key = f"{settings.S3_VIDEO_FOLDER}/{project_id}/{uuid.uuid4().hex}.mp4"
    uploaded = upload_bytes_to_s3(video_bytes, s3_key, content_type="video/mp4")

    if not uploaded:
        raise ValueError("Failed to upload generated video to S3")

    video_url = get_full_s3_url(s3_key)
    logger.info(f"Video uploaded to S3: {s3_key} | Generation time: {request_duration}s")

    return video_url, s3_key, request_duration