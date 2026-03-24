"""Document upload and processing API endpoints."""

from __future__ import annotations

import uuid
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import JSONResponse
from loguru import logger

from app.config import settings
from app.models.schemas import (
    DocumentStatus,
    DocumentUploadResponse,
    OCREngine,
    OCRRequest,
    ProcessedDocument,
)
from app.services.document_processor import DocumentProcessor

router = APIRouter(prefix="/documents", tags=["Documents"])

# In-memory document store (replace with DB in production)
_documents: dict[str, ProcessedDocument] = {}
_processor = DocumentProcessor()


# ── Upload & process ──────────────────────────────────────────────────────────

@router.post("/upload", response_model=DocumentUploadResponse)
async def upload_document(
    file: UploadFile = File(...),
    ocr_engine: OCREngine = Form(default=OCREngine.AUTO),
    enhance_images: bool = Form(default=True),
    languages: str = Form(default="en"),
    extract_tables: bool = Form(default=True),
):
    """
    Upload a document (PDF or image) and process it immediately.

    - **file**: PDF, PNG, JPEG, TIFF, BMP, WEBP
    - **ocr_engine**: `auto` (default), `easyocr`, `tesseract`
    - **enhance_images**: run image pre-processing for low-quality scans
    - **languages**: comma-separated ISO language codes (e.g. `en,de`)
    - **extract_tables**: detect and extract table structures
    """
    suffix = Path(file.filename).suffix.lower()
    if suffix not in settings.SUPPORTED_FORMATS:
        raise HTTPException(
            status_code=415,
            detail=f"Unsupported file type '{suffix}'. Supported: {settings.SUPPORTED_FORMATS}",
        )

    # Check size
    content = await file.read()
    size_mb = len(content) / (1024 * 1024)
    if size_mb > settings.MAX_UPLOAD_SIZE_MB:
        raise HTTPException(
            status_code=413,
            detail=f"File too large ({size_mb:.1f} MB). Max: {settings.MAX_UPLOAD_SIZE_MB} MB",
        )

    # Save to disk
    doc_id = str(uuid.uuid4())
    upload_path = Path(settings.UPLOAD_DIR) / f"{doc_id}{suffix}"
    upload_path.write_bytes(content)

    lang_list = [lang.strip() for lang in languages.split(",") if lang.strip()]

    # Process synchronously (move to background task for large files in production)
    logger.info(f"Processing document {doc_id} ({file.filename})")
    doc = _processor.process(
        file_path=upload_path,
        document_id=doc_id,
        ocr_engine=ocr_engine,
        enhance_images=enhance_images,
        languages=lang_list,
        extract_tables=extract_tables,
    )
    _documents[doc_id] = doc

    return DocumentUploadResponse(
        document_id=doc_id,
        filename=file.filename,
        status=doc.status,
        message=(
            f"Processed {doc.metadata.page_count} page(s) in "
            f"{doc.metadata.processing_time_ms}ms"
            if doc.status == DocumentStatus.COMPLETED
            else f"Processing failed: {doc.error}"
        ),
    )


# ── Retrieve ──────────────────────────────────────────────────────────────────

@router.get("/{document_id}", response_model=ProcessedDocument)
async def get_document(document_id: str):
    """Return the full processed document including extracted text and layout."""
    doc = _documents.get(document_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    return doc


@router.get("/{document_id}/text")
async def get_document_text(document_id: str, page: Optional[int] = None):
    """Return extracted plain text, optionally filtered to a single page."""
    doc = _documents.get(document_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")

    if page is not None:
        pages = [p for p in doc.pages if p.page_number == page]
        if not pages:
            raise HTTPException(status_code=404, detail=f"Page {page} not found")
        text = pages[0].raw_text
    else:
        text = doc.full_text

    return {"document_id": document_id, "page": page, "text": text}


@router.get("/{document_id}/tables")
async def get_document_tables(document_id: str):
    """Return all tables extracted from the document."""
    doc = _documents.get(document_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")

    tables = []
    for page in doc.pages:
        for tbl in page.tables:
            tables.append({
                "page": page.page_number,
                "rows": tbl.rows,
                "cols": tbl.cols,
                "cells": [c.dict() for c in tbl.cells],
            })
    return {"document_id": document_id, "tables": tables}


@router.get("/")
async def list_documents():
    """List all uploaded documents."""
    return [
        {
            "document_id": d.document_id,
            "filename": d.metadata.filename,
            "page_count": d.metadata.page_count,
            "status": d.status.value,
            "created_at": d.metadata.created_at.isoformat(),
        }
        for d in _documents.values()
    ]


@router.delete("/{document_id}")
async def delete_document(document_id: str):
    """Delete a document and its uploaded file."""
    doc = _documents.get(document_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")

    # Remove file
    suffix = doc.metadata.file_type
    upload_path = Path(settings.UPLOAD_DIR) / f"{document_id}{suffix}"
    if upload_path.exists():
        upload_path.unlink()

    del _documents[document_id]
    return {"message": f"Document {document_id} deleted"}


# ── Re-process ────────────────────────────────────────────────────────────────

@router.post("/{document_id}/reprocess", response_model=DocumentUploadResponse)
async def reprocess_document(document_id: str, request: OCRRequest):
    """Re-run OCR/layout extraction with different settings."""
    doc = _documents.get(document_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")

    suffix = doc.metadata.file_type
    upload_path = Path(settings.UPLOAD_DIR) / f"{document_id}{suffix}"
    if not upload_path.exists():
        raise HTTPException(status_code=404, detail="Original file not found on disk")

    new_doc = _processor.process(
        file_path=upload_path,
        document_id=document_id,
        ocr_engine=request.engine,
        enhance_images=request.enhance_image,
        languages=request.languages,
        extract_tables=request.extract_tables,
    )
    _documents[document_id] = new_doc

    return DocumentUploadResponse(
        document_id=document_id,
        filename=doc.metadata.filename,
        status=new_doc.status,
        message=(
            f"Re-processed {new_doc.metadata.page_count} page(s)"
            if new_doc.status == DocumentStatus.COMPLETED
            else f"Failed: {new_doc.error}"
        ),
    )


# ── Public helper used by chat API ────────────────────────────────────────────

def get_document_context(document_ids: list[str], max_chars: int = 12000) -> str:
    """Build a context string from multiple documents for LLM prompts."""
    parts = []
    remaining = max_chars
    for did in document_ids:
        doc = _documents.get(did)
        if not doc or doc.status != DocumentStatus.COMPLETED:
            continue
        header = f"--- Document: {doc.metadata.filename} ---\n"
        body = doc.full_text[:remaining]
        parts.append(header + body)
        remaining -= len(body)
        if remaining <= 0:
            break
    return "\n\n".join(parts)
