from __future__ import annotations

import asyncio
import io
import httpx
from pypdf import PdfWriter
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database.models import KnowledgeChunk, KnowledgeDocument
from app.database.session import Base
from app.rag_engine.retriever import RagRetriever, chunk_text
from app.tools.code_tool import run_code_validator
from app.tools.file_parser import parse_uploaded_file
from app.tools.math_tool import run_math_solver, safe_eval_math
from app.tools.web_tool import run_web_lookup


def test_math_solver_safe_eval_and_extraction():
    assert safe_eval_math("(45 * 18) + sqrt(144)") == 822.0
    res_pct = run_math_solver("Can you calculate 15% of 240?")
    assert res_pct.invoked is True
    assert res_pct.status == "ok"
    assert res_pct.numeric_value == 36.0

    res_none = run_math_solver("Tell me a joke about cats.")
    assert res_none.invoked is False


def test_code_validator_python_and_json():
    good_py = run_code_validator("Check this code:\n```python\ndef add(a, b):\n    return a + b\n```")
    assert good_py.invoked is True
    assert good_py.status == "ok"
    assert "add" in good_py.symbols

    bad_py = run_code_validator("Fix:\n```python\ndef broken(:\n    pass\n```")
    assert bad_py.invoked is True
    assert bad_py.status == "error"

    good_json = run_code_validator('Validate JSON:\n```json\n{"service": "neuroroute", "ok": true}\n```')
    assert good_json.status == "ok"
    assert "service" in good_json.symbols


def test_file_parser_text_image_and_pdf():
    txt = parse_uploaded_file("notes.md", "text/markdown", b"# Title\nHello NeuroRoute")
    assert txt.modality == "document"
    assert "Hello NeuroRoute" in txt.extracted_text

    img = parse_uploaded_file("diagram.png", "image/png", b"\x89PNG\r\n\x1a\n")
    assert img.modality == "image"
    assert img.char_count == 0

    writer = PdfWriter()
    writer.add_blank_page(width=200, height=200)
    buf = io.BytesIO()
    writer.write(buf)
    pdf = parse_uploaded_file("empty.pdf", "application/pdf", buf.getvalue())
    assert pdf.modality == "document"
    assert pdf.page_count == 1


def test_bm25_retriever_across_db_and_inline_docs():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine)
    db = Session()
    try:
        doc = KnowledgeDocument(
            doc_uid="doc1",
            filename="sla_policy.md",
            content_type="text/markdown",
            char_count=120,
            chunk_count=1,
            is_builtin_sample=True,
        )
        db.add(doc)
        db.flush()
        for idx, ch in enumerate(chunk_text("NeuroRoute Pro tier SLA is 99.9% uptime with a 14-day refund window.")):
            db.add(KnowledgeChunk(document_id=doc.id, chunk_index=idx, text_content=ch))
        db.commit()

        retriever = RagRetriever()
        res = retriever.retrieve(
            query="What is the SLA uptime and refund policy?",
            db=db,
            inline_documents=[("custom_notes.txt", "Custom enterprise contract includes dedicated GPU pool.")],
            top_k=3,
        )
        assert res.invoked is True
        assert res.total_corpus_chunks == 2
        assert any("99.9%" in c.text for c in res.chunks)
    finally:
        db.close()


def test_web_lookup_wikipedia_mock_http():
    def wiki_handler(request: httpx.Request) -> httpx.Response:
        if "opensearch" in str(request.url):
            return httpx.Response(200, json=["tokyo", ["Tokyo"], [""], ["https://en.wikipedia.org/wiki/Tokyo"]])
        return httpx.Response(
            200,
            json={
                "extract": "Tokyo is the capital and most populous city of Japan.",
                "content_urls": {"desktop": {"page": "https://en.wikipedia.org/wiki/Tokyo"}},
            },
        )

    res = asyncio.run(
        run_web_lookup("Look up population of Tokyo on Wikipedia", transport=httpx.MockTransport(wiki_handler))
    )
    assert res.invoked is True
    assert res.status == "ok"
    assert res.title == "Tokyo"
    assert "Japan" in res.summary
