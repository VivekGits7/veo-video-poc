"""Reusable error response models and base response for Swagger documentation."""

from typing import Optional, List

from pydantic import BaseModel, Field, ConfigDict


# ==================== BASE RESPONSE ====================


class BaseResponse(BaseModel):
    """Base response model for all API responses."""
    success: bool = Field(default=True, description="Whether the request was successful")
    message: str = Field(default="", description="Human-readable response message")


# ==================== SWAGGER ERROR RESPONSE MODELS ====================


class ErrorDetail(BaseModel):
    field: str = Field(..., description="Dot-separated path to the invalid field", examples=["body.email"])
    message: str = Field(..., description="Human-readable validation error message", examples=["value is not valid"])
    type: str = Field(..., description="Machine-readable error type identifier", examples=["value_error"])


class ErrorBody(BaseModel):
    status_code: int = Field(..., description="HTTP status code of the error", examples=[400])
    status_message: str = Field(..., description="HTTP status text", examples=["BAD REQUEST"])
    message: str = Field(..., description="User-friendly error message", examples=["Invalid request."])
    code: Optional[str] = Field(None, description="Machine-readable error code", examples=["BAD_REQUEST"])
    details: Optional[List[ErrorDetail]] = Field(None, description="Field validation errors (only for 422)")


class BadRequestResponse(BaseModel):
    success: bool = Field(default=False, description="Always false for error responses")
    error: ErrorBody = Field(..., description="Error details")
    model_config = ConfigDict(json_schema_extra={"example": {"success": False, "error": {"status_code": 400, "status_message": "BAD REQUEST", "message": "Invalid request. Please check your input.", "code": "BAD_REQUEST"}}})


class NotFoundResponse(BaseModel):
    success: bool = Field(default=False, description="Always false for error responses")
    error: ErrorBody = Field(..., description="Error details")
    model_config = ConfigDict(json_schema_extra={"example": {"success": False, "error": {"status_code": 404, "status_message": "NOT FOUND", "message": "The requested resource was not found.", "code": "NOT_FOUND"}}})


class ConflictResponse(BaseModel):
    success: bool = Field(default=False, description="Always false for error responses")
    error: ErrorBody = Field(..., description="Error details")
    model_config = ConfigDict(json_schema_extra={"example": {"success": False, "error": {"status_code": 409, "status_message": "CONFLICT", "message": "This resource already exists.", "code": "CONFLICT"}}})


class ValidationErrorResponse(BaseModel):
    success: bool = Field(default=False, description="Always false for error responses")
    error: ErrorBody = Field(..., description="Error details with per-field validation errors")
    model_config = ConfigDict(json_schema_extra={"example": {"success": False, "error": {"status_code": 422, "status_message": "UNPROCESSABLE ENTITY", "message": "Please check your input and try again.", "code": "VALIDATION_ERROR", "details": [{"field": "body.name", "message": "field required", "type": "missing"}]}}})


class RateLimitResponse(BaseModel):
    success: bool = Field(default=False, description="Always false for error responses")
    error: ErrorBody = Field(..., description="Error details")
    model_config = ConfigDict(json_schema_extra={"example": {"success": False, "error": {"status_code": 429, "status_message": "TOO MANY REQUESTS", "message": "Rate limit exceeded. Please try again later.", "code": "RATE_LIMITED"}}})


class InternalServerErrorResponse(BaseModel):
    success: bool = Field(default=False, description="Always false for error responses")
    error: ErrorBody = Field(..., description="Error details")
    model_config = ConfigDict(json_schema_extra={"example": {"success": False, "error": {"status_code": 500, "status_message": "INTERNAL SERVER ERROR", "message": "Something went wrong. Please try again later.", "code": "INTERNAL_ERROR"}}})


class BadGatewayResponse(BaseModel):
    success: bool = Field(default=False, description="Always false for error responses")
    error: ErrorBody = Field(..., description="Error details")
    model_config = ConfigDict(json_schema_extra={"example": {"success": False, "error": {"status_code": 502, "status_message": "BAD GATEWAY", "message": "Service temporarily unavailable. Please try again later.", "code": "EXTERNAL_SERVICE_ERROR"}}})


# ==================== COMMON SWAGGER RESPONSES ====================

COMMON_ERROR_RESPONSES = {
    422: {"model": ValidationErrorResponse, "description": "Request body failed schema validation"},
    429: {"model": RateLimitResponse, "description": "Rate limit exceeded for this endpoint"},
    500: {"model": InternalServerErrorResponse, "description": "Unexpected server error"},
}