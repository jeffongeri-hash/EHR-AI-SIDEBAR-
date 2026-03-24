"""
EHR AI Sidebar – FastAPI Backend

Entry point for the application.
Run with:  uvicorn main:app --reload --port 8000
"""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.staticfiles import StaticFiles
from loguru import logger
import os

from app.api import chat, documents, fine_tuning
from app.config import settings


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info(f"Starting {settings.APP_NAME} v{settings.APP_VERSION}")
    logger.info(f"Upload directory: {settings.UPLOAD_DIR}")
    logger.info(f"Models directory: {settings.MODELS_DIR}")
    yield
    logger.info("Shutting down…")


app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description=(
        "AI-powered EHR sidebar with document OCR, layout extraction, "
        "multi-model chat, and LLM fine-tuning."
    ),
    docs_url="/api/docs",
    redoc_url="/api/redoc",
    lifespan=lifespan,
)

# ── Middleware ────────────────────────────────────────────────────────────────

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(GZipMiddleware, minimum_size=1000)

# ── API Routers ───────────────────────────────────────────────────────────────

app.include_router(chat.router, prefix="/api")
app.include_router(documents.router, prefix="/api")
app.include_router(fine_tuning.router, prefix="/api")


# ── Health & info ─────────────────────────────────────────────────────────────

@app.get("/api/health")
async def health():
    return {"status": "ok", "version": settings.APP_VERSION}


@app.get("/api/info")
async def info():
    return {
        "app": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "claude_model": settings.CLAUDE_MODEL,
        "ollama_url": settings.OLLAMA_BASE_URL,
        "upload_dir": settings.UPLOAD_DIR,
        "models_dir": settings.MODELS_DIR,
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=8000,
        reload=settings.DEBUG,
        log_level="info",
    )
