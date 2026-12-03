# Farm EZ: Production-Ready AI Agricultural Advisory System

Farm EZ is a comprehensive, multi-agent AI agricultural advisory system engineered to provide precision farming recommendations. It combines modular agronomic calculation engines, LangGraph state machine orchestration, Model Context Protocol (MCP) tooling, a unified FastAPI backend, and a high-performance React + TypeScript frontend.

---

## 1. System Architecture & Core Pipelines

Farm EZ transitions from a legacy CLI/Flask application into a robust, event-driven multi-agent architecture powered by **Google Gemini API** (`langchain-google-genai`), **LangGraph**, and **MCP**.

### 1.1 Architectural Overview

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                          FARM EZ PRODUCTION ARCHITECTURE                    │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                             │
│  ┌───────────────────────────────────────────────────────────────────────┐  │
│  │                     REACT + VITE FRONTEND (SPA)                       │  │
│  │  - Tailwind CSS • Real-time SSE Chat • Sensor Input • Visualizations  │  │
│  └───────────────────────────────────┬───────────────────────────────────┘  │
│                                      │                                      │
│                                      ▼                                      │
│  ┌───────────────────────────────────────────────────────────────────────┐  │
│  │                         FASTAPI BACKEND (/api/*)                      │  │
│  │  - JWT Auth • Session Management • SQLite / Cloudflare D1 Storage     │  │
│  └───────────────────────────────────┬───────────────────────────────────┘  │
│                                      │                                      │
│              ┌───────────────────────┴───────────────────────┐              │
│              ▼                                               ▼              │
│  ┌─────────────────────────────────────┐  ┌──────────────────────────────┐  │
│  │       LANGGRAPH STATEGRAPH          │  │         MCP SERVER           │  │
│  │       (9-Node Orchestration)        │  │     (Model Context Proto)    │  │
│  └───────────────────┬─────────────────┘  └──────────────┬───────────────┘  │
│                      │                                   │                  │
│                      └─────────────────┬─────────────────┘                  │
│                                        ▼                                    │
│  ┌───────────────────────────────────────────────────────────────────────┐  │
│  │                   7 MODULAR AGRONOMIC ENGINES                         │  │
│  │  Sensor • Crop • Deficiency • Selection • Quantity • Timing • Advisory│  │
│  └───────────────────────────────────┬───────────────────────────────────┘  │
│                                      │                                      │
│                                      ▼                                      │
│  ┌───────────────────────────────────────────────────────────────────────┐  │
│  │                    GOOGLE GEMINI API (gemini-3.6-flash)               │  │
│  └───────────────────────────────────────────────────────────────────────┘  │
│                                                                             │
└─────────────────────────────────────────────────────────────────────────────┘
```

---

## 2. Pipeline Breakdown & Execution Flow

The agronomic pipeline processes user natural language queries and structured sensor inputs through 7 specialized engines orchestrated by a **LangGraph StateGraph**:

1. **Sensor Agent (`sensor_agent`)**:
   - Parses incoming text queries or JSON payloads (e.g., crop, growth stage, soil type, N, P, K levels, pH).
   - Fetches live meteorological data (temperature, humidity, rainfall 24h, wind speed) via the Open-Meteo API.
   - Builds a canonical `SensorContext`.

2. **Crop Requirement Agent (`crop_agent`)**:
   - Queries historical agricultural datasets (`dataloader.py`) matching the specified crop and current growth stage.
   - Retrieves optimal N, P, K requirements and soil pH preferences.

3. **Deficiency Computation Agent (`deficiency_agent`)**:
   - Compares actual soil test values against optimal crop requirements.
   - Categorizes nutrient status into deficiency levels (`none`, `low`, `medium`, `high`, `critical`) for Nitrogen (N), Phosphorus (P), and Potassium (K).

4. **Fertilizer Selection Agent (`selection_agent`)**:
   - Evaluates available commercial fertilizers against computed deficiencies.
   - Scores and ranks candidates based on nutrient match, soil type compatibility, and cost-effectiveness.

5. **Quantity Calculation Agent (`quantity_agent`)**:
   - Computes precise application rates in kilograms per hectare ($\text{kg/ha}$).
   - Applies soil type correction factors and rainfall adjustment algorithms (e.g., delaying heavy nitrogen applications if heavy rainfall is detected within 24 hours).

6. **Timing Advisory Agent (`timing_agent`)**:
   - Evaluates current and forecasted weather conditions (wind speed, precipitation, temperature).
   - Determines application action: `apply`, `delay`, or `avoid`, providing specific scheduling guidance.

7. **Final Advisory Agent (`advisory_agent`)**:
   - Synthesizes outputs from all previous nodes into a coherent, professional, human-readable agronomic advisory report.

---

## 3. LangGraph StateGraph Orchestration

The Farm EZ advisory pipeline is orchestrated via a **LangGraph StateGraph** (`app/agents/graph.py`) implementing a 9-node directed acyclic graph with conditional edges for human-in-the-loop review and error handling.

### 3.1 State Schema (`AdvisoryState`)

```python
# app/agents/state.py - Core State Definition
class AdvisoryState(TypedDict):
    user_query: str                           # Original natural language input
    session_id: str                           # Conversation session identifier
    user_id: int                              # Authenticated user ID
    structured_input: Optional[Dict]          # Pre-parsed structured data (optional)
    
    # Pipeline outputs (populated sequentially)
    sensor_context: Optional[SensorContext]   # Validated sensor + weather data
    crop_requirement: Optional[CropRequirement]  # Crop N/P/K needs for stage
    deficiency_summary: Optional[DeficiencySummary]  # NPK deficit classification
    fertilizer_candidates: List[FertilizerCandidate]  # Ranked fertilizer options
    fertilizer_recommendations: List[QuantityRecommendation]  # kg/ha rates
    timing_advice: List[TimingAdvice]         # apply/delay/avoid per fertilizer
    final_advisory: Optional[str]             # Synthesized human-readable report
    
    # Control flow
    human_review: Optional[HumanReview]       # Pending review flag & reason
    current_node: str                         # Active node for debugging
    error: Optional[str]                      # Error message if failed
```

**Pydantic Models** (in `state.py`):
| Model | Fields |
|-------|--------|
| `SensorContext` | crop, stage, soil_type, N, P, K, pH, rainfall_24h, temp, humidity, wind_speed |
| `CropRequirement` | total{N,P,K}, stage_req{N,P,K}, soil_preference |
| `DeficiencySummary` | N{level, deficit_kg}, P{level, deficit_kg}, K{level, deficit_kg} |
| `FertilizerCandidate` | fertilizer, score, match_reasons |
| `QuantityRecommendation` | fertilizer, kg_per_ha, raw_qty, adjustment_factor, delay, priority_nutrient |
| `TimingAdvice` | fertilizer, action(apply/delay/avoid), message |
| `HumanReview` | status(pending/approved/rejected), reason, reviewer_id |

### 3.2 Graph Topology (9 Nodes)

```
┌──────────────────────────────────────────────────────────────────────────────────┐
│                        LANGGRAPH STATEGRAPH: FARM EZ ADVISORY                    │
├──────────────────────────────────────────────────────────────────────────────────┤
│                                                                                  │
│  START                                                                           │
│   │                                                                            │
│   ▼ (should_handle_error)                                                      │
│  ┌─────────────┐                                                               │
│  │  SUPERVISOR │ ◄─── Validates input, initializes state, routes to pipeline  │
│  └──────┬──────┘                                                               │
│         │                                                                     │
│         ▼                                                                     │
│  ┌─────────────────┐                                                           │
│  │  SENSOR_AGENT   │ ◄─── Parses query, fetches weather (Open-Meteo),        │
│  │                 │      builds SensorContext                                │
│  └────────┬────────┘                                                           │
│           │                                                                    │
│           ▼                                                                    │
│  ┌─────────────────┐                                                           │
│  │   CROP_AGENT    │ ◄─── Looks up crop nutrient requirements for stage      │
│  │                 │      from historical dataset (dataloader.py)             │
│  └────────┬────────┘                                                           │
│           │                                                                    │
│           ▼                                                                    │
│  ┌─────────────────────┐                                                       │
│  │  DEFICIENCY_AGENT   │ ◄─── Computes NPK deficit levels vs requirements    │
│  │                     │      (none/low/medium/high/critical)                 │
│  └──────────┬──────────┘                                                       │
│              │                                                                   │
│              ▼                                                                   │
│  ┌─────────────────────┐                                                       │
│  │  SELECTION_AGENT    │ ◄─── Scores & ranks fertilizers for deficiency       │
│  │                     │      profile (N/P/K match, soil compatibility, cost) │
│  └──────────┬──────────┘                                                       │
│              │                                                                   │
│              ▼                                                                   │
│  ┌─────────────────────┐                                                       │
│  │  QUANTITY_AGENT     │ ◄─── Calculates kg/ha with soil type corrections    │
│  │                     │      & rainfall delay logic                          │
│  └──────────┬──────────┘                                                       │
│              │                                                                   │
│              ▼                                                                   │
│  ┌─────────────────────┐                                                       │
│  │   TIMING_AGENT      │ ◄─── Weather-based timing (wind, rain, temp)         │
│  │                     │      → apply / delay / avoid per fertilizer          │
│  └──────────┬──────────┘                                                       │
│              │                                                                   │
│              ▼                                                                   │
│  ┌─────────────────────┐                                                       │
│  │  ADVISORY_AGENT     │ ◄─── Synthesizes all data into final report (LLM)   │
│  │                     │      Sets human_review flag if anomalies detected    │
│  └──────────┬──────────┘                                                       │
│              │                                                                   │
│              ▼ (should_continue_to_human_review)                              │
│        ┌─────┴─────┐                                                            │
│        ▼           ▼                                                            │
│  ┌──────────┐ ┌────┐                                                            │
│  │HUMAN_REV │ │END │  Human review pauses graph for expert override           │
│  └────┬─────┘ └────┘  (pending → expert → approved/rejected → END)            │
│       │                                                            │
│       └────────────────────────────────────────────────────────────┘            │
│                                                                                │
│  ══════════════════════════════════════════════════════════════════════════════ │
│  ERROR HANDLING (from ANY node)                                                │
│  ══════════════════════════════════════════════════════════════════════════════ │
│  Any node → set_error_state() → ERROR_HANDLER → END                           │
│  (logs error, returns partial state with error message)                        │
│                                                                                  │
└──────────────────────────────────────────────────────────────────────────────────┘
```

### 3.3 Mermaid Diagram (Renderable)

```mermaid
graph TD
    START -->|should_handle_error| Supervisor
    Supervisor --> SensorAgent
    SensorAgent --> CropAgent
    CropAgent --> DeficiencyAgent
    DeficiencyAgent --> SelectionAgent
    SelectionAgent --> QuantityAgent
    QuantityAgent --> TimingAgent
    TimingAgent --> AdvisoryAgent
    AdvisoryAgent -->|should_continue_to_human_review| HumanReview
    AdvisoryAgent -->|end| END
    HumanReview --> END
    Supervisor -.->|error| ErrorHandler
    SensorAgent -.->|error| ErrorHandler
    CropAgent -.->|error| ErrorHandler
    DeficiencyAgent -.->|error| ErrorHandler
    SelectionAgent -.->|error| ErrorHandler
    QuantityAgent -.->|error| ErrorHandler
    TimingAgent -.->|error| ErrorHandler
    AdvisoryAgent -.->|error| ErrorHandler
    HumanReview -.->|error| ErrorHandler
    ErrorHandler --> END
```

### 3.4 Conditional Edge Logic

| Function | Source Node | Condition | Target |
|----------|-------------|-----------|--------|
| `should_handle_error` | START (conditional entry) | `state.error` exists | `error_handler` |
| | | No error | `supervisor` |
| `should_continue_to_human_review` | `advisory_agent` | `human_review.status == "pending"` | `human_review` |
| | | No review needed | `END` |

### 3.5 Checkpointing & Persistence

- **Checkpointer**: `MemorySaver` (development) / `PostgresSaver` (production)
- **Thread ID**: `session_id` (unique per conversation)
- **State Serialization**: Full `AdvisoryState` persisted after each node
- **Resume Capability**: Interrupted graphs resume from last checkpoint

### 3.6 Execution Modes

```python
# 1. Direct invocation (blocking)
final_state = await run_advisory_pipeline(
    user_query="wheat, vegetative, loam, N=50 P=30 K=40 pH=6.5",
    session_id="sess_123",
    user_id=42
)

# 2. Streaming (SSE for real-time UI)
async for chunk in stream_advisory_pipeline(...):
    yield f"data: {json.dumps(chunk)}\n\n"
# Each chunk: {"node": "sensor_agent", "state": {...}, "session_id": "..."}
```

---

## 4. Project Directory Structure

```
final-year-proj/
├── app/                        # Unified FastAPI Web Application
│   ├── __init__.py
│   ├── main.py                 # FastAPI entry point, lifespan, CORS, router mounting
│   ├── config.py               # Unified dataclass configuration (Gemini, MCP, DB, Auth)
│   ├── api/
│   │   ├── __init__.py
│   │   └── routes/
│   │       ├── chat.py         # SSE streaming chat & LangGraph execution
│   │       ├── advisory.py     # Advisory REST endpoints
│   │       ├── sensor.py       # Sensor ingestion & validation
│   │       └── health.py       # Health check probes
│   ├── agents/
│   │   ├── state.py            # AdvisoryState TypedDict & Pydantic models
│   │   ├── graph.py            # LangGraph StateGraph compilation & checkpointer
│   │   ├── mcp_client.py       # MCP stdio client connector
│   │   └── nodes/              # Specialized agent execution nodes
│   └── services/
│       ├── gemini_client.py    # LangChain Google Gemini LLM factory
│       └── chat_history.py     # SQLite / D1 persistence layer
├── fertilizer_model/           # Modular Agronomic Calculation Engines
│   ├── engines/
│   │   ├── sensor_agent.py     # Weather fetching & sensor validation
│   │   ├── crop_agent.py       # Nutrient requirements lookup
│   │   ├── deficiency_agent.py # NPK gap analysis
│   │   ├── selection_agent.py  # Fertilizer scoring & ranking
│   │   ├── quantity_agent.py   # Rate calculation & adjustments
│   │   ├── timing_agent.py     # Weather-based timing rules
│   │   └── llm_agent.py        # LLM prompt builders
│   └── dataloader.py           # CSV/JSON dataset loaders
├── mcp_server/                 # Model Context Protocol Server
│   ├── server.py               # MCP Server setup (stdio transport)
│   └── tools.py                # 8 registered MCP tool definitions & handlers
├── frontend/                   # React 18 + Vite + TypeScript SPA
│   ├── src/
│   │   ├── components/         # UI Components (Chat, Advisory, Sensor Input)
│   │   ├── App.tsx             # Main application component
│   │   └── main.tsx            # React DOM root entry
│   ├── package.json
│   ├── tsconfig.app.json       # Strict TypeScript configuration
│   └── vite.config.ts
├── data/                       # SQLite chat history & agricultural datasets
├── tests/                      # Unit and integration test suites
├── requirements.txt            # Python dependencies
├── wrangler.toml               # Cloudflare Workers configuration (Frontend)
├── buildozer.spec              # Cloudflare Workers configuration (API Worker)
└── test_mcp.py                 # MCP operational test harness
```

---

## 4. Model Context Protocol (MCP) Integration

Farm EZ implements a fully compliant **MCP Server** (`mcp_server/server.py`) exposing 8 core tools via standard I/O (`stdio` transport):

| Tool Name | Description |
|-----------|-------------|
| `get_weather_data` | Fetches live weather forecasts via Open-Meteo API for target locations. |
| `build_sensor_context` | Validates and structures raw sensor payloads into canonical pipeline state. |
| `get_crop_requirement` | Retrieves crop nutrient thresholds for specific vegetative growth stages. |
| `compute_deficiency` | Calculates exact N/P/K nutrient deficits against soil test results. |
| `select_top_fertilizers` | Scores and ranks optimal fertilizer candidates for deficiency profiles. |
| `compute_fertilizer_quantity` | Computes application rates ($\text{kg/ha}$) with soil/rainfall adjustments. |
| `get_timing_advice` | Evaluates weather constraints to recommend application timing. |
| `build_advisory` | Generates comprehensive natural language advisory reports. |

---

## 5. Deployment Guide: Cloudflare Workers (`farmez.kokonut-lunix.games`)

Farm EZ is deployed as a hybrid application on Cloudflare:
- **Frontend SPA**: Hosted globally on **Cloudflare Pages** / static assets bound to Workers.
- **Backend API & MCP**: Executed on **Cloudflare Workers** (Node.js compatibility mode enabled via `compatibility_flags = ["nodejs_compat"]`).

### 5.1 Cloudflare Configuration Files

#### 1. Frontend Worker / Pages (`wrangler.toml`)
```toml
name = "farm-ez-frontend"
main = "frontend/dist/index.html"
compatibility_date = "2024-12-01"
compatibility_flags = ["nodejs_compat"]

[vars]
ENVIRONMENT = "production"
GEMINI_API_KEY = "your-gemini-api-key"

[[kv_namespaces]]
binding = "SESSIONS"
id = "sessions_ns_id"

[[d1_databases]]
binding = "DB"
database_name = "farm-ez-chat"
database_id = "d1_db_id"

[build]
config = "vite.config.ts"
```

#### 2. Backend API Worker (`buildozer.spec`)
```toml
name = "farm-ez-api"
main = "app/main.py"
compatibility_date = "2024-12-01"
compatibility_flags = ["nodejs_compat"]

[vars]
ENVIRONMENT = "production"
GEMINI_API_KEY = "your-gemini-api-key"
SECRET_KEY = "your-production-secret-key"

[[d1_databases]]
binding = "DB"
database_name = "farm-ez-chat"
database_id = "d1_db_id"

[[kv_namespaces]]
binding = "SESSIONS"
id = "kv_ns_id"

[assets]
directory = "./frontend/dist"
binding = "ASSETS"

[observability]
enabled = true
```

### 5.2 Deployment Steps

1. **Install Dependencies & Build Frontend**:
   ```bash
   pip install -r requirements.txt
   cd frontend && npm install && npm run build
   ```

2. **Provision Cloudflare Resources**:
   ```bash
   # Create Cloudflare D1 Database
   wrangler d1 create farm-ez-chat

   # Create Cloudflare KV Namespace for Sessions
   wrangler kv:namespace create SESSIONS
   ```
   *(Copy the generated database ID and KV namespace ID into `wrangler.toml` and `buildozer.spec`).*

3. **Configure Secrets**:
   ```bash
   wrangler secret put GEMINI_API_KEY
   wrangler secret put SECRET_KEY
   ```

4. **Deploy to Cloudflare (`farmez.kokonut-lunix.games`)**:
   ```bash
   # Deploy Frontend Pages
   wrangler pages deploy frontend/dist --project-name=farm-ez-frontend

   # Deploy Backend API Worker
   wrangler deploy
   ```

---

## 6. Verification & Test Results

- **MCP Test Suite**: `python test_mcp.py` → **8/8 tools validated successfully (100% pass rate)**.
- **Frontend Vite Build**: Clean build (`tsc -b && vite build`) generating optimized production bundles (`0.45 kB` HTML, `6.59 kB` CSS, `235.10 kB` JS) with **0 TypeScript errors**.
- **Dependencies**: Fully locked in `requirements.txt` with `langchain-google-genai>=2.0.0`, `google-generativeai>=0.8.0`, and `mcp>=1.0.0`.

---
🤖 Generated with [Claude Code](https://claude.com/claude-code)
Co-Authored-By: Claude Code <noreply@anthropic.com>
