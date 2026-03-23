"""Project router for CRUD operations."""

from fastapi import APIRouter, HTTPException, Request, Query, status

from models.project import Project
from schema.schemas import (
    CreateProjectRequest,
    UpdateProjectRequest,
    CreateProjectResponse,
    ProjectData,
    ProjectListResponse,
    ProjectListItem,
)
from schema.response import BaseResponse, COMMON_ERROR_RESPONSES, BadRequestResponse, NotFoundResponse
from error import AppException, NotFoundException, BadRequestException, validate_uuid
from limiter import limiter
from logger import get_logger

logger = get_logger(__name__)

router = APIRouter(prefix="/api/projects", tags=["Projects"])


@router.post(
    "",
    response_model=CreateProjectResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create new project",
    responses={
        **COMMON_ERROR_RESPONSES,
        201: {
            "model": CreateProjectResponse,
            "description": "Project created successfully",
        },
        400: {
            "model": BadRequestResponse,
            "description": "Invalid input data",
        },
    },
)
@limiter.limit("30/minute")
async def create_project(
    request: Request,
    data: CreateProjectRequest,
) -> CreateProjectResponse:
    """
    Create a new project for organizing video generations.

    - **name** (str, required): Project name (1-255 chars)
    - **description** (str, optional): Project description (max 1000 chars)
    """
    try:
        project = await Project.create(name=data.name, description=data.description)
        if not project:
            raise HTTPException(status_code=500, detail="Failed to create project")

        return CreateProjectResponse(
            success=True,
            message="Project created successfully",
            data=ProjectData(**project.to_dict()),
        )
    except (HTTPException, AppException):
        raise
    except Exception as e:
        logger.error(f"Create project error: {str(e)}")
        raise HTTPException(status_code=500, detail="Internal server error")


@router.get(
    "",
    response_model=ProjectListResponse,
    summary="List all projects",
    responses={
        **COMMON_ERROR_RESPONSES,
        200: {
            "model": ProjectListResponse,
            "description": "Paginated list of projects",
        },
    },
)
@limiter.limit("30/minute")
async def list_projects(
    request: Request,
    limit: int = Query(default=50, ge=1, le=100, description="Items per page"),
    offset: int = Query(default=0, ge=0, description="Number of items to skip"),
) -> ProjectListResponse:
    """
    List all active projects with pagination.

    - **limit** (query, optional): Items per page (1-100). Default: `50`
    - **offset** (query, optional): Skip items. Default: `0`
    """
    try:
        projects = await Project.get_all(limit=limit, offset=offset)
        total = await Project.count_all()

        return ProjectListResponse(
            success=True,
            message=f"Found {total} projects",
            data=[ProjectListItem(**p.to_dict()) for p in projects],
            total=total,
            limit=limit,
            offset=offset,
        )
    except (HTTPException, AppException):
        raise
    except Exception as e:
        logger.error(f"List projects error: {str(e)}")
        raise HTTPException(status_code=500, detail="Internal server error")


@router.get(
    "/{project_id}",
    response_model=CreateProjectResponse,
    summary="Get project by ID",
    responses={
        **COMMON_ERROR_RESPONSES,
        200: {
            "model": CreateProjectResponse,
            "description": "Project found and returned",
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
async def get_project(
    request: Request,
    project_id: str,
) -> CreateProjectResponse:
    """
    Get a project by its UUID.

    - **project_id** (path): Project UUID
    """
    try:
        validate_uuid((project_id, "project_id"))

        project = await Project.find_by_id(project_id)
        if not project or project.status == "deleted":
            raise NotFoundException("Project not found")

        return CreateProjectResponse(
            success=True,
            message="Project retrieved successfully",
            data=ProjectData(**project.to_dict()),
        )
    except (HTTPException, AppException):
        raise
    except Exception as e:
        logger.error(f"Get project error: {str(e)}")
        raise HTTPException(status_code=500, detail="Internal server error")


@router.patch(
    "/{project_id}",
    response_model=CreateProjectResponse,
    summary="Update project",
    responses={
        **COMMON_ERROR_RESPONSES,
        200: {
            "model": CreateProjectResponse,
            "description": "Project updated successfully",
        },
        400: {
            "model": BadRequestResponse,
            "description": "Invalid input data or malformed UUID",
        },
        404: {
            "model": NotFoundResponse,
            "description": "Project not found",
        },
    },
)
@limiter.limit("30/minute")
async def update_project(
    request: Request,
    project_id: str,
    data: UpdateProjectRequest,
) -> CreateProjectResponse:
    """
    Update a project's name and/or description.

    - **project_id** (path): Project UUID
    - **name** (str, optional): Updated project name (1-255 chars)
    - **description** (str, optional): Updated project description (max 1000 chars)
    """
    try:
        validate_uuid((project_id, "project_id"))

        if data.name is None and data.description is None:
            raise BadRequestException("At least one of 'name' or 'description' must be provided")

        project = await Project.find_by_id(project_id)
        if not project or project.status == "deleted":
            raise NotFoundException("Project not found")

        await project.update(name=data.name, description=data.description)

        project = await Project.find_by_id(project_id)

        return CreateProjectResponse(
            success=True,
            message="Project updated successfully",
            data=ProjectData(**project.to_dict()),
        )
    except (HTTPException, AppException):
        raise
    except Exception as e:
        logger.error(f"Update project error: {str(e)}")
        raise HTTPException(status_code=500, detail="Internal server error")


@router.delete(
    "/{project_id}",
    response_model=BaseResponse,
    summary="Delete project",
    responses={
        **COMMON_ERROR_RESPONSES,
        200: {
            "model": BaseResponse,
            "description": "Project deleted successfully",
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
@limiter.limit("10/minute")
async def delete_project(
    request: Request,
    project_id: str,
) -> BaseResponse:
    """
    Soft delete a project.

    - **project_id** (path): Project UUID
    - Note: This soft deletes the project (sets status to 'deleted')
    """
    try:
        validate_uuid((project_id, "project_id"))

        project = await Project.find_by_id(project_id)
        if not project or project.status == "deleted":
            raise NotFoundException("Project not found")

        await project.delete()

        return BaseResponse(
            success=True,
            message="Project deleted successfully",
        )
    except (HTTPException, AppException):
        raise
    except Exception as e:
        logger.error(f"Delete project error: {str(e)}")
        raise HTTPException(status_code=500, detail="Internal server error")