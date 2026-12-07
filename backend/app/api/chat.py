from __future__ import annotations

import asyncio
from collections import OrderedDict, defaultdict
import json
import re
import threading
import uuid
from datetime import datetime, timezone
from typing import Dict, List, Optional, Tuple

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import JSONResponse, Response, StreamingResponse
from sqlalchemy import func
from sqlalchemy.orm import Session, selectinload

from app.config import get_settings
from app.database.models import ChatAttachment, ChatMessage, ChatSession
from app.database.session import SessionLocal, get_db
from app.inference_engine.pipeline import AdaptiveInferencePipeline, PipelineOutput
from app.inference_engine.plus_pipeline import NeuroRoutePlusPipeline
from app.inference_engine.prompt_cache import get_prompt_cache
from app.inference_engine.schemas import ApprovalRequiredError
from app.inference_engine.title_generator import generate_conversation_title
from app.providers.base import ProviderConfigError, ProviderExecutionError
from app.tools.file_parser import ParsedAttachment, parse_uploaded_file

router = APIRouter(prefix="/api/chat", tags=["chat"])

_sessions_cache_lock = threading.Lock()
_sessions_cache: Dict[int, List[dict]] = {}
_session_detail_cache: Dict[int, OrderedDict[str, dict]] = {}
_MAX_SESSION_DETAIL_CACHE = 64


def _invalidate_sessions_cache(db: Session, session_uid: Optional[str] = None) -> None:
    from app.api.impact import invalidate_impact_cache

    bkey = id(db.get_bind())
    with _sessions_cache_lock:
        _sessions_cache.pop(bkey, None)
        if session_uid is None:
            _session_detail_cache.pop(bkey, None)
        else:
            detail_map = _session_detail_cache.get(bkey)
            if detail_map is not None:
                detail_map.pop(session_uid, None)
    invalidate_impact_cache(db)


def _fetch_session_summaries(db: Session) -> List[dict]:
    """Fetch sidebar session list in 2 lightweight queries (never loads route_trace JSON blobs)."""
    sessions = (
        db.query(ChatSession)
        .order_by(ChatSession.updated_at.desc(), ChatSession.id.desc())
        .all()
    )
    if not sessions:
        return []

    msg_rows = (
        db.query(
            ChatMessage.session_id,
            ChatMessage.role,
            ChatMessage.model_used,
            func.substr(ChatMessage.content, 1, 95).label("snippet"),
        )
        .order_by(ChatMessage.created_at.asc(), ChatMessage.id.asc())
        .all()
    )
    stats: Dict[int, dict] = defaultdict(
        lambda: {"count": 0, "last_model": None, "last_snippet": ""}
    )
    for row in msg_rows:
        st = stats[row.session_id]
        st["count"] += 1
        if row.role == "assistant" and row.model_used:
            st["last_model"] = row.model_used
        if row.snippet:
            st["last_snippet"] = row.snippet

    summaries: List[dict] = []
    for sess in sessions:
        st = stats.get(sess.id) or {"count": 0, "last_model": None, "last_snippet": ""}
        snippet = st["last_snippet"] or ""
        preview = (snippet[:90] + "...") if len(snippet) > 90 else snippet
        summaries.append(
            {
                "session_uid": sess.session_uid,
                "title": sess.title,
                "message_count": st["count"],
                "last_model_used": st["last_model"],
                "preview": preview,
                "created_at": sess.created_at.isoformat() if sess.created_at else None,
                "updated_at": sess.updated_at.isoformat() if sess.updated_at else None,
            }
        )
    return summaries


def _serialize_message(msg: ChatMessage) -> dict:
    return {
        "id": msg.id,
        "role": msg.role,
        "content": msg.content,
        "attachments": msg.attachments or [],
        "model_used": msg.model_used,
        "provider_used": msg.provider_used,
        "tier_used": msg.tier_used,
        "escalated": msg.escalated,
        "escalated_from_model": msg.escalated_from_model,
        "early_stopped": msg.early_stopped,
        "complexity_score": msg.complexity_score,
        "confidence_score": msg.confidence_score,
        "latency_ms": msg.latency_ms,
        "input_tokens": msg.input_tokens,
        "output_tokens": msg.output_tokens,
        "cost_usd": msg.cost_usd,
        "route_trace": msg.route_trace,
        "user_feedback": msg.user_feedback,
        "created_at": msg.created_at.isoformat() if msg.created_at else None,
    }


def _serialize_session(sess: ChatSession, include_messages: bool = False) -> dict:
    last_msg = sess.messages[-1] if sess.messages else None
    payload = {
        "session_uid": sess.session_uid,
        "title": sess.title,
        "message_count": len(sess.messages),
        "last_model_used": next(
            (m.model_used for m in reversed(sess.messages) if m.role == "assistant" and m.model_used),
            None,
        ),
        "preview": (last_msg.content[:90] + "...") if (last_msg and len(last_msg.content) > 90) else (last_msg.content if last_msg else ""),
        "created_at": sess.created_at.isoformat() if sess.created_at else None,
        "updated_at": sess.updated_at.isoformat() if sess.updated_at else None,
    }
    if include_messages:
        payload["messages"] = [_serialize_message(m) for m in sess.messages]
    return payload


@router.get("/sessions")
def list_sessions(db: Session = Depends(get_db)) -> dict:
    bkey = id(db.get_bind())
    with _sessions_cache_lock:
        cached = _sessions_cache.get(bkey)
    if cached is not None:
        return {"sessions": cached}
    summaries = _fetch_session_summaries(db)
    with _sessions_cache_lock:
        _sessions_cache[bkey] = summaries
    return {"sessions": summaries}


@router.post("/sessions")
def create_session(db: Session = Depends(get_db)) -> dict:
    sess = ChatSession(session_uid=uuid.uuid4().hex[:12], title="New Chat")
    db.add(sess)
    db.commit()
    _invalidate_sessions_cache(db, session_uid=sess.session_uid)
    db.refresh(sess)
    return {"session": _serialize_session(sess, include_messages=True)}


@router.get("/sessions/{session_uid}")
def get_session(session_uid: str, db: Session = Depends(get_db)) -> dict:
    bkey = id(db.get_bind())
    with _sessions_cache_lock:
        detail_map = _session_detail_cache.get(bkey)
        if detail_map is not None and session_uid in detail_map:
            detail_map.move_to_end(session_uid)
            return detail_map[session_uid]

    sess = (
        db.query(ChatSession)
        .options(selectinload(ChatSession.messages))
        .filter(ChatSession.session_uid == session_uid)
        .first()
    )
    if sess is None:
        raise HTTPException(status_code=404, detail="Chat session not found.")

    payload = {"session": _serialize_session(sess, include_messages=True)}
    with _sessions_cache_lock:
        detail_map = _session_detail_cache.setdefault(bkey, OrderedDict())
        detail_map[session_uid] = payload
        detail_map.move_to_end(session_uid)
        while len(detail_map) > _MAX_SESSION_DETAIL_CACHE:
            detail_map.popitem(last=False)
    return payload


@router.delete("/sessions/{session_uid}")
def delete_session(session_uid: str, db: Session = Depends(get_db)) -> dict:
    sess = db.query(ChatSession).filter(ChatSession.session_uid == session_uid).first()
    if sess is None:
        raise HTTPException(status_code=404, detail="Chat session not found.")
    db.delete(sess)
    db.commit()
    _invalidate_sessions_cache(db, session_uid=session_uid)
    return {"deleted": True, "session_uid": session_uid}


def _safe_inline_media_type(content_type: str) -> str:
    cleaned = (content_type or "application/octet-stream").split(";")[0].strip().lower()
    if cleaned in {"text/html", "text/xml", "application/xml", "image/svg+xml"}:
        return "text/plain; charset=utf-8"
    if cleaned.startswith("text/"):
        return f"{cleaned}; charset=utf-8"
    if cleaned == "application/javascript":
        return "text/plain; charset=utf-8"
    return cleaned


def _safe_header_filename(filename: str) -> str:
    sanitized = re.sub(r'["\\\r\n;]+', "_", (filename or "attachment")).strip()
    return sanitized or "attachment"


@router.get("/attachments/{attachment_uid}")
def get_attachment(attachment_uid: str, db: Session = Depends(get_db)) -> Response:
    att = (
        db.query(ChatAttachment)
        .filter(ChatAttachment.attachment_uid == attachment_uid)
        .first()
    )
    if att is None:
        raise HTTPException(status_code=404, detail="Attachment not found.")

    media_type = _safe_inline_media_type(att.content_type)
    safe_name = _safe_header_filename(att.filename)
    return Response(
        content=att.raw_bytes,
        media_type=media_type,
        headers={
            "Content-Disposition": f'inline; filename="{safe_name}"',
            "Cache-Control": "private, max-age=86400",
            "X-Content-Type-Options": "nosniff",
        },
    )


async def _prepare_chat_turn(
    *,
    query: str,
    session_uid: Optional[str],
    files: List[UploadFile],
    db: Session,
) -> Tuple[str, bool, str, List[ParsedAttachment], List[dict], List[dict]]:
    """Validate prompt/uploads, resolve session context, and check whether this is the first turn."""
    settings = get_settings()
    cleaned_query = (query or "").strip()

    if len(cleaned_query) > settings.max_query_chars:
        raise HTTPException(
            status_code=400,
            detail=f"Query exceeds maximum length of {settings.max_query_chars} characters.",
        )

    parsed_attachments: List[ParsedAttachment] = []
    attachment_meta: List[dict] = []

    for upload in files or []:
        raw_bytes = await upload.read()
        if not raw_bytes:
            continue
        if len(raw_bytes) > settings.max_upload_bytes:
            raise HTTPException(
                status_code=400,
                detail=f"Uploaded file '{upload.filename}' exceeds {settings.max_upload_bytes // (1024 * 1024)} MB limit.",
            )
        try:
            parsed = parse_uploaded_file(
                upload.filename or "attachment",
                upload.content_type or "application/octet-stream",
                raw_bytes,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        parsed_attachments.append(parsed)
        attachment_uid = uuid.uuid4().hex[:16]
        attachment_meta.append(
            {
                "attachment_uid": attachment_uid,
                "filename": parsed.filename,
                "content_type": parsed.content_type,
                "modality": parsed.modality,
                "char_count": parsed.char_count,
                "page_count": parsed.page_count,
                "size_bytes": len(parsed.raw_bytes),
                "url": f"/api/chat/attachments/{attachment_uid}",
            }
        )

    if not cleaned_query and not parsed_attachments:
        raise HTTPException(status_code=400, detail="Enter a prompt or attach a file before sending.")

    if not cleaned_query and parsed_attachments:
        cleaned_query = f"Analyze and summarize the attached {parsed_attachments[0].modality}: {parsed_attachments[0].filename}."

    if session_uid:
        sess = (
            db.query(ChatSession)
            .options(selectinload(ChatSession.messages))
            .filter(ChatSession.session_uid == session_uid)
            .first()
        )
    else:
        sess = None

    resolved_uid = sess.session_uid if sess is not None else (session_uid or uuid.uuid4().hex[:12])
    history = [{"role": m.role, "content": m.content} for m in sess.messages[-8:]] if sess is not None else []
    needs_title = sess is None or (sess.title == "New Chat" and len(sess.messages) == 0)
    return resolved_uid, needs_title, cleaned_query, parsed_attachments, attachment_meta, history


def _persist_turn_messages(
    db: Session,
    *,
    session_uid: str,
    derived_title: str,
    cleaned_query: str,
    attachment_meta: List[dict],
    parsed_attachments: Optional[List[ParsedAttachment]] = None,
    output: PipelineOutput,
    is_new_session: bool = False,
) -> Tuple[ChatSession, ChatMessage, ChatMessage]:
    now_utc = datetime.now(timezone.utc)
    sess = None if is_new_session else db.query(ChatSession).filter(ChatSession.session_uid == session_uid).first()
    if sess is None:
        sess = ChatSession(
            session_uid=session_uid,
            title=derived_title,
            created_at=now_utc,
            updated_at=now_utc,
        )
        db.add(sess)
    elif sess.title == "New Chat" and len(sess.messages) == 0:
        sess.title = derived_title

    user_msg = ChatMessage(
        session=sess,
        role="user",
        content=cleaned_query,
        attachments=attachment_meta,
        created_at=now_utc,
    )
    db.add(user_msg)
    if attachment_meta:
        db.flush()

    for meta, parsed in zip(attachment_meta, parsed_attachments or []):
        att_uid = meta.get("attachment_uid")
        if not att_uid:
            continue
        db.add(
            ChatAttachment(
                attachment_uid=att_uid,
                session_id=sess.id,
                message_id=user_msg.id,
                filename=parsed.filename,
                content_type=parsed.content_type,
                modality=parsed.modality,
                size_bytes=len(parsed.raw_bytes),
                raw_bytes=parsed.raw_bytes,
            )
        )

    trace = output.trace
    assistant_msg = ChatMessage(
        session=sess,
        role="assistant",
        content=output.answer_text,
        attachments=[],
        model_used=trace.final_model_name,
        provider_used=trace.final_provider,
        tier_used=trace.final_tier,
        escalated=trace.escalated,
        escalated_from_model=trace.escalated_from_model,
        early_stopped=trace.early_stopped,
        complexity_score=trace.complexity.score,
        confidence_score=trace.final_confidence.score,
        latency_ms=trace.total_latency_ms,
        input_tokens=trace.total_input_tokens,
        output_tokens=trace.total_output_tokens,
        cost_usd=trace.total_cost_usd,
        route_trace=trace.model_dump(),
        created_at=now_utc,
    )
    db.add(assistant_msg)
    sess.updated_at = now_utc
    db.commit()
    _invalidate_sessions_cache(db, session_uid=sess.session_uid)
    return sess, user_msg, assistant_msg


@router.post("/send")
async def send_message(
    query: str = Form(default=""),
    session_uid: Optional[str] = Form(default=None),
    priority: Optional[str] = Form(default=None),
    model_id: Optional[str] = Form(default=None),
    mode: str = Form(default="standard"),
    budget_usd: Optional[float] = Form(default=None),
    approved: bool = Form(default=False),
    downgrade_cheap: bool = Form(default=False),
    files: List[UploadFile] = File(default=[]),
    db: Session = Depends(get_db),
):
    settings = get_settings()
    resolved_uid, needs_title, cleaned_query, parsed_attachments, attachment_meta, history = await _prepare_chat_turn(
        query=query, session_uid=session_uid, files=files, db=db
    )

    is_plus = (mode or "").strip().lower() == "plus"
    pipeline = NeuroRoutePlusPipeline(settings=settings) if is_plus else AdaptiveInferencePipeline(settings=settings)
    try:
        output = await pipeline.run(
            db=db,
            query=cleaned_query,
            attachments=parsed_attachments,
            history=history,
            priority_override=priority,
            model_override=(model_id or "").strip() or None,
            budget_override_usd=budget_usd,
            approved=approved,
            downgrade_cheap=downgrade_cheap,
        )
    except ApprovalRequiredError as exc:
        db.rollback()
        return JSONResponse(
            status_code=200,
            content={"status": "approval_required", "approval": exc.details},
        )
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except ProviderConfigError as exc:
        db.rollback()
        return JSONResponse(
            status_code=400,
            content={"error_code": "provider_not_configured", "detail": str(exc)},
        )
    except ProviderExecutionError as exc:
        db.rollback()
        return JSONResponse(
            status_code=502,
            content={"error_code": "provider_error", "detail": str(exc)},
        )

    derived_title = (
        await generate_conversation_title(
            db=db,
            query=cleaned_query,
            answer_text=output.answer_text,
            attachments=parsed_attachments,
            settings=settings,
            allow_llm=not downgrade_cheap,
        )
        if needs_title
        else "New Chat"
    )

    sess, user_msg, assistant_msg = _persist_turn_messages(
        db,
        session_uid=resolved_uid,
        derived_title=derived_title,
        cleaned_query=cleaned_query,
        attachment_meta=attachment_meta,
        parsed_attachments=parsed_attachments,
        output=output,
        is_new_session=not bool(session_uid),
    )

    return {
        "session": _serialize_session(sess, include_messages=False),
        "user_message": _serialize_message(user_msg),
        "assistant_message": _serialize_message(assistant_msg),
    }


@router.post("/stream")
async def stream_message(
    query: str = Form(default=""),
    session_uid: Optional[str] = Form(default=None),
    priority: Optional[str] = Form(default=None),
    model_id: Optional[str] = Form(default=None),
    mode: str = Form(default="standard"),
    budget_usd: Optional[float] = Form(default=None),
    approved: bool = Form(default=False),
    downgrade_cheap: bool = Form(default=False),
    files: List[UploadFile] = File(default=[]),
    db: Session = Depends(get_db),
):
    """Stream real-time pipeline stages and generated tokens via Server-Sent Events (SSE)."""
    settings = get_settings()
    resolved_uid, needs_title, cleaned_query, parsed_attachments, attachment_meta, history = await _prepare_chat_turn(
        query=query, session_uid=session_uid, files=files, db=db
    )
    is_plus = (mode or "").strip().lower() == "plus"

    async def event_generator():
        queue: asyncio.Queue[Optional[dict]] = asyncio.Queue()

        async def on_event(evt: dict) -> None:
            await queue.put(evt)

        async def run_pipeline_task() -> None:
            stream_db = SessionLocal()
            try:
                pipeline = (
                    NeuroRoutePlusPipeline(settings=settings)
                    if is_plus
                    else AdaptiveInferencePipeline(settings=settings)
                )
                output = await pipeline.run(
                    db=stream_db,
                    query=cleaned_query,
                    attachments=parsed_attachments,
                    history=history,
                    priority_override=priority,
                    model_override=(model_id or "").strip() or None,
                    budget_override_usd=budget_usd,
                    approved=approved,
                    downgrade_cheap=downgrade_cheap,
                    on_event=on_event,
                )
                derived_title = (
                    await generate_conversation_title(
                        db=stream_db,
                        query=cleaned_query,
                        answer_text=output.answer_text,
                        attachments=parsed_attachments,
                        settings=settings,
                        allow_llm=not downgrade_cheap,
                    )
                    if needs_title
                    else "New Chat"
                )
                active_sess, user_msg_row, assistant_msg = _persist_turn_messages(
                    stream_db,
                    session_uid=resolved_uid,
                    derived_title=derived_title,
                    cleaned_query=cleaned_query,
                    attachment_meta=attachment_meta,
                    parsed_attachments=parsed_attachments,
                    output=output,
                    is_new_session=not bool(session_uid),
                )
                await queue.put({
                    "type": "complete",
                    "session": _serialize_session(active_sess, include_messages=False),
                    "user_message": _serialize_message(user_msg_row),
                    "assistant_message": _serialize_message(assistant_msg),
                })
            except ApprovalRequiredError as exc:
                stream_db.rollback()
                await queue.put({"type": "approval_required", "approval": exc.details})
            except ProviderConfigError as exc:
                stream_db.rollback()
                await queue.put({"type": "error", "error_code": "provider_not_configured", "detail": str(exc)})
            except ProviderExecutionError as exc:
                stream_db.rollback()
                await queue.put({"type": "error", "error_code": "provider_error", "detail": str(exc)})
            except Exception as exc:
                stream_db.rollback()
                await queue.put({"type": "error", "error_code": "pipeline_error", "detail": str(exc)})
            finally:
                stream_db.close()
                await queue.put(None)

        task = asyncio.create_task(run_pipeline_task())
        try:
            while True:
                item = await queue.get()
                if item is None:
                    break
                yield f"data: {json.dumps(item)}\n\n"
        finally:
            if not task.done():
                task.cancel()

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
