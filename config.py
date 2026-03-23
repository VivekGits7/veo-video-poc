from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field


class Settings(BaseSettings):
    # ==================== SERVER CONFIGURATION ====================
    HOST: str = Field(default="0.0.0.0", description="Server host")
    PORT: int = Field(default=8000, description="Server port")
    ENVIRONMENT: str = Field(default="development", description="Environment")
    LOG_LEVEL: str = Field(default="INFO", description="Log level")

    # ==================== DATABASE CONFIGURATION ====================
    POSTGRES_DB_HOST: str = Field(default="localhost", description="DB host")
    POSTGRES_DB_PORT: int = Field(default=5432, description="DB port")
    POSTGRES_DB_NAME: str = Field(default="veo_video_poc", description="DB name")
    POSTGRES_DB_USER: str = Field(default="postgres", description="DB user")
    POSTGRES_DB_PASSWORD: str = Field(default="", description="DB password")

    # ==================== GOOGLE GEMINI / VEO CONFIGURATION ====================
    GOOGLE_API_KEY: str = Field(default="", description="Primary Google API key")
    API_ROTATION: bool = Field(default=False, description="Enable API key rotation")
    GOOGLE_API_KEY_1: str = Field(default="", description="Rotation key 1")
    GOOGLE_API_KEY_2: str = Field(default="", description="Rotation key 2")
    GOOGLE_API_KEY_3: str = Field(default="", description="Rotation key 3")
    GOOGLE_API_KEY_4: str = Field(default="", description="Rotation key 4")
    GOOGLE_API_KEY_5: str = Field(default="", description="Rotation key 5")
    GOOGLE_API_KEY_6: str = Field(default="", description="Rotation key 6")
    GOOGLE_API_KEY_7: str = Field(default="", description="Rotation key 7")
    GOOGLE_API_KEY_8: str = Field(default="", description="Rotation key 8")
    GOOGLE_API_KEY_9: str = Field(default="", description="Rotation key 9")
    GOOGLE_API_KEY_10: str = Field(default="", description="Rotation key 10")

    # Veo Model Configuration
    VEO_MODEL_FAST: str = Field(default="veo-3.0-generate-preview", description="Veo fast model")
    VEO_MODEL_QUALITY: str = Field(default="veo-3.1-generate-preview", description="Veo quality model")
    VEO_DEFAULT_DURATION: int = Field(default=8, description="Default video duration in seconds")
    VEO_POLL_INTERVAL: int = Field(default=10, description="Polling interval for video generation")
    VEO_TIMEOUT: int = Field(default=600, description="Video generation timeout in seconds")

    # ==================== ENCRYPTION ====================
    ENCRYPTION_KEY: str = Field(default="", description="Fernet encryption key for API key storage")

    # ==================== AWS S3 CONFIGURATION ====================
    AWS_REGION: str = Field(default="ap-south-1", description="AWS region")
    AWS_ACCESS_KEY_ID: str = Field(default="", description="AWS access key ID")
    AWS_SECRET_ACCESS_KEY: str = Field(default="", description="AWS secret access key")
    AWS_BUCKET_NAME: str = Field(default="", description="S3 bucket name")
    S3_PRESIGNED_URL_EXPIRY: int = Field(default=3600, description="Presigned URL expiry in seconds")
    S3_VIDEO_FOLDER: str = Field(default="uploads/videos", description="S3 video folder")
    S3_ATTACHMENT_FOLDER: str = Field(default="uploads/attachments", description="S3 attachment folder")

    # ==================== HELPER PROPERTIES ====================
    @property
    def database_url(self) -> str:
        return (
            f"postgresql://{self.POSTGRES_DB_USER}:{self.POSTGRES_DB_PASSWORD}"
            f"@{self.POSTGRES_DB_HOST}:{self.POSTGRES_DB_PORT}/{self.POSTGRES_DB_NAME}"
        )

    @property
    def is_production(self) -> bool:
        return self.ENVIRONMENT.lower() == "production"

    @property
    def is_development(self) -> bool:
        return self.ENVIRONMENT.lower() == "development"

    @property
    def google_api_keys(self) -> list[str]:
        """Collect all non-empty GOOGLE_API_KEY_N values."""
        keys = []
        for i in range(1, 11):
            key = getattr(self, f"GOOGLE_API_KEY_{i}", "")
            if key:
                keys.append(key)
        return keys

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )


settings = Settings()