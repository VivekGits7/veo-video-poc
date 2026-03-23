"""Generated video model with database operations."""

import uuid
from typing import Optional, List

from services.database import execute_query, execute_query_one, execute_command, execute_command_with_return
from logger import get_logger

logger = get_logger(__name__)


class GeneratedVideo:
    def __init__(self, **kwargs):
        self.video_id = kwargs.get("video_id")
        self.project_id = kwargs.get("project_id")
        self.prompt = kwargs.get("prompt")
        self.negative_prompt = kwargs.get("negative_prompt")
        self.generation_type = kwargs.get("generation_type")
        self.model = kwargs.get("model")
        self.model_type = kwargs.get("model_type")
        self.aspect_ratio = kwargs.get("aspect_ratio")
        self.duration_seconds = kwargs.get("duration_seconds")
        self.video_url = kwargs.get("video_url")
        self.s3_key = kwargs.get("s3_key")
        self.first_frame_url = kwargs.get("first_frame_url")
        self.last_frame_url = kwargs.get("last_frame_url")
        self.status = kwargs.get("status", "pending")
        self.generation_time_seconds = kwargs.get("generation_time_seconds")
        self.error_message = kwargs.get("error_message")
        self.created_at = kwargs.get("created_at")
        self.updated_at = kwargs.get("updated_at")

    @classmethod
    async def find_by_id(cls, video_id: str) -> Optional["GeneratedVideo"]:
        query = "SELECT * FROM generated_videos WHERE video_id = $1"
        result = await execute_query_one(query, uuid.UUID(video_id))
        return cls(**dict(result)) if result else None

    @classmethod
    async def create(
        cls,
        project_id: str,
        prompt: str,
        generation_type: str,
        model: str,
        model_type: str,
        aspect_ratio: str,
        duration_seconds: int,
        negative_prompt: Optional[str] = None,
        first_frame_url: Optional[str] = None,
        last_frame_url: Optional[str] = None,
    ) -> Optional["GeneratedVideo"]:
        query = """
            INSERT INTO generated_videos (
                video_id, project_id, prompt, negative_prompt, generation_type,
                model, model_type, aspect_ratio, duration_seconds,
                first_frame_url, last_frame_url, status, created_at, updated_at
            )
            VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, 'pending', NOW(), NOW())
            RETURNING *
        """
        result = await execute_command_with_return(
            query,
            uuid.uuid4(),
            uuid.UUID(project_id),
            prompt,
            negative_prompt,
            generation_type,
            model,
            model_type,
            aspect_ratio,
            duration_seconds,
            first_frame_url,
            last_frame_url,
        )
        return cls(**dict(result)) if result else None

    @classmethod
    async def find_by_project(
        cls, project_id: str, limit: int = 50, offset: int = 0
    ) -> List["GeneratedVideo"]:
        query = """
            SELECT * FROM generated_videos
            WHERE project_id = $1 AND status != 'deleted'
            ORDER BY created_at DESC
            LIMIT $2 OFFSET $3
        """
        results = await execute_query(query, uuid.UUID(project_id), limit, offset)
        return [cls(**dict(r)) for r in results]

    @classmethod
    async def count_by_project(cls, project_id: str) -> int:
        query = """
            SELECT COUNT(*) as count FROM generated_videos
            WHERE project_id = $1 AND status != 'deleted'
        """
        result = await execute_query_one(query, uuid.UUID(project_id))
        return result["count"] if result else 0

    async def update_status(
        self,
        status: str,
        video_url: Optional[str] = None,
        s3_key: Optional[str] = None,
        generation_time_seconds: Optional[float] = None,
        error_message: Optional[str] = None,
    ) -> bool:
        query = """
            UPDATE generated_videos
            SET status = $2,
                video_url = COALESCE($3, video_url),
                s3_key = COALESCE($4, s3_key),
                generation_time_seconds = COALESCE($5, generation_time_seconds),
                error_message = COALESCE($6, error_message),
                updated_at = NOW()
            WHERE video_id = $1
        """
        await execute_command(
            query,
            self.video_id,
            status,
            video_url,
            s3_key,
            generation_time_seconds,
            error_message,
        )
        return True

    async def delete(self) -> bool:
        query = "UPDATE generated_videos SET status = 'deleted', updated_at = NOW() WHERE video_id = $1"
        await execute_command(query, self.video_id)
        return True

    def to_dict(self) -> dict:
        return {
            "video_id": str(self.video_id),
            "project_id": str(self.project_id),
            "prompt": self.prompt,
            "negative_prompt": self.negative_prompt,
            "generation_type": self.generation_type,
            "model": self.model,
            "model_type": self.model_type,
            "aspect_ratio": self.aspect_ratio,
            "duration_seconds": self.duration_seconds,
            "video_url": self.video_url,
            "s3_key": self.s3_key,
            "first_frame_url": self.first_frame_url,
            "last_frame_url": self.last_frame_url,
            "status": self.status,
            "generation_time_seconds": self.generation_time_seconds,
            "error_message": self.error_message,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }
