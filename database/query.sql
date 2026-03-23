-- Active: 1770655912994@@72.60.220.164@6001@veo-video-gen
-- ==================== VEO VIDEO POC - DATABASE SCHEMA ====================
-- Run this SQL against your PostgreSQL database to create all required tables.
-- Database name: veo_video_poc


-- ==================== EXTENSIONS ====================

CREATE EXTENSION IF NOT EXISTS "uuid-ossp";


-- ==================== PROJECTS TABLE ====================

CREATE TABLE IF NOT EXISTS projects (
    project_id    UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    name          VARCHAR(255) NOT NULL,
    description   TEXT,
    status        VARCHAR(20) NOT NULL DEFAULT 'active',
    created_at    TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
    updated_at    TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW()
);

-- Index for listing active projects sorted by creation date
CREATE INDEX IF NOT EXISTS idx_projects_status_created
    ON projects (status, created_at DESC);


-- ==================== GENERATED VIDEOS TABLE ====================

CREATE TABLE IF NOT EXISTS generated_videos (
    video_id                UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    project_id              UUID NOT NULL REFERENCES projects(project_id) ON DELETE CASCADE,
    prompt                  TEXT NOT NULL,
    negative_prompt         TEXT,
    generation_type         VARCHAR(20) NOT NULL,       -- 'text_to_video', 'image_to_video', 'frames_to_video'
    model                   VARCHAR(100) NOT NULL,      -- e.g. 'veo-3.0-generate-preview'
    model_type              VARCHAR(20) NOT NULL,       -- 'fast' or 'quality'
    aspect_ratio            VARCHAR(10) NOT NULL,       -- '16:9' or '9:16'
    duration_seconds        INTEGER NOT NULL DEFAULT 8,
    video_url               TEXT,                       -- Full S3 URL of generated video
    s3_key                  TEXT,                       -- S3 object key for deletion
    first_frame_url         TEXT,                       -- S3 URL of first frame image
    last_frame_url          TEXT,                       -- S3 URL of last frame image
    status                  VARCHAR(20) NOT NULL DEFAULT 'pending',  -- pending, processing, completed, failed, deleted
    generation_time_seconds DOUBLE PRECISION,           -- Time taken by Veo API
    error_message           TEXT,                       -- Error details if failed
    created_at              TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
    updated_at              TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW()
);

-- Index for listing videos by project
CREATE INDEX IF NOT EXISTS idx_generated_videos_project_status
    ON generated_videos (project_id, status, created_at DESC);

-- Index for finding videos by status (useful for cleanup jobs)
CREATE INDEX IF NOT EXISTS idx_generated_videos_status
    ON generated_videos (status);


-- ==================== API KEYS TABLE ====================

CREATE TABLE IF NOT EXISTS api_keys (
    key_id        UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    key_name      VARCHAR(100) NOT NULL UNIQUE,       -- Label for the key (e.g. 'gemini-key-1')
    encrypted_key TEXT NOT NULL,                       -- Fernet-encrypted API key
    is_active     BOOLEAN NOT NULL DEFAULT true,       -- Whether key is used in rotation
    created_at    TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
    updated_at    TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW()
);

-- Index for loading active keys
CREATE INDEX IF NOT EXISTS idx_api_keys_active
    ON api_keys (is_active, created_at ASC);
