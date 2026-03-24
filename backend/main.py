"""
EHR AI Sidebar – FastAPI Backend

Entry point for the application.
Run with:  uvicorn main:app --reload --port 8000
"""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from loguru import logger

from app.api import chat, documents, fine_tuning
from app.api.audit_log import router as audit_router
from app.config import settings
from app.middleware.security_headers import SecurityHeadersMiddleware


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info(f"Starting {settings.APP_NAME} v{settings.APP_VERSION}")
    logger.info(f"Upload directory: {settings.UPLOAD_DIR}")
    logger.info(f"Models directory: {settings.MODELS_DIR}")

    # Log HIPAA security posture at startup
    enc_on = getattr(settings, "ENCRYPT_UPLOADS", False)
    api_key_set = bool(getattr(settings, "EHR_API_KEY", None))
    audit_path = getattr(settings, "AUDIT_LOG_PATH", "./audit.jsonl")

    logger.info(f"Encryption at rest:  {'ENABLED' if enc_on else 'DISABLED (set ENCRYPT_UPLOADS=true)'}")
    logger.info(f"API key auth:        {'ENABLED' if api_key_set else 'DISABLED (set EHR_API_KEY for production)'}")
    logger.info(f"HIPAA audit log:     {audit_path}")

    yield
    logger.info("Shutting down…")


app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description=(
        "AI-powered EHR sidebar with document OCR, layout extraction, "
        "multi-model chat, and LLM fine-tuning. "
        "HIPAA-aligned: AES-256-GCM encryption at rest, audit logging, API key auth."
    ),
    docs_url="/api/docs",
    redoc_url="/api/redoc",
    lifespan=lifespan,
)

# ── Middleware (order matters: outermost runs last on response) ───────────────

app.add_middleware(SecurityHeadersMiddleware)        # HIPAA security headers
app.add_middleware(GZipMiddleware, minimum_size=1000)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*", "X-API-Key"],
)

# ── API Routers ───────────────────────────────────────────────────────────────

app.include_router(chat.router, prefix="/api")
app.include_router(documents.router, prefix="/api")
app.include_router(fine_tuning.router, prefix="/api")
app.include_router(audit_router, prefix="/api")


# ── Health & info ─────────────────────────────────────────────────────────────

@app.get("/api/health")
async def health():
    return {"status": "ok", "version": settings.APP_VERSION}


@app.get("/api/info")
async def info():
    enc_on = getattr(settings, "ENCRYPT_UPLOADS", False)
    api_key_set = bool(getattr(settings, "EHR_API_KEY", None))
    return {
        "app": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "claude_model": settings.CLAUDE_MODEL,
        "ollama_url": settings.OLLAMA_BASE_URL,
        "security": {
            "encryption_at_rest": enc_on,
            "api_key_auth": api_key_set,
            "audit_log": getattr(settings, "AUDIT_LOG_PATH", "./audit.jsonl"),
            "tls_headers": True,
        },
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
