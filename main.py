from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from dotenv import load_dotenv
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware

from config import settings
from logger import setup_logging, get_logger
from services.database import create_db_pool, close_db_pool
from routers.project import router as project_router
from routers.video import router as video_router
from routers.upload import router as upload_router
from routers.setting import router as setting_router
from limiter import limiter
from error import setup_error_handlers
from middleware.request_logging import RequestLoggingMiddleware, SecurityHeadersMiddleware

load_dotenv()
setup_logging()
logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifecycle management."""
    await create_db_pool()
    logger.info("Database pool created")

    # Load API keys from DB (overrides .env keys if DB has active keys)
    from services.api_key_manager import api_key_manager
    await api_key_manager.reload_keys_from_db()

    yield
    await close_db_pool()
    logger.info("Database pool closed")


app = FastAPI(
    title="Veo Video Generation API",
    description="Generate videos using Google Veo API with S3 storage",
    version="1.0.0",
    lifespan=lifespan,
    docs_url="/docs" if settings.ENVIRONMENT != "production" else None,
    redoc_url="/redoc" if settings.ENVIRONMENT != "production" else None,
    openapi_url="/openapi.json" if settings.ENVIRONMENT != "production" else None,
)

# Rate limiter
app.state.limiter = limiter

# Error handlers
setup_error_handlers(app)
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

# Middleware (LIFO order — last added, first executed)
app.add_middleware(SlowAPIMiddleware)
app.add_middleware(SecurityHeadersMiddleware)
app.add_middleware(RequestLoggingMiddleware)

# CORS (added last so it executes first)
if settings.ENVIRONMENT != "production":
    logger.info("CORS is enabled for development environment.")
    allowed_origins = ["*"]
else:
    allowed_origins: list[str] = [
        "http://localhost:3000",
        "http://localhost:8000",
    ]

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True if allowed_origins != ["*"] else False,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register routers
app.include_router(project_router)
app.include_router(video_router)
app.include_router(upload_router)
app.include_router(setting_router)


@app.get("/", tags=["Health"])
async def root():
    return {"message": "Welcome to Veo Video Generation API", "version": "1.0.0"}


@app.get("/health", tags=["Health"])
async def health_check():
    return {"status": "healthy", "service": "veo-video-poc"}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "main:app",
        host=settings.HOST,
        port=settings.PORT,
        reload=settings.ENVIRONMENT != "production",
    )