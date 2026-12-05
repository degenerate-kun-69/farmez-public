# 20 Resume Bullets for Farm EZ Project

## Core Architecture & Design

1. **Designed a precision agriculture application** (Farm EZ) that transforms raw soil sensor data and weather conditions into actionable fertilizer advisories using a 7-engine modular pipeline, implementing domain-driven architecture to separate agronomic calculation logic from orchestration and API layers — enabling independent testing, swapping, and scaling of each engine without affecting the broader system.

2. **Architected a multi-agent LangGraph StateGraph orchestration** with 9 specialized nodes (Supervisor, Sensor, Crop, Deficiency, Selection, Quantity, Timing, Advisory, Human Review) and conditional edges for human-in-the-loop review and error handling, using TypedDict state schema with Pydantic validation — replacing a monolithic ReAct agent with a deterministic, auditable pipeline that persists checkpoints per conversation thread for resumable long-running advisory sessions.

3. **Engineered a unified FastAPI backend** consolidating legacy CLI (`main.py`) and Flask REST API (`app.py`) into a single production-grade web application with JWT authentication (access/refresh token rotation), SSE streaming for real-time LangGraph execution visibility, and SQLite/Cloudflare D1 chat history persistence — eliminating code duplication while adding enterprise-grade security and observability.

## LLM Integration & Migration

4. **Migrated LLM provider from local Ollama (gpt-oss:20b) to Google Gemini API** via `langchain-google-genai==3.1.0`, pinning versions to resolve transitive dependency conflicts with `langchain-core>=1.8.0` and `google-ai-generativelanguage` — reducing infrastructure costs by eliminating GPU-hosted model serving while gaining access to Gemini 3.6 Flash's 1M token context window and superior structured output capabilities for agricultural advisory generation.

5. **Implemented a configurable Gemini client factory** (`gemini_client.py`) with typed dataclass configuration supporting model selection (gemini-3.6-flash/pro), temperature control, and API key management via environment variables — enabling A/B testing of model variants and seamless switching between development and production endpoints without code changes.

## MCP (Model Context Protocol) Implementation

6. **Built a fully compliant MCP server** (`mcp_server/server.py`) using FastMCP 1.30.0 exposing 8 agricultural tools (weather fetching, sensor validation, crop requirements, deficiency computation, fertilizer selection, quantity calculation, timing advice, advisory generation) over stdio transport — allowing any MCP-compatible client (Claude Desktop, LangGraph agents, custom tools) to invoke domain-specific agronomic functions as first-class tools with schema validation.

7. **Developed comprehensive MCP test harness** (`test_mcp.py`) using `ClientSession`/`StdioServerParameters` that validates all 8 tools end-to-end with realistic agricultural inputs — achieving 100% pass rate and providing regression protection for protocol compliance and tool handler correctness across dependency updates.

## Frontend & Type Safety

8. **Built a React 18 + TypeScript + Vite SPA** with strict TypeScript configuration (`tsconfig.app.json` with `exactOptionalPropertyTypes`, `noUncheckedIndexedAccess`, `noImplicitReturns`) and Tailwind CSS — eliminating entire classes of runtime errors through compile-time type safety while achieving sub-100ms production builds (235 kB gzipped JS bundle).

9. **Implemented real-time SSE chat interface** consuming streaming LangGraph node updates (`{"node": "sensor_agent", "state": {...}}`) with progressive advisory rendering, sensor input forms with Zod validation, and responsive advisory display components — delivering CLI-to-web UX parity with superior interactivity and zero page reloads.

## Cloudflare Deployment & DevOps

10. **Configured hybrid Cloudflare deployment** with Workers (backend API + MCP) and Pages (React frontend) on custom subdomain `farmez.kokonut-lunix.games`, using `wrangler.toml` and `buildozer.spec` with `nodejs_compat` flag for Python Workers, D1 database binding for chat persistence, and KV namespace for session storage — achieving global edge distribution with zero cold-start overhead for static assets.

11. **Provisioned Cloudflare D1 database and KV namespaces** via `wrangler d1 create` and `wrangler kv:namespace create`, wiring generated IDs into Worker configurations with secret management via `wrangler secret put GEMINI_API_KEY` and `SECRET_KEY` — implementing infrastructure-as-code for reproducible, auditable production deployments.

12. **Established GitHub Actions CI pipeline** (`.github/workflows/ci.yml`) running on push/PR to main/master that installs Node 20, caches `npm` dependencies, and executes `npm run build` (TypeScript compilation + Vite production build) — providing automated quality gates preventing broken builds from reaching Cloudflare Pages deployment.

## Dependency & Security Hardening

13. **Resolved critical Python dependency conflicts** for serverless deployment by pinning `langchain-google-genai==3.1.0` (compatible with `langchain-core>=1.8.0`), removing explicit `google-generativeai` (transitive via langchain), and eliminating `pocketsphinx==5.0.4` (C/CMake build failure in Cloudflare's serverless environment) — enabling clean `pip install` in constrained Workers build containers.

14. **Secured secrets management** by verifying `.env` (containing `SECRET_KEY`, `MYSQL_PASSWORD`) and all `.env.*` variants are covered by `.gitignore` patterns confirmed via `git check-ignore` — ensuring zero credential leakage in git history while maintaining local development convenience.

15. **Cleaned repository history** by removing `.buildozer/` directory (containing embedded `.git` submodule from `python-for-android`) via `git rm -r --cached .buildozer` and adding to `.gitignore` — resolving Cloudflare build failure "error occurred while updating repository submodules" that blocked Worker deployment.

## Testing & Quality Assurance

16. **Validated end-to-end MCP operational readiness** with 8/8 tools passing integration tests against live fertilizer model engines — confirming weather API integration (Open-Meteo), NPK deficiency classification accuracy, fertilizer scoring algorithms, and advisory text generation all function correctly through the protocol layer.

17. **Verified frontend production build** locally (`tsc -b && vite build`) producing optimized assets (0.45 kB HTML, 6.59 kB CSS, 235.10 kB JS) with zero TypeScript errors and no ESLint/Oxlint warnings — guaranteeing Cloudflare Pages deployment will succeed without build-time surprises.

18. **Implemented checkpoint-based conversation persistence** using LangGraph `MemorySaver` (dev) / `PostgresSaver` (prod) with `thread_id = session_id` — enabling users to resume multi-turn advisory sessions across browser restarts and providing audit trail for agricultural decision traceability.

## Domain-Specific Engineering

19. **Integrated 7 modular agronomic engines** (`fertilizer_model/engines/`) as pure functions (sensor validation, crop requirement lookup, deficiency computation, fertilizer selection, quantity calculation, timing advice, LLM advisory generation) wrapped by both MCP tools and LangGraph nodes — maintaining single source of truth for domain logic while enabling dual access patterns (protocol tools for external agents, graph nodes for internal orchestration).

20. **Applied rainfall-adjusted fertilizer quantity algorithms** with soil-type correction factors and 24-hour precipitation delay logic in `quantity_agent.py`, plus weather-gated timing recommendations (apply/delay/avoid based on wind, humidity, temperature thresholds) in `timing_agent.py` — encoding real agronomic best practices that prevent nutrient runoff and optimize application efficacy for smallholder farmers.