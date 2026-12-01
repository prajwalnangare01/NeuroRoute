<p align="center">
  <img src="frontend/public/logo.png" alt="NeuroRoute Logo" width="96" />
</p>

# NeuroRoute

**NeuroRoute** is a Gemini-powered AI model evaluation and mathematical recommendation platform. Given a user query and priority profile, NeuroRoute uses Google Gemini as a structured query & candidate-model analyzer and then applies an independent, transparent mathematical scoring engine to rank models across suitability, estimated latency, and estimated cost.

---

## Key Features

- **Gemini Query & Capability Analyzer**: Classifies query domain, complexity (`0.0`–`1.0`), required capabilities, modality, and predicted performance ranges (`suitability_score`, latency min/max, token estimates) via `gemini-2.5-flash` (configurable).
- **Independent Mathematical Ranking Engine**: Normalizes suitability, latency, and cost across compatible models in the catalogue and computes transparent, reproducible weighted scores with complexity-based dynamic weight adjustments (`±0.10` toward suitability).
- **Priority Modes & Custom Weights**:
  - `best_overall` — `0.50` suitability / `0.25` latency / `0.25` cost
  - `best_quality` — `0.85` suitability / `0.08` latency / `0.07` cost
  - `fastest_response` — `0.30` suitability / `0.55` latency / `0.15` cost
  - `lowest_cost` — `0.30` suitability / `0.15` latency / `0.55` cost
  - Custom weight profiles and instant score recalculation (`POST /api/evaluate/{evaluation_uid}/recalculate`).
- **Pre-Seeded Reference Model Catalogue**: Includes baseline metadata, capabilities, context windows, and reference pricing for:
  - `gemini-2.5-flash` & `gemini-2.5-pro` (Google)
  - `gpt-4o-mini` & `gpt-4.1` (OpenAI)
  - `claude-sonnet-4` (Anthropic)
  - `grok-3-mini` (xAI)
  - `llama-3.3-70b` (Meta / Open Weights)
- **Demo Mode & Offline Resilience**: Includes built-in demo evaluation samples (`DEMO_MODE_ENABLED=true`) and degraded startup support when `DATABASE_URL` is not yet configured.
- **Interactive Frontend Dashboard**: React + Vite + Tailwind CSS UI featuring Recharts analytics and React Flow (`@xyflow/react`) routing visualizations.

---

## Tech Stack

### Backend (`backend/`)
- **Framework**: FastAPI + Uvicorn
- **Validation & Settings**: Pydantic v2, `pydantic-settings`, `python-dotenv`
- **Database**: SQLAlchemy 2 + `psycopg[binary]` (PostgreSQL / Supabase)
- **HTTP & Math**: `httpx`, `numpy`
- **Testing**: `pytest`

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
├── backend/
│   ├── pytest.ini
│   ├── requirements.txt
│   ├── app/
│   │   ├── main.py                       # FastAPI entrypoint & lifespan setup
│   │   ├── config.py                     # Typed Pydantic settings
│   │   ├── api/                          # Route handlers (health, models, evaluation, history, analytics, settings)
│   │   ├── database/                     # SQLAlchemy models, session, seed data
│   │   ├── evaluation_engine/            # Orchestration & demo samples
│   │   ├── gemini_service/               # Gemini client, prompt builder, schema validator
│   │   ├── model_registry/               # Model catalogue service & schemas
│   │   └── scoring_engine/               # Compatibility checks, normalizer, weights, ranker
│   └── tests/                            # Pytest test suite (steps 1–4)
├── frontend/
│   ├── .env.example                      # Frontend environment variable template
│   ├── package.json
│   ├── vite.config.js                    # Dev server (port 5173) & /api proxy to :8000
│   └── src/
│       ├── api/client.js
│       ├── components/                   # AppShell, EstimateBanner, StatusBadge
│       ├── context/EvaluationContext.jsx
│       └── pages/                        # Overview, Playground, Comparison, Visualizers, History, Catalogue, Settings
└── stitch_neuroroute_adaptive_engine/    # UI design references & mockups
```

---

## Getting Started

### 1. Configure Environment Variables

Copy the root `.env.example` to `.env` and fill in your credentials:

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
| `GEMINI_ANALYZER_MODEL` | Gemini model used for query evaluation | `gemini-2.5-flash` |
| `GEMINI_TIMEOUT_SECONDS` | Request timeout for Gemini calls | `20.0` |
| `GEMINI_MAX_RETRIES` | Retry count for Gemini calls | `2` |
| `MAX_QUERY_CHARS` | Maximum allowed query length | `12000` |
| `DEMO_MODE_ENABLED` | Enable built-in demo samples | `true` |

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
- `/playground` — AI Playground
- `/comparison` — Model Comparison
- `/decision-visualizer` — Decision Visualizer
- `/route-visualizer` — Route Visualizer
- `/history` — Query History
- `/catalogue` — Model Catalogue
- `/settings` — Settings

---

## API Overview

All API endpoints are mounted under `/api` (plus root `GET /`):

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/api/health` | Service, database, and Gemini configuration status |
| `GET` | `/api/models` | List seeded catalogue models and capabilities |
| `POST` | `/api/evaluate` | Analyze a query with Gemini and rank candidate models |
| `POST` | `/api/evaluate/{evaluation_uid}/recalculate` | Re-rank an evaluation with new priority mode or weights |
| `POST` | `/api/demo/seed` | Seed demo evaluation records |
| `GET` | `/api/history` | List past evaluation runs |
| `GET` | `/api/history/{evaluation_uid}` | Retrieve full breakdown for a single evaluation |
| `GET` | `/api/analytics/overview` | Aggregated dashboard metrics |
| `GET` / `PUT` | `/api/settings` | Read or update active scoring configuration |

---

## Running Tests

From the `backend/` directory (with your virtual environment activated):

```bash
pytest
```
