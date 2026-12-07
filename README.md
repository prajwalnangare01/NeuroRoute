# NeuroRoute

**An adaptive AI inference orchestration system that dynamically plans, executes, evaluates and optimizes AI workflows based on query complexity, execution cost, latency and confidence.**

![Python 3.14](https://img.shields.io/badge/Python-3.14-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688?logo=fastapi&logoColor=white)
![React 18](https://img.shields.io/badge/React-18.3-61DAFB?logo=react&logoColor=black)
![Vite](https://img.shields.io/badge/Vite-7.3-646CFF?logo=vite&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-Supabase-3ECF8E?logo=supabase&logoColor=white)
![Tests](https://img.shields.io/badge/Pytest-22%20Passed-059669)

Built for **SpectoV National Hackathon SNH'26 — Challenge `SNH-AI-02`**.

---

## Architecture & Impact Highlights

| Pillar | Capabilities & Measured Impact | Key Modules |
| :--- | :--- | :--- |
| **Adaptive Orchestration** | Full-stack FastAPI + React multi-stage pipeline (`Cache → Complexity Estimator → Graph Planner → Conditional RAG/Tools → Model → Confidence Gate → Escalation`) with `context_window` & modality filtering, AST math + Python/JSON validators, pooled SSE streaming, and **22/22 passing tests**. | [`pipeline.py`](backend/app/inference_engine/pipeline.py), [`graph_planner.py`](backend/app/inference_engine/graph_planner.py), [`confidence_checker.py`](backend/app/inference_engine/confidence_checker.py) |
| **Parallel Execution & Guardrails** | **NeuroRoute Plus** parallel multi-model task splitting (`asyncio.gather`), **Quality-Gated Self-Optimization** (`adaptive_score_offset` with automatic rollback when escalation rate crosses `35%`), and **Budget per Query + `Ask If Over Budget`** human-in-the-loop control. | [`plus_pipeline.py`](backend/app/inference_engine/plus_pipeline.py), [`meta_cache.py`](backend/app/database/meta_cache.py), [`decomposer.py`](backend/app/inference_engine/decomposer.py) |
| **Measurable Cost & Accuracy Gains** | Eliminates static-pipeline waste (**`-84.3%` latency**, **`-76.7%` USD cost**, **`-58.0%` tokens** in live benchmarks), prevents RAG hallucination via `retrieval_confidence` + honest abstention + scanned-PDF warnings, and inherits follow-up turn context. | [`retriever.py`](backend/app/rag_engine/retriever.py), [`file_parser.py`](backend/app/tools/file_parser.py), [`ImpactPage.jsx`](frontend/src/pages/ImpactPage.jsx) |
| **Conversational UX** | Minimal ChatGPT-style interface with expandable complexity-tagged starter examples, live pipeline stage badges, mobile-responsive animated sidebar, chat-scoped over-budget permission bar, and plain-English **Settings** & **About** pages. | [`ChatPage.jsx`](frontend/src/pages/ChatPage.jsx), [`AppShell.jsx`](frontend/src/components/AppShell.jsx), [`SettingsPage.jsx`](frontend/src/pages/SettingsPage.jsx) |
| **Production Scalability** | L1 in-memory caches (`meta_cache`, `prompt_cache`, `warm_kb_cache` dropping BM25 RAG to **`1 ms`**), batched single-commit persistence on Supabase PostgreSQL/SQLite, automatic long-chat history compaction, and `429`/`5xx` provider failover. | [`prompt_cache.py`](backend/app/inference_engine/prompt_cache.py), [`chat.py`](backend/app/api/chat.py), [`session.py`](backend/app/database/session.py) |
| **Inspectability & Benchmarks** | Interactive `@xyflow/react` **Execution DAG Inspector** (`Inspect Route`), reproducible **Benchmarks** (Adaptive vs. Fixed Heavy, live & offline), and cumulative **Usage Impact** ROI dashboard. | [`RouteDrawer.jsx`](frontend/src/components/RouteDrawer.jsx), [`BenchmarkPage.jsx`](frontend/src/pages/BenchmarkPage.jsx), [`AboutPage.jsx`](frontend/src/pages/AboutPage.jsx) |

### Interactive Walkthrough

1. **Adaptive Routing (`/` → `Show examples`):** Try an `Easy • Small Model` prompt (`~134 ms` TTFT) vs. a `High-Risk • Large + Verify` prompt, then open **Inspect Route** to inspect executed vs. pruned DAG nodes.
2. **Parallel Decomposition (`NeuroRoute Plus`):** Toggle **NeuroRoute Plus** and send a compound prompt to see Small + Large models execute concurrently.
3. **Budget & Permission Guardrails (`/settings` → `/`):** Set **Budget per Query** to `Ultra-Low ($0.0005)` with **`Ask If Over Budget`** enabled, then send a complex prompt to trigger the chat-scoped `Stay in Budget` / `Run Higher Model` bar.
4. **Live ROI & Benchmarks (`/impact` & `/benchmarks`):** Review cumulative cost/time saved across chats alongside side-by-side Adaptive vs. Fixed Heavy benchmark runs.

---

## Project Overview

Most AI applications send every query through a static pipeline (`Input -> Single Large Model -> Output`). A factual lookup consumes the same compute budget as a multi-tenant security review, and complex tasks fail silently when a model guesses without retrieval, deterministic verification, or cross-checking.

**NeuroRoute** is more than a model selector. It orchestrates an adaptive, multi-stage inference lifecycle:

1. **User submits a query** (plain text, PDF, code, Markdown/CSV/JSON, image, or audio).
2. **Prompt Cache** checks for exact or guarded semantic matches in an L1 memory mirror backed by PostgreSQL/SQLite.
3. **Complexity Estimator** analyzes task difficulty, required modalities, retrieval triggers, deterministic tools, and risk level.
4. **Dynamic Planner / Task Decomposer** generates an execution DAG selecting eligible model tiers, RAG retrieval, tools, token/USD budgets, and stopping criteria.
5. **Execution Layer** runs only the planned nodes (using keep-alive HTTP connection pools and SSE streaming).
6. **Confidence Evaluator** scores the output using completeness, hedging, truncation, deterministic tool agreement, and retrieval overlap.
7. **Escalation / Verification Gate** either returns early when confident or escalates to a second verifier model.
8. **Telemetry & Quality-Gated Self-Optimization** persists the full DAG trace and token/cost/TTFT metrics, automatically updating model routing offsets (`+0.15` on early stop, `-0.30` on escalation) with automatic rollback if escalation rates spike.

---

## Problem Statement

Modern AI systems typically hardcode one static inference graph regardless of input difficulty:

- **Simple queries** pay unnecessary latency and token cost on large reasoning models.
- **Knowledge-grounded queries** hallucinate when retrieval is omitted, while **non-knowledge queries** waste time if retrieval always runs.
- **Arithmetic and syntax queries** fail when delegated purely to autoregressive token prediction instead of deterministic evaluators.
- **High-risk queries** return unverified outputs without confidence estimation or escalation to a stronger model.

Challenge `SNH-AI-02` asks for a self-optimizing architecture that dynamically determines which model runs, whether RAG, vision/audio, external tools, or second-model verification are required, what compute budget to allocate, and when to stop reasoning—while demonstrating measurable improvements over a fixed pipeline.

---

## Our Solution

NeuroRoute implements a full-stack orchestration engine in **FastAPI** and **React** exposed through a familiar conversational UI:

- **Standard Mode (`NeuroRoute`):** Executes a dynamic single-path computational graph (`Cache -> Complexity Estimator -> Graph Planner -> Conditional RAG/Tools -> Selected Model -> Confidence Gate -> Early Stop or Verifier Escalation`).
- **Parallel Decomposition Mode (`NeuroRoute Plus`, Beta):** Splits explicit or LLM-detected multi-part prompts into up to 3 focused sub-tasks (e.g., routing a trivial CSS edit to a small fast tier while simultaneously routing a React component or security task to a stronger tier via `asyncio.gather()`), then stitches or synthesizes the outputs.
- **Inspectable Execution Trace:** Every answer attaches an attribution bar (`model`, `provider`, `tier`, `TTFT`, `total latency`, `cost USD`, `confidence`, and `Early Stopped` / `Escalated` / `Cache Hit` / `Branches Parallel` status) and opens a visual `@xyflow/react` DAG inspector.

---

## Key Features

- **Complexity-Aware Inference:** Rule-based prompt, attachment, and risk analyzer (`easy`, `moderate`, `high_risk`) across 7 categories (`general`, `math`, `coding`, `knowledge_qa`, `web_lookup`, `multimodal`, `high_stakes_reasoning`).
- **Dynamic Execution Graph Generation:** Constructs per-request `GraphNode` and `GraphEdge` topologies marking executed, escalated, cached, and pruned components.
- **Adaptive Model & Tool Selection:** Normalized multi-objective scoring (`capability`, `typical TTFT`, `standard request cost`) paired with modality (`vision`, `audio`, `reasoning`) and `context_window` eligibility filtering, conditional tools (`BM25 RAG` with retrieval-confidence checks, AST `math_solver`, Python/JSON `code_validator`, Wikipedia/DuckDuckGo `web_lookup`), and safe failover.
- **Confidence-Based Verification & Conditional Escalation:** Multi-signal calibration (`evaluate_confidence`) handles honest RAG abstentions and triggers automatic escalation to a second model whenever confidence falls below threshold (default `0.75`) or `high_risk` verification is enabled.
- **Cost, Budget & Latency Awareness:** Two-tier exact/semantic prompt cache (`prompt_cache.py`), in-process metadata cache (`meta_cache.py`), pooled HTTP/SSE clients (`get_pooled_async_client`), automatic long-chat history compaction, per-query USD budget caps, and an **`Ask If Over Budget`** permission prompt when a suggested model exceeds the user's cap.
- **Execution Transparency & Quality-Gated Self-Optimization:** Full step timelines stored in PostgreSQL/SQLite (`route_trace` JSON), live **Usage Impact** savings dashboard, and automatic `adaptive_score_offset` updates (`[-10.0, +10.0]`) with quality-gate rollback when a model's escalation rate crosses `35%`.
- **Adaptive-vs-Fixed Benchmarking:** Reproducible evaluation runner comparing a 5-component Fixed Heavy baseline against Adaptive NeuroRoute across 6 standardized cases.

---

## System Architecture Diagram

```mermaid
flowchart TD
    U["User Query & Attachments<br/>(Text, PDF, Code, Image, Audio)"] --> M{"Chat Mode"}

    M -- "Standard (NeuroRoute)" --> C0["Stage 0: Two-Tier Prompt Cache<br/>(Exact SHA-256 & Guarded Semantic Similarity)"]
    C0 -- "Cache Hit" --> OUT["Final Response + RouteTrace<br/>(Attribution, DAG, Cost, TTFT)"]
    C0 -- "Cache Miss" --> EST["Complexity Estimator<br/>(Difficulty, Category, Modalities, Tools)"]

    EST --> PLAN["Dynamic Model / Tool Graph Planner<br/>(Normalized Capability / Latency / Cost + Offsets)"]
    PLAN -. "if needed" .-> RAG["BM25 RAG Retriever<br/>(Knowledge Base + Uploaded Docs)"]
    PLAN -. "if needed" .-> TOOLS["Deterministic & Web Tools<br/>(AST Math, Python/JSON Validator, Wiki/DDG)"]
    RAG --> EXEC["Primary Model Executor<br/>(Groq / Google Gemini / OpenAI)"]
    TOOLS --> EXEC
    PLAN --> EXEC

    EXEC --> CONF["Confidence Evaluator<br/>(Completeness, Hedging, Truncation, Tool/RAG Grounding)"]
    CONF -- "Score >= Threshold & Non-High-Risk" --> ES["Early Termination<br/>(Verifier Pruned)"]
    CONF -- "Score < Threshold or High-Risk" --> VER["Verifier / Escalation Model<br/>(Second Distinct Model + Budget Check)"]

    ES --> FB["Update Telemetry & Self-Optimizing Offsets"]
    VER --> FB
    FB --> OUT

    M -- "Plus Beta (Multi-Part)" --> DEC["Task Decomposer<br/>(Deterministic Clause Split / Fast LLM)"]
    DEC -- "Atomic Query" --> C0
    DEC -- "2-3 Sub-Tasks" --> PAR["Parallel Branch Execution (asyncio.gather)<br/>Small Tier + Medium/Large Tiers + Per-Branch Tools"]
    PAR --> SYNTH{"Needs Synthesis?"}
    SYNTH -- "No" --> ZHS["Zero-Hop Section Stitch"]
    SYNTH -- "Yes" --> LLM_S["Medium Synthesizer Model"]
    ZHS --> CONF_P["Aggregate Confidence & Telemetry"]
    LLM_S --> CONF_P
    CONF_P --> OUT
```

---

## How NeuroRoute Works

1. **Input Ingestion & Parsing ([`chat.py`](backend/app/api/chat.py), [`file_parser.py`](backend/app/tools/file_parser.py)):**
   Validates prompt length (`MAX_QUERY_CHARS=20000`) and upload size (`MAX_UPLOAD_BYTES=5MB`). Extracts text page-by-page from PDFs via `pypdf` (emitting a warning if a PDF is scanned/image-only with no selectable text), decodes UTF-8 code/text/CSV/JSON files, and preserves raw bytes + MIME metadata for images and audio.
2. **Prompt Cache Check ([`prompt_cache.py`](backend/app/inference_engine/prompt_cache.py)):**
   Hashes normalized queries (`SHA-256`) and computes token Jaccard + containment + character-trigram similarity (threshold `0.80`) with strict numeric-value and negation-polarity guards. Hits return immediately with `$0.00` compute cost; repeat hits bypass attachments, follow-up pronouns, and live `web_lookup` queries.
3. **Complexity Estimation ([`complexity_estimator.py`](backend/app/inference_engine/complexity_estimator.py), [`math_tool.py`](backend/app/tools/math_tool.py)):**
   Computes a bounded score `[0.05, 1.0]` and classifies requests into `easy`, `moderate`, or `high_risk` using word/character count, multi-part markers, uploaded modalities, KB/document cues, filtered math triggers (ignoring version/date/HTTP-range patterns), code keywords, high-stakes domain cues, and prior-turn context inheritance for short follow-ups.
4. **Graph Planning ([`graph_planner.py`](backend/app/inference_engine/graph_planner.py)):**
   Filters enabled models for modality (`vision`, `audio`), `context_window` fit, high-risk reasoning support, API key readiness, and tier capability floors (`55` easy / `72` moderate / `82` high-risk, relaxing capability floor only if zero models qualify). Checks projected cost against the user's `Budget per Query` (auto-running when covered, or prompting in chat when `Ask If Over Budget` is active). Builds `GraphNode` and `GraphEdge` definitions reflecting active vs. pruned paths.
5. **Parallel Execution in `NeuroRoute Plus` ([`decomposer.py`](backend/app/inference_engine/decomposer.py), [`plus_pipeline.py`](backend/app/inference_engine/plus_pipeline.py)):**
   If `mode=plus` is enabled and the prompt contains multiple deliverables, splits it deterministically (`AND`, `;`, numbered lists) or via a small LLM into up to 3 branches, prepares each branch's local RAG/tools upfront, runs model HTTP calls concurrently via `asyncio.gather(..., return_exceptions=True)`, and merges outputs.
6. **Context Compaction, RAG Confidence & Provider Execution ([`retriever.py`](backend/app/rag_engine/retriever.py), [`providers/`](backend/app/providers/)):**
   Compacts older chat turns (`format_history_context`) while keeping the latest 4 turns verbatim, scores BM25 RAG retrieval confidence (`high`/`low`/`none`) with anti-hallucination abstention prompts, streams SSE chunks from Groq/OpenAI, sends multimodal REST payloads to Google Gemini, and fails over automatically on retryable HTTP `429`/`5xx` errors.
7. **Confidence Evaluation, Escalation & Quality Gate ([`confidence_checker.py`](backend/app/inference_engine/confidence_checker.py), [`meta_cache.py`](backend/app/database/meta_cache.py)):**
   Checks output quality objectively (including honest RAG abstentions), escalates if confidence is below threshold or high-risk verification is active with budget headroom, and updates `adaptive_score_offset` with automatic quality-gate rollback if escalation rates spike.
8. **Persistence & Streaming ([`chat.py`](backend/app/api/chat.py)):**
   Emits live `stage`, `token`, `token_reset`, and `complete` SSE events and persists sessions, messages, telemetry, and `route_trace` JSON to PostgreSQL or SQLite.

---

## Dynamic Routing and Decision-Making

NeuroRoute uses explicit deterministic rules and normalized mathematical scoring rather than opaque single-string LLM prompting:

### Difficulty-Aware Weights & Capability Floors

| Difficulty | Score / Triggers | Capability Floor | Primary Max Tokens | USD Budget Cap | Stopping Rule |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **`easy`** | Score `< 0.35`, no RAG/vision/audio/code | `55` | `256` | `$0.002` | `early_stop_if_confident` |
| **`moderate`** | Score `0.35–0.67` or RAG / vision / audio / code / web tool | `72` | `640` | `$0.008` | `escalate_if_confidence_below_threshold` |
| **`high_risk`** | Score `>= 0.68` or `>= 2` high-stakes cues | `82` (`supports_reasoning=True`) | `420` (verifier: `560`) | `$0.020` | `verify_and_escalate_on_uncertainty` |

*Default policy weights (`ScoringPolicy`):*
- **Balanced (Default):** `40%` capability, `30%` latency, `30%` cost (`confidence_threshold = 0.75`).
- Under `balanced` policy, `easy` prompts automatically shift effective weights to `15%` capability / `45%` latency / `40%` cost so fast small models win, while `high_risk` shifts effective weights to `65%` capability / `20%` latency / `15%` cost.
- Three additional presets (`quality` `75/15/10`, `speed` `25/60/15`, `cost` `25/15/60`) are seeded and customizable via `/settings`.

### Normalization Formula

For every eligible candidate model $m$:
- **Effective Capability:** $\text{cap}(m) = \text{clamp}(\text{capability\_score}_m + \text{adaptive\_score\_offset}_m, 10, 100)$
- **Standard Comparison Cost:** $\text{cost}(m) = (1000 \cdot \text{in\_price} + 500 \cdot \text{out\_price}) / 10^6$
- **Min-Max Normalization:** Higher capability normalized to $[0, 1]$, while lower `typical_ttft_ms` and lower standard cost normalize closer to `1.0` (with zero-division protection defaulting uniform values to `1.0`).

### Tool & Retrieval Activation

- **`BM25 RAG` (`rag_engine/retriever.py`):** Activated if document files are attached in-chat or if a Knowledge Base document exists and the prompt matches KB cues (`policy`, `sla`, `refund`, `pricing`, `neuroroute`, `specification`, `pdf`, `document`, `cite`, etc.).
- **`math_solver` (`tools/math_tool.py`):** Safely evaluates arithmetic, percentages (`X% of Y`), and math functions via Python's `ast.parse` (`eval` is never called).
- **`code_validator` (`tools/code_tool.py`):** Runs `ast.parse` on Python snippets and `json.loads` on JSON payloads without executing untrusted code.
- **`web_lookup` (`tools/web_tool.py`):** Queries Wikipedia OpenSearch + REST Summary with DuckDuckGo Instant Answer fallback when factual/lookup cues (`wikipedia`, `look up`, `who invented`, `population of`, etc.) appear without RAG/code triggers.

---

## Confidence Evaluation and Escalation

`evaluate_confidence()` computes an objective score in `[0.05, 0.99]` from a tier-calibrated baseline (`0.77` small, `0.80` medium, `0.84` large):

| Signal Checked | Adjustment | Condition |
| :--- | :--- | :--- |
| Empty response | Immediate `0.0`, escalate | Empty text returned |
| Short answer on `moderate` / `high_risk` | `-0.20` | `< 18` words |
| Direct answer on `easy` | `+0.05` | `>= 2` words |
| Hedging / uncertainty phrases | `-0.20` to `-0.35` | Detects phrases like `"i am not sure"`, `"cannot verify"`, `"as an ai"` |
| Token truncation | `-0.18` | `finish_reason` contains `length` or `max_tokens` |
| Deterministic math agreement | `+0.10` or `-0.25` | Matches or disagrees with `math_solver` output |
| Validated code symbol reference | `+0.06` | Mentions symbols extracted by `code_validator` |
| RAG overlap | `+0.08` or `-0.16` (`-0.14` if 0 chunks) | Content-token overlap `>= 20%` vs `< 20%` against retrieved chunks |
| Live web lookup grounding | `+0.05` | At least 2 content tokens shared with `web_lookup` summary |
| Second-model verification confirmation | `+0.08` | Verified without hedges or truncation (`is_verified=True`) |
| Unverified small tier on `high_risk` | `-0.14` | Guardrail against under-resourced high-risk generation |

**Escalation & Self-Optimization Rules:**
- **Early Stop:** If `confidence >= threshold` (`0.75`) and `difficulty != "high_risk"`, the verifier node is pruned (`early_stopped=True`) and `adaptive_score_offset` increases by `+0.15`.
- **Automatic Escalation:** If `confidence < threshold` or `verify_with_second_model=True` and USD budget remains, NeuroRoute selects the highest-scoring configured verifier (`capability_score >= 85` prioritized by lowest `typical_ttft_ms`), sends the initial draft + RAG/tool context for review, and nudges the primary model's `adaptive_score_offset` down by `-0.30` on low-confidence escalations.
- **Explicit User Feedback:** Clicking `👍` or `👎` adjusts the routed model's `adaptive_score_offset` by `+1.5` or `-2.0` (clamped to `[-10.0, +10.0]`).

---

## Fixed Pipeline vs Adaptive Pipeline

Implemented side-by-side in [`backend/app/benchmark_engine/runner.py`](backend/app/benchmark_engine/runner.py):

| Aspect | Fixed Heavy Pipeline (`fixed_heavy`) | NeuroRoute Adaptive Pipeline (`adaptive_neuroroute`) |
| :--- | :--- | :--- |
| **Execution Graph** | Static 5-step chain on every query | Dynamic per-query DAG (`Prompt Cache` + conditional nodes) |
| **RAG Retrieval** | Always runs BM25 retrieval (`top_k=4`) | Runs only when document/KB cues apply |
| **Tools** | Always checks math + code validators | Runs only triggered tools |
| **Primary Model** | Always runs highest-capability model (`GPT-OSS 120B`, `1536` max tokens) | Routes `easy` → `small`, `moderate` → `medium`, `high_risk` → `large` |
| **Second-Model Verification** | Always runs verifier (`Gemini 3.5 Flash`, `1536` max tokens) | Runs only on `high_risk` or `confidence < threshold` |
| **Early Termination** | Never early-stops | Early-stops when confident (`early_stop_rate`) |

---

## Benchmark Methodology and Results

### Methodology

- **Dataset (`BENCHMARK_CASES` in [`dataset.py`](backend/app/benchmark_engine/dataset.py)):** 6 standardized prompts spanning `easy` (`easy-capital`, `easy-math`), `moderate` (`mod-rag-sla`, `mod-code-json`), and `high_risk` (`high-security-arch`, `high-comparison`).
- **Evaluation Conditions:** Both pipelines executed sequentially against the exact same 6 queries on an isolated in-memory database seeded via `seed_initial_data()`, with the prompt cache cleared beforehand (`get_prompt_cache().clear_all(db)`) so **every adaptive query hit live provider APIs** (`0` cache hits).
- **Pass Criteria (`_passes_case`):** Case-insensitive presence of required expected keywords in the final response (an automated heuristic proxy; does not replace human rubric grading).
- **Cost & Latency Measurement Conditions:** Latency (`ms`) is wall-clock/component execution time per suite case; API tokens are captured from Groq SSE `usage` and Gemini `usageMetadata`; USD cost is **calculated** from those API token counts multiplied by the per-1M token prices seeded in [`seed.py`](backend/app/database/seed.py).
- **Modes Supported:** `live` (calls real configured provider APIs) and `simulated_offline` (transparent offline deterministic simulator for no-key testing).

### Measured Live Benchmark Summary (Single Uncached 6-Case Run, `mode="live"`)

| Metric | Fixed Heavy Pipeline | NeuroRoute Adaptive | Observed Difference |
| :--- | :--- | :--- | :--- |
| **Average Total Latency** | `9,076.2 ms` | `1,428.5 ms` | **`-84.3%`** |
| **Average Tokens / Query** | `1,782.5` | `748.3` | **`-58.0%`** |
| **Total Suite Cost (Calculated USD)** | `$0.011451` | `$0.002663` | **`-76.7%`** |
| **Task Pass Rate (`expected_keywords`)** | `66.7%` (`4 / 6`) | `100.0%` (`6 / 6`) | **`+33.3 pp`** |
| **Escalation Rate** | `0.0%` *(always runs fixed 2nd pass)* | `33.3%` (`2 / 6`) | Conditional |
| **Early Stop Rate** | `0.0%` | `66.7%` (`4 / 6`) | Conditional |

*(Note: Individual `suite` TTFT is not stored as a separate column in `BenchmarkResult`; TTFT is measured and persisted per chat turn in `RouteTrace.ttft_ms`. Also note that `Fixed Heavy` failed the automated keyword check on `high-security-arch` and `high-comparison` due to exceeding/missing specific keyword phrasing under the 2-stage prompt, and multi-run statistical variance has not yet been measured.)*

### Per-Case Measured Live Breakdown

| Case ID | Difficulty | Fixed Heavy Model(s) | Fixed Latency | Fixed Tokens | Adaptive Model(s) | Components Executed | Escalated | Adaptive Latency | Adaptive Tokens | Adaptive Cost (USD) | Adaptive Conf |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `easy-capital` | `easy` | `GPT-OSS 120B -> Gemini 3.5 Flash` | `2,855 ms` | `140` | `ALLaM 2 7B` | `3` | No | `764 ms` | `103` | `$0.000006` | `0.82` |
| `easy-math` | `easy` | `GPT-OSS 120B -> Gemini 3.5 Flash` | `5,191 ms` | `385` | `ALLaM 2 7B` | `4` | No | `1,635 ms` | `206` | `$0.000013` | `0.92` |
| `mod-rag-sla` | `moderate` | `GPT-OSS 120B -> Gemini 3.5 Flash` | `6,855 ms` | `681` | `Qwen 3.8 27B` | `4` | No | `242 ms` | `303` | `$0.000102` | `0.88` |
| `mod-code-json` | `moderate` | `GPT-OSS 120B -> Gemini 3.5 Flash` | `10,639 ms` | `1,382` | `Qwen 3.8 27B` | `5` | No | `1,121 ms` | `635` | `$0.000274` | `0.94` |
| `high-security-arch` | `high_risk` | `GPT-OSS 120B -> Gemini 3.5 Flash` | `15,323 ms` | `4,246` | `Qwen 3.8 27B` *(from `GPT-OSS 120B`)* | `4` | **Yes** | `2,289 ms` | `1,588` | `$0.001113` | `0.88` |
| `high-comparison` | `high_risk` | `GPT-OSS 120B -> Gemini 3.5 Flash` | `13,594 ms` | `3,861` | `Qwen 3.8 27B` *(from `GPT-OSS 120B`)* | `4` | **Yes** | `2,520 ms` | `1,655` | `$0.001156` | `0.88` |

*(For offline reference without API keys, `requested_mode="simulated_offline"` also measured `2,896.0 ms -> 1,712.8 ms` (`-40.9%` latency) and `$0.003807 -> $0.002100` (`-44.8%` cost) across the same 6 synthetic cases.)*

### Measured Cold (No Cache) vs. Cache-Hit Latency (6 Random Prompts)

| Prompt State | No Cache (`TTFT` / `Pipeline` / `Wall`) | Cache Hit (`TTFT` / `Pipeline` / `Wall`) | Stage Highlights |
| :--- | :--- | :--- | :--- |
| **Easy** | `134 ms` / `1,954 ms` / `3,195 ms` | `1 ms` / `1 ms` / `2,298 ms` | `ALLaM 2 7B`: `173 ms`, Estimator: `1 ms` |
| **Coding** | `131 ms` / `1,971 ms` / `3,673 ms` | `1 ms` / `1 ms` / `2,265 ms` | `Qwen 3.8 27B`: `257 ms`, Estimator: `1 ms` |
| **Math** | `116 ms` / `2,628 ms` / `5,254 ms` | `1 ms` / `1 ms` / `2,527 ms` | `Math Solver`: `1 ms`, `Qwen`: `236 ms` |
| **RAG** | `127 ms` / `2,286 ms` / `3,539 ms` | `1 ms` / `1 ms` / `2,109 ms` | `BM25 RAG`: `1 ms` (in-memory KB cache), `Qwen`: `229 ms` |
| **High-Risk** | `88 ms` / `2,922 ms` / `4,167 ms` | `1 ms` / `1 ms` / `2,307 ms` | `ALLaM` (`267 ms`) → `Qwen` (`890 ms`) |
| **Plus Parallel** | `95 ms` / `2,107 ms` / `3,703 ms` | `1 ms` / `1 ms` / `2,343 ms` | Decomposer: `1 ms`, `ALLaM` (`155 ms`) + `Qwen` (`982 ms`) |

---

## Real Execution Example

### Live Observed Trace: RAG Knowledge Query in UI (`http://localhost:5173`)

- **User Query:**
  > *"According to the Apex Cloud SLA policy documentation, what is the uptime target, P1 escalation SLA, and refund window?"*
- **Complexity Analysis:**
  `difficulty = "moderate"`, `score = 0.30` (upgraded to `moderate` via `requires_rag = True`), `query_category = "knowledge_qa"`, `reasons = ["Knowledge retrieval triggered (policy, sla, uptime)"]`.
- **Generated Execution Plan:**
  - **Selected Model:** `Qwen 3.8 27B` (`groq`, `medium` tier)
  - **RAG:** Enabled (`BM25 Retriever`)
  - **Tools:** Pruned (`[]`)
  - **Verifier (`GPT-OSS 120B`):** Planned conditionally only if confidence `< 0.75`
  - **Budget:** `640` max tokens, `$0.008` cap
- **Execution Timeline:**
  1. `Complexity Estimator`: `9 ms`
  2. `BM25 RAG Retriever`: Retrieved `1` matching chunk from `Sample_Company_Policy_and_SLA.md` (`12 ms`)
  3. `Primary Model (Qwen 3.8 27B)`: `1,116 ms`, `299` total tokens, `$0.000101`
  4. `Confidence Gate`: `0.88` (`+0.08` RAG grounding overlap; exceeded `0.75` threshold)
  5. `Termination Gate`: Early stopped (`GPT-OSS 120B` verifier pruned)
- **Final Output Summary:**
  Returned exact grounded values from `Sample_Company_Policy_and_SLA.md`: **99.9%** uptime target, **15 minutes** P1 escalation SLA, and **14 calendar days** refund window (under 10,000 API calls).
- **Recorded Metrics:** `Answered by Qwen 3.8 27B (groq • medium) • 1152 ms • $0.000101 • Conf 88% • Early Stopped`.

*(Design reference mockups for the Kinetic Clarity theme exist under `stitch_neuroroute_adaptive_engine/*/screen.png`; live runtime screenshots are not committed to the repository.)*

---

## Technology Stack

### Backend
- **Framework:** FastAPI (`>=0.115.0`), Uvicorn (`>=0.32.0`), Pydantic v2 & `pydantic-settings`
- **Database & ORM:** SQLAlchemy `2.0` (`>=2.0.36`), `psycopg[binary]` (`>=3.2.3`) for Supabase PostgreSQL, SQLite local fallback
- **HTTP & Parsing:** `httpx` (`>=0.28.0`) pooled async client & SSE consumer, `pypdf` (`>=5.0.0`), `python-multipart` (`>=0.0.34`), `numpy` (`>=2.0.0`)
- **Testing:** `pytest` (`>=8.3.0`)

### Frontend
- **UI & Routing:** React `18.3.1`, Vite `7.3`, React Router DOM `7.1.1`, Tailwind CSS `3.4.17`
- **Visualization & Markdown:** `@xyflow/react` `12.4.4` (DAG graph), `recharts` `2.15.0` (benchmark bar charts), `react-markdown` `10.1.0` + `remark-gfm` `4.0.1`, `lucide-react` `0.469.0`
- **Networking:** `axios` `1.7.9` + browser Fetch `ReadableStream` SSE client

---

## Project Structure

```text
NeuroRoute/
├── .env.example
├── README.md
├── backend/
│   ├── pytest.ini
│   ├── requirements.txt
│   ├── app/
│   │   ├── config.py
│   │   ├── main.py
│   │   ├── api/
│   │   │   ├── benchmarks.py          # GET/POST /api/benchmarks
│   │   │   ├── chat.py                # Sessions, /send, /stream (SSE), /feedback
│   │   │   ├── health.py              # GET /api/health
│   │   │   ├── knowledge.py           # List, upload PDF/text, delete RAG docs
│   │   │   └── settings.py            # Providers, models, policy, cache clear
│   │   ├── benchmark_engine/
│   │   │   ├── dataset.py             # 6 Easy/Moderate/High-Risk cases
│   │   │   └── runner.py              # Fixed Heavy vs Adaptive evaluator
│   │   ├── database/
│   │   │   ├── meta_cache.py          # Per-engine L1 cache for models/policies/KB status
│   │   │   ├── migrations.py          # Legacy migration script (retained, not active in session.py)
│   │   │   ├── models.py              # 9 ORM tables including ChatSession/Message/PromptCacheEntry
│   │   │   ├── seed.py                # 6 models, 4 policies, 2 built-in RAG sample docs
│   │   │   └── session.py             # Engine builder, additive column checks, health check
│   │   ├── inference_engine/
│   │   │   ├── complexity_estimator.py
│   │   │   ├── confidence_checker.py
│   │   │   ├── decomposer.py          # Heuristic & fast-LLM multi-part task splitter
│   │   │   ├── graph_planner.py       # Normalized scoring + 7 dynamic decisions
│   │   │   ├── pipeline.py            # Standard 6-stage adaptive orchestrator
│   │   │   ├── plus_pipeline.py       # NeuroRoute Plus parallel branch orchestrator
│   │   │   ├── prompt_cache.py        # L1/L2 exact & guarded semantic prompt cache
│   │   │   └── schemas.py             # Pydantic traces, graph nodes/edges, plans
│   │   ├── inference_pipeline/
│   │   │   └── rag_retriever.py       # Earlier TF-IDF/NumPy RAG prototype (superseded by rag_engine)
│   │   ├── providers/
│   │   │   ├── base.py                # Pooled httpx.AsyncClient, cost/token helpers
│   │   │   ├── gemini_executor.py     # Google Gemini REST multimodal adapter
│   │   │   ├── openai_compat_executor.py # Groq & OpenAI Chat Completions + SSE TTFT
│   │   │   └── registry.py
│   │   ├── rag_engine/
│   │   │   └── retriever.py           # Active BM25 retriever & overlapping chunker
│   │   └── tools/
│   │       ├── code_tool.py           # Python AST & JSON static validator
│   │       ├── file_parser.py         # pypdf, UTF-8 text/code, image/audio parser
│   │       ├── math_tool.py           # Safe AST mathematical evaluator
│   │       └── web_tool.py            # Wikipedia OpenSearch/REST + DuckDuckGo Instant fallback
│   └── tests/                         # 16 unit & API integration tests
└── frontend/
    ├── index.html
    ├── package.json
    ├── vite.config.js                 # Proxies /api -> http://127.0.0.1:8000
    ├── public/                        # logo.png, favicon.png
    └── src/
        ├── App.jsx
        ├── api/client.js
        ├── components/                # AppShell, Button, ComposerMenu, MarkdownContent, RouteDrawer, StatusBadge
        ├── context/ToastContext.jsx
        └── pages/                     # ChatPage, KnowledgePage, BenchmarkPage, SettingsPage
```

---

## Installation and Setup

### Prerequisites
- Python `3.11+` (verified on Python `3.14.3`)
- Node.js `18+` and npm

### 1. Clone and Configure Backend

```powershell
git clone https://github.com/prajwalnangare01/NeuroRoute.git
cd NeuroRoute\backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

### 2. Install Frontend Dependencies

```powershell
cd ..\frontend
npm install
```

---

## Environment Variables

Copy `.env.example` to `.env` in the repository root (`NeuroRoute/.env`). API keys remain strictly server-side:

| Variable | Default / Required | Purpose |
| :--- | :--- | :--- |
| `DATABASE_URL` | Empty (`neuroroute_local.db` SQLite fallback) | PostgreSQL / Supabase URI (`postgresql+psycopg://...`). Use IPv4 Session Pooler on IPv4-only Windows networks. |
| `GEMINI_API_KEY` | Optional (needed for Google models & vision/audio) | Google AI Studio API key |
| `GEMINI_FAST_MODEL` | `gemini-3.5-flash-lite` | Fast multimodal Google Gemini model ID |
| `GEMINI_STRONG_MODEL` | `gemini-3.5-flash` | Strong multimodal Google Gemini model ID |
| `GROQ_API_KEY` | Optional (needed for Groq low-latency tiers) | Groq Cloud API key |
| `GROQ_SMALL_MODEL` | `allam-2-7b` | Small fast-tier model on Groq |
| `GROQ_MEDIUM_MODEL` | `qwen/qwen3.8-27b` | Medium reasoning/coding model on Groq |
| `GROQ_LARGE_MODEL` | `openai/gpt-oss-120b` | Large reasoning/verifier model on Groq |
| `OPENAI_API_KEY` | Optional | Enables `GPT-4o mini` in the model pool |
| `OPENAI_MODEL` | `gpt-4o-mini` | OpenAI model ID |
| `PROVIDER_TIMEOUT_SECONDS` | `30.0` | HTTP request timeout per model call |
| `MAX_QUERY_CHARS` | `20000` | Maximum allowed prompt character length |
| `MAX_UPLOAD_BYTES` | `5242880` (`5 MB`) | Maximum upload size per file |
| `CONFIDENCE_ESCALATION_THRESHOLD` | `0.75` | Confidence threshold triggering escalation |
| `DEFAULT_EXECUTION_BUDGET_USD` | `0.02` | Maximum per-request USD execution budget cap |
| `CORS_ORIGINS` | `http://localhost:5173,http://127.0.0.1:5173` | Allowed frontend origins |

*(Frontend optional variable in `frontend/.env.example`: `VITE_API_BASE_URL`, left blank in local dev to use Vite's `/api` proxy.)*

---

## Running Locally

Start the backend API server:

```powershell
cd backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Start the frontend development server in a second terminal:

```powershell
cd frontend
npm run dev
```

Open **`http://localhost:5173`** in your browser.

### Running Tests & Production Build

```powershell
# Run backend unit & integration tests (22 tests)
cd backend
.\.venv\Scripts\python.exe -m pytest -v

# Verify frontend production bundle
cd frontend
npm run build
```

---

## API Endpoint Overview

| Method | Endpoint | Purpose |
| :--- | :--- | :--- |
| `GET` | `/api/health` | Returns DB backend status, connected providers, document count, enabled models, and cache count |
| `GET` / `POST` | `/api/chat/sessions` | List all conversation threads or create a new session |
| `GET` / `DELETE` | `/api/chat/sessions/{session_uid}` | Retrieve full session history with `route_trace` or delete thread |
| `POST` | `/api/chat/send` | Synchronous multipart chat inference (`query`, `mode=standard\|plus`, `priority`, `model_id`, `files`) |
| `POST` | `/api/chat/stream` | Server-Sent Events (`text/event-stream`) emitting live pipeline `stage`, `token`, `token_reset`, `approval_required`, and `complete` events |
| `GET` | `/api/impact` | Aggregated user usage savings, cache hit rate, and model-tier distribution |
| `GET` | `/api/knowledge` | List indexed Knowledge Base documents and chunk counts |
| `POST` | `/api/knowledge/upload` | Parse, chunk, and index `.pdf`, `.txt`, `.md`, `.csv`, `.json`, or code files; invalidates RAG prompt cache |
| `DELETE` | `/api/knowledge/{doc_uid}` | Delete a Knowledge Base document and its chunks |
| `GET` | `/api/benchmarks` | Fetch latest and recent `BenchmarkRun` summaries and per-case results |
| `POST` | `/api/benchmarks/run` | Run Fixed Heavy vs. Adaptive benchmark (`mode`: `auto`, `live`, or `simulated_offline`) |
| `GET` | `/api/settings` | List provider readiness, scoring policies, execution controls, and model pool telemetry/offsets (never returns secret keys) |
| `PATCH` | `/api/settings/models/{model_id}` | Enable or disable a model in the active pool |
| `PUT` | `/api/settings/controls` | Update per-query USD budget (`max_budget_per_query_usd`) and permission mode (`auto` \| `ask_expensive`) |
| `PUT` | `/api/settings/policy` | Update default capability/latency/cost weights and confidence threshold |
| `DELETE` | `/api/settings/cache` | Clear L1 and L2 prompt cache entries |

---

## Limitations and Future Improvements

- **Heuristic Planning vs. Learned Router Classifier:** Complexity estimation and task decomposition rely primarily on deterministic rules and a lightweight LLM splitter rather than a trained embedding/classifier router, which can occasionally misclassify edge prompts or tightly coupled comparisons.
- **Benchmark Grading Proxy & Single-Run Variance:** Automated benchmark pass rates rely on keyword inclusion checks (`_passes_case`), and the live measurements above reflect one full 6-case uncached run rather than multi-run mean/p95 statistics.
- **Parallel Edge Cases in `NeuroRoute Plus`:** Explicit sequential dependency phrasing (*"based on that"*, *"for that exact"*, *"then test it"*) is detected by [`decomposer.py`](backend/app/inference_engine/decomposer.py) to keep dependent steps on a single cohesive path, while implicit multi-step dependencies are reconciled in synthesis and multimodal attachments are filtered by media keywords per branch.
- **Google Gemini Non-Streaming TTFT:** Currently `OpenAICompatibleExecutor` streams SSE to measure true `TTFT`, whereas `GeminiExecutor` uses unary `generateContent` REST calls (meaning Gemini `TTFT` equals full completion time unless streaming is added).
- **Remote Database Latency:** When connected to a geographically distant PostgreSQL instance (e.g., Supabase `ap-southeast-2` from India), in-memory `meta_cache`, `prompt_cache`, `warm_kb_cache` (`1 ms` BM25 RAG), and batched single-commit turn persistence keep cold `/api/chat/send` wall times at `3.19–5.25 s` (`2.11–2.53 s` cache hit), while `/api/chat/stream` delivers tokens to the UI at `1–134 ms`.
- **Legacy Cleanup:** Two files from an earlier iteration ([`backend/app/database/migrations.py`](backend/app/database/migrations.py) and [`backend/app/inference_pipeline/rag_retriever.py`](backend/app/inference_pipeline/rag_retriever.py)) remain in the repository but are not imported by the active runtime.

---

## Third-Party Technologies, APIs, Models and Services

- **Model Providers & Models:**
  - **Groq Cloud API:** `allam-2-7b`, `qwen/qwen3.8-27b`, `openai/gpt-oss-120b`
  - **Google Gemini API:** `gemini-3.5-flash-lite`, `gemini-3.5-flash`
  - **OpenAI API (optional):** `gpt-4o-mini`
- **External APIs & Data Services:**
  - **Wikipedia OpenSearch & REST Summary API** (`en.wikipedia.org`) and **DuckDuckGo Instant Answer API** (`api.duckduckgo.com`) for optional `web_lookup` tool calls
  - **Supabase PostgreSQL** (via `psycopg`) for managed cloud persistence
- **Open-Source Libraries:** FastAPI, Uvicorn, Pydantic, SQLAlchemy, httpx, pypdf, NumPy, Pytest, React, Vite, Tailwind CSS, `@xyflow/react`, Recharts, `react-markdown`, `remark-gfm`, Lucide Icons, and Axios.

---

## Contributors and Acknowledgements

- **Author:** Prajwal Nangare ([`@prajwalnangare01`](https://github.com/prajwalnangare01))
- **Event:** Built for **SpectoV National Hackathon SNH'26 (`SNH-AI-02`)**
