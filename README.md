# NeuroRoute: Self-Optimizing AI Inference Architecture

> **Problem Statement ID:** `02SNH-AI-02` — Adaptive AI Inference & Dynamic Computational Graph Platform

Modern AI systems frequently rely on a fixed pipeline:

```text
Input  ->  Single Fixed Model  ->  Output
```

Simple queries waste compute on oversized models, while complex or high-risk inputs need retrieval, tools, multimodal perception, and verification. **NeuroRoute** solves this through a **ChatGPT-style interface** backed by an adaptive inference engine that dynamically constructs its execution pathway for every request.

---

## Required Architecture Implemented

```text
Input (Text / PDF / Docs / Code / Image / Audio)
  │
  ▼
Complexity Estimator (backend/app/inference_engine/complexity_estimator.py)
  │
  ▼
Model / Tool Graph Generator (graph_planner.py  |  NeuroRoute Plus: decomposer.py)
  │
  ▼
Dynamic Execution Layer
  ├── Prompt Cache Fast Path (prompt_cache.py — exact & semantic L1/L2)
  ├── BM25 RAG Retrieval (rag_engine/retriever.py — KB & uploaded PDFs/docs)
  ├── Deterministic & External Tools (math_tool.py, code_tool.py, web_tool.py, file_parser.py)
  └── Heterogeneous Model Tiers (Groq: ALLaM 2 7B, Qwen 3.8 27B, GPT-OSS 120B | Gemini: 3.5 Flash-Lite, 3.5 Flash | optional GPT-4o mini)
  │
  ▼
Confidence Check (confidence_checker.py — completeness, hedging, truncation, tool & RAG grounding)
  │
  ├── Confident? ──► Early Termination (verifier node pruned)
  └── Uncertain / High-Risk? ──► Automatic Escalation / Cross-Model Verification
```

Every reply displays its **model attribution, TTFT + total latency, token cost, confidence score, and status badge** (`Early Stopped`, `Escalated`, `Cache Hit`, or `Branches Parallel`), alongside an **Inspect Route** `@xyflow/react` DAG viewer (`RouteDrawer.jsx`).

---

## How NeuroRoute Solves the 7 Challenge Decisions

| Dynamic Decision | Implementation in NeuroRoute |
| :--- | :--- |
| **1. Which model should run?** | `build_execution_plan()` in [graph_planner.py](file:///c:/NeuroRoute/backend/app/inference_engine/graph_planner.py) scores eligible models using normalized Capability, TTFT Latency, and Cost weights (40/30/30 Balanced default, configurable in `/settings`) plus self-optimizing feedback offsets. |
| **2. Whether retrieval (RAG) is necessary** | `estimate_complexity()` triggers [RagRetriever](file:///c:/NeuroRoute/backend/app/rag_engine/retriever.py) (BM25 over PostgreSQL/SQLite `KnowledgeChunk` records and attached files) when knowledge/document grounding is needed, and prunes RAG otherwise. |
| **3. Whether vision/audio processing is required** | [file_parser.py](file:///c:/NeuroRoute/backend/app/tools/file_parser.py) detects attached images and audio files and filters candidate eligibility strictly to multimodal models (`Gemini 3.5 Flash-Lite` / `Gemini 3.5 Flash`). |
| **4. Whether an external tool should be invoked** | Selectively activates safe AST arithmetic ([math_tool.py](file:///c:/NeuroRoute/backend/app/tools/math_tool.py)), Python/JSON static validation ([code_tool.py](file:///c:/NeuroRoute/backend/app/tools/code_tool.py)), and live Wikipedia/DuckDuckGo factual lookup ([web_tool.py](file:///c:/NeuroRoute/backend/app/tools/web_tool.py)). |
| **5. Whether another model should verify the result** | High-risk tasks and low-confidence primary outputs (`score < confidence_threshold`) automatically escalate to a distinct verifier model (`pipeline.py`). |
| **6. How much computational budget should be allocated** | Dynamically assigns token ceilings and USD cost caps per difficulty tier (`easy`, `moderate`, `high_risk`) and checks remaining budget headroom before escalation. |
| **7. When the system should stop reasoning** | Terminates early (`early_stopped = True`) as soon as confidence clears threshold on simple/moderate queries, pruning downstream verifier execution. |

---

## Expected Deliverables Coverage

1. **At Least 3 Computational Components / Models:**
   - **6 Models Across 3 Providers:** `ALLaM 2 7B` (`small`), `Gemini 3.5 Flash-Lite` (`small`, multimodal), `Qwen 3.8 27B` (`medium`), `GPT-4o mini` (`medium`, optional), `GPT-OSS 120B` (`large`), `Gemini 3.5 Flash` (`large`, multimodal).
   - **Local & External Components:** Complexity Estimator, Two-Tier Prompt Cache, BM25 RAG Retriever, AST Math Solver, Python/JSON Validator, Wikipedia/DuckDuckGo Web Lookup, Confidence Gate, and Parallel Task Decomposer (`NeuroRoute Plus`).
2. **Dynamic Routing (+ `NeuroRoute Plus` Parallel Mode):**
   - Standard **`NeuroRoute`** dynamically routes single prompts across tiers:
     - *Easy request* → Small model (`ALLaM 2 7B`, ~90–135 ms TTFT) → Early stop.
     - *Moderate request* → Selective RAG / deterministic tools + Medium model (`Qwen 3.8 27B`, ~300–500 ms).
     - *High-risk request* → Multi-model execution + cross-model verification (`GPT-OSS 120B` + `Qwen 3.8 27B`, ~1.9 sec).
   - **`NeuroRoute Plus (BETA)`** ([decomposer.py](file:///c:/NeuroRoute/backend/app/inference_engine/decomposer.py), [plus_pipeline.py](file:///c:/NeuroRoute/backend/app/inference_engine/plus_pipeline.py)) splits multi-part requests into parallel sub-tasks (`small` for easy parts + `medium`/`large` for hard parts simultaneously via `asyncio.gather()`), visualizing the forked DAG and parallel latency savings.
3. **Confidence Estimation:**
   - Objective multi-signal scorer ([confidence_checker.py](file:///c:/NeuroRoute/backend/app/inference_engine/confidence_checker.py)) checking response completeness, hedging/refusal phrases, max-token truncation, math tool agreement, code symbol coverage, RAG/web grounding overlap, and multi-model verification confirmation.
4. **Cost & Latency Tracking (+ Self-Optimization Loop):**
   - Captures real **TTFT** (`ttft_ms`), end-to-end **total latency** (`latency_ms`), input/output tokens, and **USD cost** per query under every answer and in PostgreSQL/SQLite.
   - `👍` / `👎` feedback buttons (`POST /api/chat/messages/{id}/feedback`) and automatic escalations continuously adjust each model's `adaptive_score_offset` (`[-10.0, +10.0]`) for future routing.
5. **Automatic Escalation:**
   - When primary model confidence drops below threshold (`0.75` default) or a high-risk prompt requires review, NeuroRoute automatically escalates to a stronger/verifier model and logs the escalation path inside the DAG trace.
6. **Measurable Improvement Over a Fixed Pipeline:**
   - Built-in `/benchmarks` suite ([runner.py](file:///c:/NeuroRoute/backend/app/benchmark_engine/runner.py), [BenchmarkPage.jsx](file:///c:/NeuroRoute/frontend/src/pages/BenchmarkPage.jsx)) compares a **Fixed Heavy Pipeline** (always runs RAG + Tools + Strongest Model + Second-Model Verifier) against **Adaptive NeuroRoute** across 6 Easy/Moderate/High-Risk cases, measuring latency saved %, USD cost saved %, token reduction %, escalation rate, and pass rate (`live` or `simulated_offline` mode).

---

## Project Structure

```text
NeuroRoute/
├── backend/
│   ├── app/
│   │   ├── api/               # /api/health, /api/chat (+ /stream, /feedback), /api/knowledge, /api/benchmarks, /api/settings
│   │   ├── benchmark_engine/  # Fixed Heavy vs Adaptive benchmark dataset & runner
│   │   ├── database/          # SQLAlchemy models, Supabase/SQLite session, L1 meta_cache, seed
│   │   ├── inference_engine/  # complexity_estimator, decomposer, graph_planner, pipeline, plus_pipeline, confidence_checker, prompt_cache
│   │   ├── providers/         # GeminiExecutor, OpenAICompatibleExecutor (Groq/OpenAI), pooled httpx client, registry
│   │   ├── rag_engine/        # Overlapping chunker & BM25 retriever
│   │   ├── tools/             # file_parser (pypdf/media), math_tool (AST), code_tool (AST/JSON), web_tool (Wikipedia/DDG)
│   │   ├── config.py
│   │   └── main.py
│   ├── tests/                 # Pytest suite (16 tests across API, Plus parallel mode, cache, providers, tools/RAG)
│   └── requirements.txt
├── frontend/
│   ├── public/                # logo.png, favicon.png
│   └── src/
│       ├── api/client.js
│       ├── components/        # AppShell, RouteDrawer (@xyflow/react DAG), MarkdownContent, Button, StatusBadge
│       ├── context/ToastContext.jsx
│       └── pages/             # ChatPage, KnowledgePage, BenchmarkPage, SettingsPage
├── .env.example
└── README.md
```

---

## Quick Start

### 1. Configure Environment (`c:\NeuroRoute\.env`)
Copy `.env.example` to `.env` (never commit `.env` to Git):

```env
# Optional Supabase PostgreSQL URI (use IPv4 Session Pooler on Windows/IPv4 networks);
# leave blank to use local SQLite (backend/neuroroute_local.db).
DATABASE_URL=postgresql+psycopg://postgres.<PROJECT_REF>:<PASSWORD>@aws-0-<REGION>.pooler.supabase.com:5432/postgres?sslmode=require

GEMINI_API_KEY=your_google_ai_studio_key
GEMINI_FAST_MODEL=gemini-3.5-flash-lite
GEMINI_STRONG_MODEL=gemini-3.5-flash

GROQ_API_KEY=your_groq_cloud_key
GROQ_SMALL_MODEL=allam-2-7b
GROQ_MEDIUM_MODEL=qwen/qwen3.8-27b
GROQ_LARGE_MODEL=openai/gpt-oss-120b

OPENAI_API_KEY=
```

### 2. Run Backend (`http://127.0.0.1:8000`)

```powershell
cd c:\NeuroRoute\backend
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

### 3. Run Frontend (`http://localhost:5173`)

```powershell
cd c:\NeuroRoute\frontend
npm install
npm run dev
```

---

## Tests & Build Verification

```powershell
# Backend test suite (pytest)
cd c:\NeuroRoute\backend
.\.venv\Scripts\python.exe -m pytest -v

# Frontend production bundle (Vite)
cd c:\NeuroRoute\frontend
npm run build
```
