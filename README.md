# NeuroRoute — Self-Optimizing AI Inference Architecture

NeuroRoute is an adaptive AI inference system built around a clean **ChatGPT-style interface** for **SpectoV National Hackathon SNH'26 (`02SNH-AI-02`)**.

Instead of sending every prompt to a single fixed model, NeuroRoute inspects every request and attached file (PDF, text, code, image, audio) and dynamically constructs its own computational pathway in the background:

```text
Input
  -> Complexity Estimator
  -> Dynamic Model / Tool Graph Generation
  -> Conditional RAG (BM25) & Deterministic Tools (Math AST / Python & JSON Validator)
  -> Optimal Model Execution (Google Gemini / Groq Llama / OpenAI)
  -> Calibrated Confidence Check
  -> Automatic Escalation / Second-Model Verification or Early Stop
```

Each response ends with a clear attribution footer (`Answered by <Model> (<Provider>)`, latency, token cost, confidence, and escalation/early-stop status) plus an interactive **Inspect Route** drawer showing the executed vs. pruned `@xyflow/react` DAG.

## Architecture Highlights

1. **Dynamic 7-Decision Planner (`backend/app/inference_engine/graph_planner.py`)**
   - Chooses the optimal model tier (`small`, `medium`, `large`) using normalized mathematical scoring across capability, TTFT latency, and token cost.
   - Enables or prunes **BM25 RAG retrieval** (`backend/app/rag_engine/retriever.py`).
   - Enforces **vision / audio modality eligibility** (`backend/app/tools/file_parser.py`).
   - Invokes deterministic **Math AST Solver** and **Python/JSON Static Validator** tools (`backend/app/tools/`).
   - Allocates dynamic token & USD cost budgets and stopping rules per query difficulty.
2. **Confidence Check & Automatic Escalation (`backend/app/inference_engine/confidence_checker.py`, `pipeline.py`)**
   - Checks output grounding against retrieved RAG chunks, deterministic tool agreement, hedging phrases, and truncation signals.
   - Early-stops when confident, or automatically escalates to a stronger/verifier model when confidence falls below threshold or on high-risk queries.
3. **Fixed Heavy vs. Adaptive Benchmarks (`backend/app/benchmark_engine/runner.py`)**
   - Compares a fixed heavyweight baseline pipeline against Adaptive NeuroRoute across Easy, Moderate, and High-Risk cases, measuring latency reduction, token reduction, USD cost savings, escalation rate, and pass rate.

## Setup Instructions

### 1. Backend (`c:\NeuroRoute\backend`)

```powershell
cd c:\NeuroRoute\backend
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Create `c:\NeuroRoute\.env` (copy from `.env.example`) and add free-tier API keys:

```env
DATABASE_URL=              # Optional Supabase PostgreSQL URL; falls back to neuroroute_local.db SQLite if empty
GEMINI_API_KEY=            # Google AI Studio key (multimodal + flash/strong tiers)
GROQ_API_KEY=              # Groq Cloud key (fast Llama 3.1 8B / 3.3 70B tiers)
```

Start the FastAPI backend:

```powershell
cd c:\NeuroRoute\backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

### 2. Frontend (`c:\NeuroRoute\frontend`)

```powershell
cd c:\NeuroRoute\frontend
npm install
npm run dev
```

Open `http://localhost:5173`.

## Running Tests

```powershell
cd c:\NeuroRoute\backend
.\.venv\Scripts\python.exe -m pytest -v
```
