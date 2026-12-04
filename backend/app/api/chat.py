from __future__ import annotations

import asyncio
import json
import uuid
from datetime import datetime, timezone
from typing import List, Optional, Tuple

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database.meta_cache import get_metadata_cache
from app.database.models import ChatMessage, ChatSession, ModelSpec
from app.database.session import SessionLocal, get_db
from app.inference_engine.pipeline import AdaptiveInferencePipeline, PipelineOutput
from app.inference_engine.plus_pipeline import NeuroRoutePlusPipeline
from app.inference_engine.prompt_cache import get_prompt_cache
from app.providers.base import ProviderConfigError, ProviderExecutionError
from app.tools.file_parser import ParsedAttachment, parse_uploaded_file

router = APIRouter(prefix="/api/chat", tags=["chat"])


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
    sessions = db.query(ChatSession).order_by(ChatSession.updated_at.desc(), ChatSession.id.desc()).all()
    return {"sessions": [_serialize_session(s, include_messages=False) for s in sessions]}


@router.post("/sessions")
def create_session(db: Session = Depends(get_db)) -> dict:
    sess = ChatSession(session_uid=uuid.uuid4().hex[:12], title="New Chat")
    db.add(sess)
    db.commit()
    db.refresh(sess)
    return {"session": _serialize_session(sess, include_messages=True)}


@router.get("/sessions/{session_uid}")
def get_session(session_uid: str, db: Session = Depends(get_db)) -> dict:
    sess = db.query(ChatSession).filter(ChatSession.session_uid == session_uid).first()
    if sess is None:
        raise HTTPException(status_code=404, detail="Chat session not found.")
    return {"session": _serialize_session(sess, include_messages=True)}


@router.delete("/sessions/{session_uid}")
def delete_session(session_uid: str, db: Session = Depends(get_db)) -> dict:
    sess = db.query(ChatSession).filter(ChatSession.session_uid == session_uid).first()
    if sess is None:
        raise HTTPException(status_code=404, detail="Chat session not found.")
    db.delete(sess)
    db.commit()
    return {"deleted": True, "session_uid": session_uid}


def _derive_title(query: str, attachments: List[ParsedAttachment]) -> str:
    cleaned = " ".join((query or "").strip().split())
    if cleaned:
        return (cleaned[:52] + "...") if len(cleaned) > 52 else cleaned
    if attachments:
        return f"Analysis: {attachments[0].filename}"[:55]
    return "New Chat"


async def _prepare_chat_turn(
    *,
    query: str,
    session_uid: Optional[str],
    files: List[UploadFile],
    db: Session,
) -> Tuple[ChatSession, ChatMessage, str, List[ParsedAttachment], List[dict]]:
    """Validate prompt/uploads, resolve or create session, and insert the user turn."""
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
        attachment_meta.append(
            {
                "filename": parsed.filename,
                "content_type": parsed.content_type,
                "modality": parsed.modality,
                "char_count": parsed.char_count,
                "page_count": parsed.page_count,
            }
        )

    if not cleaned_query and not parsed_attachments:
        raise HTTPException(status_code=400, detail="Enter a prompt or attach a file before sending.")

    if not cleaned_query and parsed_attachments:
        cleaned_query = f"Analyze and summarize the attached {parsed_attachments[0].modality}: {parsed_attachments[0].filename}."

    if session_uid:
        sess = db.query(ChatSession).filter(ChatSession.session_uid == session_uid).first()
        if sess is None:
            sess = ChatSession(session_uid=session_uid, title=_derive_title(cleaned_query, parsed_attachments))
            db.add(sess)
            db.flush()
    else:
        sess = ChatSession(session_uid=uuid.uuid4().hex[:12], title=_derive_title(cleaned_query, parsed_attachments))
        db.add(sess)
        db.flush()

    if sess.title == "New Chat" and len(sess.messages) == 0:
        sess.title = _derive_title(cleaned_query, parsed_attachments)

    history = [{"role": m.role, "content": m.content} for m in sess.messages[-8:]]
    user_msg = ChatMessage(
        session_id=sess.id,
        role="user",
        content=cleaned_query,
        attachments=attachment_meta,
    )
    db.add(user_msg)
    db.flush()
    return sess, user_msg, cleaned_query, parsed_attachments, history


def _persist_assistant_message(db: Session, sess: ChatSession, output: PipelineOutput) -> ChatMessage:
    trace = output.trace
    assistant_msg = ChatMessage(
        session_id=sess.id,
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
    )
    db.add(assistant_msg)
    sess.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(sess)
    db.refresh(assistant_msg)
    return assistant_msg


@router.post("/send")
async def send_message(
    query: str = Form(default=""),
    session_uid: Optional[str] = Form(default=None),
    priority: Optional[str] = Form(default=None),
    model_id: Optional[str] = Form(default=None),
    mode: str = Form(default="standard"),
    files: List[UploadFile] = File(default=[]),
    db: Session = Depends(get_db),
):
    settings = get_settings()
    sess, user_msg, cleaned_query, parsed_attachments, history = await _prepare_chat_turn(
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

    assistant_msg = _persist_assistant_message(db, sess, output)
    db.refresh(user_msg)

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
    files: List[UploadFile] = File(default=[]),
    db: Session = Depends(get_db),
):
    """Stream real-time pipeline stages and generated tokens via Server-Sent Events (SSE)."""
    settings = get_settings()
    sess, user_msg, cleaned_query, parsed_attachments, history = await _prepare_chat_turn(
        query=query, session_uid=session_uid, files=files, db=db
    )
    sess_uid_val = sess.session_uid
    user_msg_payload = _serialize_message(user_msg)
    is_plus = (mode or "").strip().lower() == "plus"
    db.commit()

    async def event_generator():
        queue: asyncio.Queue[Optional[dict]] = asyncio.Queue()

        async def on_event(evt: dict) -> None:
            await queue.put(evt)

        async def run_pipeline_task() -> None:
            stream_db = SessionLocal()
            try:
                active_sess = stream_db.query(ChatSession).filter(ChatSession.session_uid == sess_uid_val).first()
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
                    on_event=on_event,
                )
                assistant_msg = _persist_assistant_message(stream_db, active_sess, output)
                await queue.put({
                    "type": "complete",
                    "session": _serialize_session(active_sess, include_messages=False),
                    "user_message": user_msg_payload,
                    "assistant_message": _serialize_message(assistant_msg),
                })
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


class FeedbackRequest(BaseModel):
    rating: int  # 1 (helpful) | -1 (unhelpful)


@router.post("/messages/{message_id}/feedback")
def submit_message_feedback(message_id: int, body: FeedbackRequest, db: Session = Depends(get_db)) -> dict:
    """Record thumbs-up/down user rating and update the routed model's self-optimizing offset."""
    if body.rating not in (1, -1):
        raise HTTPException(status_code=400, detail="Rating must be 1 or -1.")

    msg = db.query(ChatMessage).filter(ChatMessage.id == message_id).first()
    if msg is None or msg.role != "assistant":
        raise HTTPException(status_code=404, detail="Assistant message not found.")

    previous = msg.user_feedback
    if previous == body.rating:
        return {"message": _serialize_message(msg), "adaptive_offset": None}

    msg.user_feedback = body.rating

    cache_uid = (msg.route_trace or {}).get("cache_entry_uid")
    if body.rating == -1 and cache_uid:
        get_prompt_cache().invalidate_entry(db, cache_uid)

    final_model_id = (msg.route_trace or {}).get("final_model_id")
    spec = None
    if final_model_id:
        spec = db.query(ModelSpec).filter(ModelSpec.model_id == final_model_id).first()
    if spec is None and msg.model_used:
        spec = db.query(ModelSpec).filter(ModelSpec.display_name == msg.model_used).first()

    new_offset = None
    if spec is not None:
        # Undo prior rating contribution cleanly when user toggles thumbs-up <-> thumbs-down
        delta = 0.0
        if previous == 1:
            spec.positive_feedback_count = max(0, (spec.positive_feedback_count or 0) - 1)
            delta -= 1.5
        elif previous == -1:
            spec.negative_feedback_count = max(0, (spec.negative_feedback_count or 0) - 1)
            delta += 2.0

        if body.rating == 1:
            spec.positive_feedback_count = (spec.positive_feedback_count or 0) + 1
            delta += 1.5
        else:
            spec.negative_feedback_count = (spec.negative_feedback_count or 0) + 1
            delta -= 2.0

        spec.adaptive_score_offset = max(
            -10.0, min(10.0, round((spec.adaptive_score_offset or 0.0) + delta, 2))
        )
        new_offset = spec.adaptive_score_offset

    db.commit()
    get_metadata_cache().invalidate(db)
    db.refresh(msg)
    return {"message": _serialize_message(msg), "adaptive_offset": new_offset}
