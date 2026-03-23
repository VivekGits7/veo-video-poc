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
    reference_images: Optional[list[bytes]] = None,
    negative_prompt: Optional[str] = None,
    aspect_ratio: str = "16:9",
    duration_seconds: int = 8,
    model: str = "veo-3.0-generate-preview",
    poll_interval: int = 10,
    timeout_seconds: int = 600,
) -> Tuple[bytes, str, float]:
    """
    Generate a video from prompt with optional frame/reference images.

    Args:
        prompt: Text prompt for video generation
        first_frame_image: Optional first frame image bytes (frames_to_video)
        last_frame_image: Optional last frame image bytes (frames_to_video)
        reference_images: Optional list of reference image bytes (image_to_video, up to 3)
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

    def _bytes_to_veo_image(img_bytes: bytes) -> types.Image:
        """Convert image bytes to types.Image with detected mime type."""
        img = Image.open(io.BytesIO(img_bytes))
        format_map = {"JPEG": "image/jpeg", "PNG": "image/png", "WEBP": "image/webp"}
        mime_type = format_map.get(img.format or "PNG", "image/png")
        return types.Image(image_bytes=img_bytes, mime_type=mime_type)

    # Build types.Image objects for frame images
    first_frame_img = None
    last_frame_img = None

    if first_frame_image:
        first_frame_img = _bytes_to_veo_image(first_frame_image)

    if last_frame_image:
        last_frame_img = _bytes_to_veo_image(last_frame_image)

    # Build reference image list for image_to_video mode
    ref_images = []
    if reference_images:
        for ref_bytes in reference_images:
            ref_images.append(_bytes_to_veo_image(ref_bytes))

    # Choose generation mode
    if first_frame_img and last_frame_img:
        # Frames-to-video: interpolation between first and last frames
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
            ),
        )
    elif ref_images:
        # Image-to-video: use first reference image as the source, rest as context in prompt
        operation = client.models.generate_videos(
            model=model,
            prompt=prompt,
            image=ref_images[0],
            config=types.GenerateVideosConfig(
                number_of_videos=1,
                duration_seconds=duration_seconds,
                aspect_ratio=aspect_ratio,
                negative_prompt=negative_prompt,
            ),
        )
    else:
        # Text-to-video: no images
        operation = client.models.generate_videos(
            model=model,
            prompt=prompt,
            config=types.GenerateVideosConfig(
                number_of_videos=1,
                duration_seconds=duration_seconds,
                aspect_ratio=aspect_ratio,
                negative_prompt=negative_prompt,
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
    generation_type: str,
    first_frame_url: Optional[str] = None,
    last_frame_url: Optional[str] = None,
    attachment_urls: Optional[list[str]] = None,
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
        generation_type: "text_to_video", "image_to_video", or "frames_to_video"
        first_frame_url: S3 URL of first frame (frames_to_video only)
        last_frame_url: S3 URL of last frame (frames_to_video only)
        attachment_urls: List of S3 URLs for reference images (image_to_video, up to 3)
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

    # Download images from S3 based on generation type
    first_frame_bytes = None
    last_frame_bytes = None
    reference_images_bytes = None

    if generation_type == "frames_to_video":
        if first_frame_url:
            first_frame_bytes = get_file_bytes(first_frame_url)
            if not first_frame_bytes:
                raise ValueError("Failed to download first frame image from S3")
        if last_frame_url:
            last_frame_bytes = get_file_bytes(last_frame_url)
            if not last_frame_bytes:
                raise ValueError("Failed to download last frame image from S3")
    elif generation_type == "image_to_video" and attachment_urls:
        reference_images_bytes = []
        for i, url in enumerate(attachment_urls):
            img_bytes = get_file_bytes(url)
            if not img_bytes:
                raise ValueError(f"Failed to download reference image {i + 1} from S3")
            reference_images_bytes.append(img_bytes)

    async def _call_generate() -> Tuple[bytes, str, float]:
        return await generate_video(
            prompt=prompt,
            first_frame_image=first_frame_bytes,
            last_frame_image=last_frame_bytes,
            reference_images=reference_images_bytes,
            negative_prompt=negative_prompt,
            aspect_ratio=aspect_ratio,
            duration_seconds=duration_seconds,
            model=model,
            # poll_interval=settings.VEO_POLL_INTERVAL,
            timeout_seconds=settings.VEO_TIMEOUT,
        )

    try:
        video_bytes, _, request_duration = await _call_generate()
    except Exception as e:
        # On RESOURCE_EXHAUSTED, rotate API key and retry once
        if is_resource_exhausted_error(e) and api_key_manager.rotation_enabled:
            rotated = api_key_manager.rotate_key()
            if rotated:
                logger.warning("RESOURCE_EXHAUSTED during video generation, rotated key. Retrying...")
                video_bytes, _, request_duration = await _call_generate()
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