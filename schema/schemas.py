"""Feature-specific request/response schemas and enums."""

from enum import Enum
from typing import Optional, List

from pydantic import BaseModel, Field, ConfigDict, field_validator

from schema.response import BaseResponse


# ==================== ENUMS ====================


class GenerationType(str, Enum):
    """Type of video generation."""
    TEXT_TO_VIDEO = "text_to_video"
    IMAGE_TO_VIDEO = "image_to_video"
    FRAMES_TO_VIDEO = "frames_to_video"


class ModelType(str, Enum):
    """Veo model type selection."""
    FAST = "fast"
    QUALITY = "quality"


class AspectRatio(str, Enum):
    """Video aspect ratio."""
    LANDSCAPE = "16:9"
    PORTRAIT = "9:16"


class VideoStatus(str, Enum):
    """Status of video generation."""
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"
    DELETED = "deleted"


class ProjectStatus(str, Enum):
    """Status of a project."""
    ACTIVE = "active"
    DELETED = "deleted"


class UploadFolder(str, Enum):
    """Upload folder types for S3 storage."""
    ATTACHMENT = "attachment"
    VIDEO = "video"


# ==================== PROJECT SCHEMAS ====================


class CreateProjectRequest(BaseModel):
    """Request to create a new project."""
    name: str = Field(
        ..., min_length=1, max_length=255,
        description="Project name",
        examples=["My Video Project"],
    )
    description: Optional[str] = Field(
        None, max_length=1000,
        description="Optional project description",
        examples=["A project for generating product demo videos"],
    )

    @field_validator("name")
    @classmethod
    def validate_name(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Name cannot be empty")
        return v


class UpdateProjectRequest(BaseModel):
    """Request to update a project."""
    name: Optional[str] = Field(
        None, min_length=1, max_length=255,
        description="Updated project name",
        examples=["Updated Project Name"],
    )
    description: Optional[str] = Field(
        None, max_length=1000,
        description="Updated project description",
        examples=["Updated description for the project"],
    )

    @field_validator("name")
    @classmethod
    def validate_name(cls, v: Optional[str]) -> Optional[str]:
        if v is not None:
            v = v.strip()
            if not v:
                raise ValueError("Name cannot be empty")
        return v


class ProjectData(BaseModel):
    """Typed response data model for project."""
    project_id: str = Field(..., description="Unique UUID of the project", examples=["c9636f46-1080-4729-8f88-d2acd16fcfe7"])
    name: str = Field(..., description="Project name", examples=["My Video Project"])
    description: Optional[str] = Field(None, description="Project description", examples=["A demo project"])
    status: str = Field(..., description="Project status", examples=["active"])
    created_at: Optional[str] = Field(None, description="ISO 8601 creation timestamp", examples=["2025-01-15T10:30:00"])
    updated_at: Optional[str] = Field(None, description="ISO 8601 update timestamp", examples=["2025-01-15T10:30:00"])


class CreateProjectResponse(BaseResponse):
    """Response after creating a project."""
    data: ProjectData = Field(..., description="Created project data")
    model_config = ConfigDict(json_schema_extra={"example": {"success": True, "message": "Project created successfully", "data": {"project_id": "c9636f46-1080-4729-8f88-d2acd16fcfe7", "name": "My Video Project", "description": "A demo project", "status": "active", "created_at": "2025-01-15T10:30:00", "updated_at": "2025-01-15T10:30:00"}}})


class ProjectListItem(BaseModel):
    """Single project item in list responses."""
    project_id: str = Field(..., description="Project UUID", examples=["c9636f46-1080-4729-8f88-d2acd16fcfe7"])
    name: str = Field(..., description="Project name", examples=["My Video Project"])
    description: Optional[str] = Field(None, description="Project description")
    status: str = Field(..., description="Project status", examples=["active"])
    created_at: Optional[str] = Field(None, description="Creation timestamp")


class ProjectListResponse(BaseResponse):
    """Paginated list of projects."""
    data: List[ProjectListItem] = Field(..., description="List of projects")
    total: int = Field(..., description="Total number of projects", examples=[10])
    limit: int = Field(..., description="Items per page", examples=[50])
    offset: int = Field(..., description="Items skipped", examples=[0])
    model_config = ConfigDict(json_schema_extra={"example": {"success": True, "message": "Found 10 projects", "data": [{"project_id": "c9636f46-1080-4729-8f88-d2acd16fcfe7", "name": "My Video Project", "description": "A demo project", "status": "active", "created_at": "2025-01-15T10:30:00"}], "total": 10, "limit": 50, "offset": 0}})


# ==================== FILE ATTACHMENT ====================


class FileAttachment(BaseModel):
    """File attachment metadata with S3 URL."""
    file_name: str = Field(..., min_length=1, max_length=255, description="File name", examples=["reference.jpg"])
    file_url: str = Field(..., description="S3 URL to access the file", examples=["https://bucket.s3.amazonaws.com/attachments/reference.jpg"])
    mime_type: str = Field(..., description="MIME type of the file", examples=["image/jpeg"])
    size: Optional[int] = Field(default=None, description="File size in bytes", examples=[1024])


# ==================== VIDEO GENERATION SCHEMAS ====================


class GenerateVideoRequest(BaseModel):
    """Request to generate a video using Veo API."""
    prompt: str = Field(
        ..., min_length=1, max_length=5000,
        description="Text prompt for video generation",
        examples=["A serene sunset over the ocean with gentle waves crashing on the shore"],
    )
    negative_prompt: Optional[str] = Field(
        None, max_length=2000,
        description="What to avoid in the video",
        examples=["blurry, distorted, low quality, text overlay"],
    )
    generation_type: GenerationType = Field(
        ...,
        description="Video generation mode: 'text_to_video' (no attachment), 'image_to_video' (reference image), 'frames_to_video' (first + last frame interpolation)",
        examples=["text_to_video"],
    )
    attachments: Optional[List[FileAttachment]] = Field(
        None,
        description="Reference image attachments, up to 3 images (required when generation_type is 'image_to_video')",
        max_length=3,
    )
    first_frame: Optional[FileAttachment] = Field(
        None,
        description="First frame image attachment (required when generation_type is 'frames_to_video')",
    )
    last_frame: Optional[FileAttachment] = Field(
        None,
        description="Last frame image attachment (optional for 'frames_to_video' — enables interpolation between two frames)",
    )
    model_type: ModelType = Field(
        default=ModelType.FAST,
        description="Model type: 'fast' (veo-3.0) or 'quality' (veo-3.1)",
        examples=["fast"],
    )
    aspect_ratio: AspectRatio = Field(
        default=AspectRatio.LANDSCAPE,
        description="Video aspect ratio: '16:9' (landscape) or '9:16' (portrait)",
        examples=["16:9"],
    )

    @field_validator("prompt")
    @classmethod
    def validate_prompt(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Prompt cannot be empty")
        return v


class VideoData(BaseModel):
    """Typed response data model for a generated video."""
    video_id: str = Field(..., description="Unique UUID of the video", examples=["a1b2c3d4-5678-90ab-cdef-1234567890ab"])
    project_id: str = Field(..., description="Project UUID", examples=["c9636f46-1080-4729-8f88-d2acd16fcfe7"])
    prompt: str = Field(..., description="Generation prompt used", examples=["A serene sunset over the ocean"])
    negative_prompt: Optional[str] = Field(None, description="Negative prompt used")
    generation_type: str = Field(..., description="Generation type used", examples=["text_to_video"])
    model: str = Field(..., description="Veo model used", examples=["veo-3.0-generate-preview"])
    model_type: str = Field(..., description="Model type selected", examples=["fast"])
    aspect_ratio: str = Field(..., description="Aspect ratio", examples=["16:9"])
    duration_seconds: int = Field(..., description="Video duration in seconds", examples=[8])
    video_url: Optional[str] = Field(None, description="S3 URL of generated video")
    first_frame_url: Optional[str] = Field(None, description="First frame image URL")
    last_frame_url: Optional[str] = Field(None, description="Last frame image URL")
    status: str = Field(..., description="Generation status", examples=["completed"])
    generation_time_seconds: Optional[float] = Field(None, description="Time taken to generate in seconds", examples=[120.5])
    error_message: Optional[str] = Field(None, description="Error message if failed")
    created_at: Optional[str] = Field(None, description="Creation timestamp")
    updated_at: Optional[str] = Field(None, description="Update timestamp")


class GenerateVideoResponse(BaseResponse):
    """Response after initiating video generation."""
    data: VideoData = Field(..., description="Generated video data")
    model_config = ConfigDict(json_schema_extra={"example": {"success": True, "message": "Video generated successfully", "data": {"video_id": "a1b2c3d4-5678-90ab-cdef-1234567890ab", "project_id": "c9636f46-1080-4729-8f88-d2acd16fcfe7", "prompt": "A serene sunset over the ocean", "negative_prompt": None, "generation_type": "text_to_video", "model": "veo-3.0-generate-preview", "model_type": "fast", "aspect_ratio": "16:9", "duration_seconds": 8, "video_url": "https://bucket.s3.region.amazonaws.com/uploads/videos/project-id/video.mp4", "first_frame_url": None, "last_frame_url": None, "status": "completed", "generation_time_seconds": 120.5, "error_message": None, "created_at": "2025-01-15T10:30:00", "updated_at": "2025-01-15T10:32:00"}}})


class VideoListResponse(BaseResponse):
    """Paginated list of generated videos for a project."""
    data: List[VideoData] = Field(..., description="List of generated videos")
    total: int = Field(..., description="Total number of videos", examples=[5])
    limit: int = Field(..., description="Items per page", examples=[50])
    offset: int = Field(..., description="Items skipped", examples=[0])
    model_config = ConfigDict(json_schema_extra={"example": {"success": True, "message": "Found 5 videos", "data": [{"video_id": "a1b2c3d4-5678-90ab-cdef-1234567890ab", "project_id": "c9636f46-1080-4729-8f88-d2acd16fcfe7", "prompt": "A serene sunset", "negative_prompt": None, "generation_type": "text_to_video", "model": "veo-3.0-generate-preview", "model_type": "fast", "aspect_ratio": "16:9", "duration_seconds": 8, "video_url": "https://bucket.s3.region.amazonaws.com/uploads/videos/video.mp4", "first_frame_url": None, "last_frame_url": None, "status": "completed", "generation_time_seconds": 120.5, "error_message": None, "created_at": "2025-01-15T10:30:00", "updated_at": "2025-01-15T10:32:00"}], "total": 5, "limit": 50, "offset": 0}})


# ==================== UPLOAD SCHEMAS ====================


# ==================== SETTINGS / API KEY SCHEMAS ====================


class AddApiKeyRequest(BaseModel):
    """Request to add a new API key."""
    key_name: str = Field(
        ..., min_length=1, max_length=100,
        description="A label for this API key",
        examples=["gemini-key-1"],
    )
    api_key: str = Field(
        ..., min_length=10, max_length=255,
        description="The raw Google Gemini API key",
        examples=["AIzaSy..."],
    )

    @field_validator("key_name")
    @classmethod
    def validate_key_name(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Key name cannot be empty")
        return v


class UpdateApiKeyRequest(BaseModel):
    """Request to update an existing API key."""
    key_name: Optional[str] = Field(
        None, min_length=1, max_length=100,
        description="Updated label for this API key",
        examples=["gemini-key-updated"],
    )
    api_key: Optional[str] = Field(
        None, min_length=10, max_length=255,
        description="New raw Google Gemini API key",
        examples=["AIzaSy..."],
    )


class ApiKeyData(BaseModel):
    """API key data with masked key value."""
    key_id: str = Field(..., description="UUID of the API key", examples=["a1b2c3d4-5678-90ab-cdef-1234567890ab"])
    key_name: str = Field(..., description="Label for this key", examples=["gemini-key-1"])
    masked_key: str = Field(..., description="Masked API key (first 8 + last 4 chars)", examples=["AIzaSyBv***WA1M"])
    is_active: bool = Field(..., description="Whether this key is active for rotation", examples=[True])
    created_at: Optional[str] = Field(None, description="Creation timestamp")
    updated_at: Optional[str] = Field(None, description="Update timestamp")


class ApiKeyResponse(BaseResponse):
    """Response with a single API key."""
    data: ApiKeyData = Field(..., description="API key data")
    model_config = ConfigDict(json_schema_extra={"example": {"success": True, "message": "API key added", "data": {"key_id": "a1b2c3d4-5678-90ab-cdef-1234567890ab", "key_name": "gemini-key-1", "masked_key": "AIzaSyBv***WA1M", "is_active": True, "created_at": "2025-01-15T10:30:00", "updated_at": "2025-01-15T10:30:00"}}})


class ApiKeyListResponse(BaseResponse):
    """Response with list of API keys."""
    data: List[ApiKeyData] = Field(..., description="List of API keys")
    total: int = Field(..., description="Total number of keys", examples=[3])
    model_config = ConfigDict(json_schema_extra={"example": {"success": True, "message": "Found 3 API keys", "data": [{"key_id": "a1b2c3d4-5678-90ab-cdef-1234567890ab", "key_name": "gemini-key-1", "masked_key": "AIzaSyBv***WA1M", "is_active": True, "created_at": "2025-01-15T10:30:00", "updated_at": "2025-01-15T10:30:00"}], "total": 3}})


class ApiRotationData(BaseModel):
    """API rotation status data."""
    rotation_enabled: bool = Field(..., description="Whether API key rotation is enabled", examples=[True])
    total_keys: int = Field(..., description="Total number of API keys", examples=[3])
    active_keys: int = Field(..., description="Number of active API keys", examples=[2])


class ApiRotationResponse(BaseResponse):
    """Response with API rotation status."""
    data: ApiRotationData = Field(..., description="Rotation status data")
    model_config = ConfigDict(json_schema_extra={"example": {"success": True, "message": "API rotation is enabled", "data": {"rotation_enabled": True, "total_keys": 3, "active_keys": 2}}})


class ToggleRotationRequest(BaseModel):
    """Request to toggle API rotation."""
    enabled: bool = Field(..., description="Enable or disable API key rotation", examples=[True])


# ==================== UPLOAD SCHEMAS ====================


class PresignedUploadData(BaseModel):
    """Presigned upload URL response data."""
    base_url: str = Field(..., description="S3 presigned POST base URL", examples=["https://bucket.s3.amazonaws.com/"])
    fields: dict = Field(..., description="Form fields to include in the upload request")
    object_key: str = Field(..., description="S3 object key for the uploaded file", examples=["uploads/attachments/image.png"])
    file_url: str = Field(..., description="Full S3 URL of the uploaded file", examples=["https://bucket.s3.region.amazonaws.com/uploads/attachments/image.png"])


class PresignedUploadResponse(BaseResponse):
    """Response with presigned upload URL data."""
    data: PresignedUploadData = Field(..., description="Presigned upload URL data")
    model_config = ConfigDict(json_schema_extra={"example": {"success": True, "message": "Presigned upload URL generated successfully", "data": {"base_url": "https://bucket.s3.amazonaws.com/", "fields": {"key": "uploads/attachments/image.png", "Content-Type": "image/png"}, "object_key": "uploads/attachments/image.png", "file_url": "https://bucket.s3.region.amazonaws.com/uploads/attachments/image.png"}}})