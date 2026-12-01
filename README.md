<p align="center">
  <img src="frontend/public/logo.png" alt="NeuroRoute Logo" width="96" />
</p>

# NeuroRoute

**NeuroRoute** is a Gemini-powered AI model evaluation and mathematical recommendation platform built for **SpectoV National Hackathon SNH'26 (AI Track — Challenge SNH-AI-02)**.

Given a general-purpose user query and priority profile, NeuroRoute sends the query and verified model catalogue to **Google Gemini** (its sole AI API) for structured capability analysis and range predictions, then runs an independent **Python mathematical scoring engine** to normalize metrics, enforce compatibility & calibration checks, compute evidence-derived confidence, and rank models transparently. **NeuroRoute does not execute user queries on other providers' models.**

---

## Key Features

- **Gemini-Only Query & Capability Analyzer**: Classifies query category, subcategory, difficulty, complexity (`0.0`–`1.0`), required capabilities, and query-specific prediction ranges (`suitability_range`, `predicted_latency_seconds`, `estimated_cost`) via `gemini-3.5-flash-lite` (configurable via `GEMINI_ANALYZER_MODEL`), with strict Pydantic validation, prompt-injection delimiters, retry limits, and zero fabricated responses.
- **Independent Python Mathematical Ranking Engine**:
  - Zero-safe 0–100 normalization (preferring independently measured TTFT and verified 1K-input / 500-output official pricing where available).
  - Complexity-based dynamic weight shifting (`±0.10` toward capability/suitability while summing strictly to `1.00`).
  - **Calibration & Comparability Guard**: Marks models lacking independent benchmarks and TTFT (`grok-4.3`) as `Pending calibration` rather than forcing misleading scores, and flags mixed reasoning-effort TTFT comparisons (`none` vs `max_adaptive`).
  - **Evidence-Derived Confidence**: Computes `high` / `medium` / `low` (`0–100`) from independent benchmark availability, TTFT measurements, official pricing, compatibility documentation, verification freshness, and range width—never blindly copying Gemini's confidence claim.
- **Priority Modes & Interactive What-If Simulator**:
  - `best_overall` (Balanced) — `0.40` capability/suitability / `0.30` latency / `0.30` cost
  - `best_quality` — `0.85` capability/suitability / `0.08` latency / `0.07` cost
  - `fastest_response` — `0.25` capability/suitability / `0.60` latency / `0.15` cost
  - `lowest_cost` — `0.25` capability/suitability / `0.15` latency / `0.60` cost
  - Instant custom weight recalculation via `POST /api/evaluate/{evaluation_uid}/recalculate`.
- **Research-Backed Model Catalogue (Verified `2026-12-02`)**:
  - **9 Active Models**: `gemini-3.8-flash` & `gemini-3.5-flash-lite` (Google), `claude-sonnet-4-6` & `claude-opus-4-6` (Anthropic), `gpt-6.2-sol` & `gpt-4.1-nano` (OpenAI), `deepseek-flash` (DeepSeek-V4.1-Flash), `grok-4.3` (xAI, pending independent benchmark calibration), and `llama-3.3-70b-versatile` (Meta hosted by Groq).
  - **7 Deprecated / Legacy Models Preserved**: `gemini-2.5-flash`, `gemini-2.5-pro`, `grok-3-mini`, `gpt-4.1`, `claude-sonnet-4`, `claude-opus-4`, and `llama-3.3-70b` (excluded from active recommendations while kept in Supabase for historical reproducibility).
  - **Strict Provenance Separation**: Official pricing, calculated `1,000 in + 500 out` comparison cost, Artificial Analysis Intelligence Index, TTFT with reasoning-effort conditions, compatibility flags, source URLs, and last-verified dates are stored separately from Gemini predictions; unverified fields display `Not available`.
- **Supabase PostgreSQL Persistence & Reproducible Snapshots**: Stores immutable `catalogue_snapshot` and `scoring_weights_snapshot` per evaluation alongside safe idempotent column migrations.
- **Stateless Demo Preview & Zero-Quota Exploration**: Built-in `Easy → Hardest` test presets and stateless `/api/demo/preview/*` endpoints let judges explore the UI immediately at ₹0 cost before connecting Supabase or Gemini keys, with all sample records explicitly labelled.
- **Kinetic Clarity React UI**: 8-page dashboard featuring Recharts analytics, `@xyflow/react` 5-stage pipeline visualization, and an interactive **Evidence Inspector** modal.

---

## Tech Stack

### Backend (`backend/`)
- **Framework**: FastAPI + Uvicorn
- **Validation & Settings**: Pydantic v2, `pydantic-settings`, `python-dotenv`
- **Database**: SQLAlchemy 2 + `psycopg[binary]` (Supabase PostgreSQL)
- **HTTP & Math**: `httpx`, `numpy`
- **Testing**: `pytest` (41 tests)

### Frontend (`frontend/`)
- **UI**: React 18, React Router v7, Tailwind CSS, Lucide Icons
- **Visualization**: Recharts, `@xyflow/react`
- **Build & HTTP**: Vite, Axios

---

## Project Structure

```text
NeuroRoute/
├── .env.example                          # Backend environment variable template
├── .gitignore
├── README.md
├── backend/
│   ├── pytest.ini
│   ├── requirements.txt
│   ├── app/
│   │   ├── main.py                       # FastAPI entrypoint & lifespan setup
│   │   ├── config.py                     # Typed Pydantic settings
│   │   ├── api/                          # health, models, evaluation, history, analytics, settings, demo_preview
│   │   ├── database/                     # ORM models, PostgreSQL session, safe migrations, verified seed data
│   │   ├── evaluation_engine/            # Orchestration, snapshots, & Easy-to-Hardest demo samples
│   │   ├── gemini_service/               # Gemini client, prompt builder, schema validator
│   │   ├── model_registry/               # Verified catalogue service & evidence schemas
│   │   └── scoring_engine/               # Compatibility checks, normalizer, weights, confidence, calibration & ranker
│   └── tests/                            # Pytest test suite (steps 1–5, 41 tests)
├── frontend/
│   ├── .env.example                      # Frontend environment variable template
│   ├── package.json
│   ├── vite.config.js                    # Dev server (port 5173) & /api proxy to :8000
│   └── src/
│       ├── api/client.js
│       ├── components/                   # AppShell, Button, EstimateBanner, EvidenceModal, StatusBadge
│       ├── context/                      # EvaluationContext, ToastContext
│       └── pages/                        # Overview, Playground, Comparison, Decision & Route Visualizers, History, Catalogue, Settings
└── stitch_neuroroute_adaptive_engine/    # UI design references & mockups
```

---

## Getting Started

### 1. Configure Environment Variables

Copy the root `.env.example` to `.env` and fill in your credentials (never commit `.env`):

```bash
cp .env.example .env
```

Key variables in `.env`:

| Variable | Description | Default |
|---|---|---|
| `APP_ENV` | Application environment | `development` |
| `APP_HOST` / `APP_PORT` | Backend bind host and port | `0.0.0.0` / `8000` |
| `CORS_ORIGINS` | Comma-separated allowed frontend origins | `http://localhost:5173,http://127.0.0.1:5173` |
| `DATABASE_URL` | Supabase PostgreSQL URI (`postgresql+psycopg://...`) | _(empty)_ |
| `GEMINI_API_KEY` | Google AI Studio Gemini API key | _(empty)_ |
| `GEMINI_ANALYZER_MODEL` | Gemini model used for query evaluation | `gemini-3.5-flash-lite` |
| `GEMINI_TIMEOUT_SECONDS` | Request timeout for Gemini calls | `20.0` |
| `GEMINI_MAX_RETRIES` | Retry count for Gemini calls | `2` |
| `MAX_QUERY_CHARS` | Maximum allowed query length | `12000` |
| `DEMO_MODE_ENABLED` | Enable built-in demo samples & preview | `true` |

For the frontend, optionally copy `frontend/.env.example` to `frontend/.env` (leave `VITE_API_BASE_URL` blank in local dev to use the built-in Vite `/api` proxy to `http://127.0.0.1:8000`).

---

### 2. Run the Backend

```bash
cd backend
python -m venv .venv
```

Activate the virtual environment:

- **Windows (PowerShell)**: `.\.venv\Scripts\Activate.ps1`
- **macOS / Linux**: `source .venv/bin/activate`

Install dependencies and start the API server:

```bash
pip install -r requirements.txt
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Interactive API docs will be available at `http://localhost:8000/docs`.

---

### 3. Run the Frontend

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173` in your browser.

### Frontend Routes
- `/` — Overview Dashboard
- `/playground` — AI Playground (with Easy → Hardest test presets)
- `/comparison` — Model Comparison (with `Pending calibration` & `EvidenceModal`)
- `/decision-visualizer` — Mathematical Decision Visualizer
- `/route-visualizer` — 5-Stage Route Visualizer (`@xyflow/react`)
- `/history` — Query History
- `/catalogue` — Model Catalogue (Active & Deprecated tabs + Evidence Inspector)
- `/settings` — Gemini & Scoring Settings

---

## API Overview

All API endpoints are mounted under `/api` (plus root `GET /`):

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/api/health` | Service, Supabase DB, and Gemini configuration status |
| `GET` | `/api/models` | List verified active & deprecated catalogue models with provenance |
| `POST` | `/api/evaluate` | Analyze a query with Gemini (or Demo Sample) and rank mathematically |
| `POST` | `/api/evaluate/{evaluation_uid}/recalculate` | Re-rank an evaluation snapshot with custom priority or weights |
| `POST` | `/api/demo/seed` | Seed clearly-labelled demo evaluation records |
| `GET` | `/api/history` | Search & filter past evaluation runs |
| `GET` | `/api/history/{evaluation_uid}` | Retrieve full breakdown, snapshot, and 5-stage route trace |
| `GET` | `/api/analytics/overview` | Aggregated dashboard metrics from persisted records |
| `GET` / `PUT` | `/api/settings` | Read or update scoring profiles, default priority, and catalogue flags |
| `GET` / `POST` | `/api/demo/preview/*` | Stateless demo preview endpoints when `DATABASE_URL` is unconfigured |

---

## Running Tests & Build Checks

From `backend/`:

```bash
pytest -v
```

From `frontend/`:

```bash
npm run build
```

---

## Third-Party Disclosures & Provenance

- **Google Gemini API (`ai.google.dev`)**: Sole external AI API used for query analysis and range estimation.
- **Artificial Analysis (`artificialanalysis.ai`)**: Source for independent Intelligence Index scores and Time to First Token (TTFT) latency measurements.
- **Provider Documentation**: Official pricing and compatibility reference links recorded per model from Google, Anthropic, OpenAI, DeepSeek, xAI, and GroqCloud.
- **Data Privacy Notice**: Queries submitted in Live Gemini mode are sent to Google Gemini API for evaluation; external models in the catalogue are never called.
