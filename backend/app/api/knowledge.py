from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database.meta_cache import get_metadata_cache
from app.database.models import KnowledgeChunk, KnowledgeDocument
from app.database.session import get_db
from app.inference_engine.prompt_cache import get_prompt_cache
from app.rag_engine.retriever import chunk_text
from app.tools.file_parser import parse_uploaded_file

router = APIRouter(prefix="/api/knowledge", tags=["knowledge"])


def _serialize_doc(doc: KnowledgeDocument) -> dict:
    return {
        "doc_uid": doc.doc_uid,
        "filename": doc.filename,
        "content_type": doc.content_type,
        "char_count": doc.char_count,
        "chunk_count": doc.chunk_count,
        "is_builtin_sample": doc.is_builtin_sample,
        "created_at": doc.created_at.isoformat() if doc.created_at else None,
    }


@router.get("")
def list_knowledge_docs(db: Session = Depends(get_db)) -> dict:
    docs = (
        db.query(KnowledgeDocument)
        .order_by(KnowledgeDocument.is_builtin_sample.desc(), KnowledgeDocument.created_at.desc())
        .all()
    )
    return {"documents": [_serialize_doc(d) for d in docs]}


@router.post("/upload")
async def upload_knowledge_doc(file: UploadFile = File(...), db: Session = Depends(get_db)) -> dict:
    settings = get_settings()
    raw_bytes = await file.read()
    if not raw_bytes:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")
    if len(raw_bytes) > settings.max_upload_bytes:
        raise HTTPException(
            status_code=400,
            detail=f"File exceeds maximum allowed size ({settings.max_upload_bytes // (1024 * 1024)} MB).",
        )

    try:
        parsed = parse_uploaded_file(
            file.filename or "document.txt",
            file.content_type or "application/octet-stream",
            raw_bytes,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    if parsed.modality != "document" or not parsed.extracted_text.strip():
        raise HTTPException(
            status_code=400,
            detail="Only PDF, Markdown, CSV, JSON, code, or plain text documents with readable text can be indexed in the Knowledge Base.",
        )

    chunks = chunk_text(parsed.extracted_text)
    doc = KnowledgeDocument(
        doc_uid=uuid.uuid4().hex[:12],
        filename=parsed.filename,
        content_type=parsed.content_type,
        char_count=len(parsed.extracted_text),
        chunk_count=len(chunks),
        is_builtin_sample=False,
    )
    db.add(doc)
    db.flush()

    for idx, content in enumerate(chunks):
        db.add(KnowledgeChunk(document_id=doc.id, chunk_index=idx, text_content=content))

    get_prompt_cache().invalidate_rag(db)
    db.commit()
    get_metadata_cache().invalidate(db)
    from app.rag_engine.retriever import invalidate_kb_cache

    invalidate_kb_cache(db)
    db.refresh(doc)
    return {"document": _serialize_doc(doc)}


@router.delete("/{doc_uid}")
def delete_knowledge_doc(doc_uid: str, db: Session = Depends(get_db)) -> dict:
    doc = db.query(KnowledgeDocument).filter(KnowledgeDocument.doc_uid == doc_uid).first()
    if doc is None:
        raise HTTPException(status_code=404, detail="Knowledge document not found.")
    db.delete(doc)
    get_prompt_cache().invalidate_rag(db)
    db.commit()
    get_metadata_cache().invalidate(db)
    from app.rag_engine.retriever import invalidate_kb_cache

    invalidate_kb_cache(db)
    return {"deleted": True, "doc_uid": doc_uid}
