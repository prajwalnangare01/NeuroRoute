from __future__ import annotations

import io
import mimetypes
from dataclasses import dataclass
from pathlib import Path

from pypdf import PdfReader

TEXT_EXTENSIONS = {
    ".txt",
    ".md",
    ".markdown",
    ".csv",
    ".tsv",
    ".json",
    ".py",
    ".js",
    ".jsx",
    ".ts",
    ".tsx",
    ".yaml",
    ".yml",
    ".sql",
    ".log",
    ".html",
    ".css",
    ".xml",
    ".env",
}

IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".gif"}
AUDIO_EXTENSIONS = {".mp3", ".wav", ".ogg", ".m4a", ".webm", ".flac"}


@dataclass
class ParsedAttachment:
    """Normalized metadata and extracted text from a user-uploaded file."""

    filename: str
    content_type: str
    modality: str  # "document" | "image" | "audio"
    raw_bytes: bytes
    extracted_text: str
    char_count: int
    page_count: int = 0
    extraction_warning: str = ""


def _infer_content_type(filename: str, content_type: str) -> str:
    cleaned = (content_type or "").split(";")[0].strip().lower()
    if cleaned and cleaned != "application/octet-stream":
        return cleaned
    guessed, _ = mimetypes.guess_type(filename)
    return (guessed or "application/octet-stream").lower()


def parse_uploaded_file(filename: str, content_type: str, raw_bytes: bytes) -> ParsedAttachment:
    """Parse PDF, plain-text/code, image, or audio attachments without unsafe execution."""
    safe_name = Path(filename or "upload.bin").name
    ext = Path(safe_name).suffix.lower()
    mime = _infer_content_type(safe_name, content_type)

    if mime.startswith("image/") or ext in IMAGE_EXTENSIONS:
        resolved_mime = mime if mime.startswith("image/") else f"image/{ext.lstrip('.') or 'png'}"
        return ParsedAttachment(
            filename=safe_name,
            content_type=resolved_mime,
            modality="image",
            raw_bytes=raw_bytes,
            extracted_text=f"[Image attached: {safe_name}, {len(raw_bytes)} bytes]",
            char_count=0,
        )

    if mime.startswith("audio/") or ext in AUDIO_EXTENSIONS:
        resolved_mime = mime if mime.startswith("audio/") else f"audio/{ext.lstrip('.') or 'mpeg'}"
        return ParsedAttachment(
            filename=safe_name,
            content_type=resolved_mime,
            modality="audio",
            raw_bytes=raw_bytes,
            extracted_text=f"[Audio attached: {safe_name}, {len(raw_bytes)} bytes]",
            char_count=0,
        )

    if mime == "application/pdf" or ext == ".pdf":
        reader = PdfReader(io.BytesIO(raw_bytes))
        pages = []
        for idx, page in enumerate(reader.pages, start=1):
            text = (page.extract_text() or "").strip()
            if text:
                pages.append(f"[Page {idx}]\n{text}")
        extracted = "\n\n".join(pages).strip()
        warning = ""
        if len(reader.pages) > 0 and len(extracted) < 20:
            warning = (
                f"'{safe_name}' has {len(reader.pages)} page(s) with no selectable text "
                "(likely a scanned or image-only PDF). Suggest uploading a text-based PDF or screenshot/image."
            )
        return ParsedAttachment(
            filename=safe_name,
            content_type="application/pdf",
            modality="document",
            raw_bytes=raw_bytes,
            extracted_text=extracted,
            char_count=len(extracted),
            page_count=len(reader.pages),
            extraction_warning=warning,
        )

    if mime.startswith("text/") or ext in TEXT_EXTENSIONS or mime in {"application/json", "application/javascript"}:
        extracted = raw_bytes.decode("utf-8", errors="replace").strip()
        return ParsedAttachment(
            filename=safe_name,
            content_type=mime if mime != "application/octet-stream" else "text/plain",
            modality="document",
            raw_bytes=raw_bytes,
            extracted_text=extracted,
            char_count=len(extracted),
            page_count=1 if extracted else 0,
        )

    raise ValueError(f"Unsupported file type '{mime}' ({safe_name}). Supported: PDF, text/code, images, audio.")
