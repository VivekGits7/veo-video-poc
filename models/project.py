"""Project model with database operations."""

import uuid
from typing import Optional, List

from services.database import execute_query, execute_query_one, execute_command, execute_command_with_return
from logger import get_logger

logger = get_logger(__name__)


class Project:
    def __init__(self, **kwargs):
        self.project_id = kwargs.get("project_id")
        self.name = kwargs.get("name")
        self.description = kwargs.get("description")
        self.status = kwargs.get("status", "active")
        self.created_at = kwargs.get("created_at")
        self.updated_at = kwargs.get("updated_at")

    @classmethod
    async def find_by_id(cls, project_id: str) -> Optional["Project"]:
        query = "SELECT * FROM projects WHERE project_id = $1"
        result = await execute_query_one(query, uuid.UUID(project_id))
        return cls(**dict(result)) if result else None

    @classmethod
    async def create(cls, name: str, description: Optional[str] = None) -> Optional["Project"]:
        query = """
            INSERT INTO projects (project_id, name, description, status, created_at, updated_at)
            VALUES ($1, $2, $3, 'active', NOW(), NOW())
            RETURNING *
        """
        result = await execute_command_with_return(query, uuid.uuid4(), name, description)
        return cls(**dict(result)) if result else None

    @classmethod
    async def get_all(cls, limit: int = 50, offset: int = 0) -> List["Project"]:
        query = """
            SELECT * FROM projects
            WHERE status = 'active'
            ORDER BY created_at DESC
            LIMIT $1 OFFSET $2
        """
        results = await execute_query(query, limit, offset)
        return [cls(**dict(r)) for r in results]

    @classmethod
    async def count_all(cls) -> int:
        query = "SELECT COUNT(*) as count FROM projects WHERE status = 'active'"
        result = await execute_query_one(query)
        return result["count"] if result else 0

    async def update(self, name: Optional[str] = None, description: Optional[str] = None) -> bool:
        query = """
            UPDATE projects
            SET name = COALESCE($2, name),
                description = COALESCE($3, description),
                updated_at = NOW()
            WHERE project_id = $1
        """
        await execute_command(query, self.project_id, name, description)
        return True

    async def delete(self) -> bool:
        query = "UPDATE projects SET status = 'deleted', updated_at = NOW() WHERE project_id = $1"
        await execute_command(query, self.project_id)
        return True

    def to_dict(self) -> dict:
        return {
            "project_id": str(self.project_id),
            "name": self.name,
            "description": self.description,
            "status": self.status,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }
