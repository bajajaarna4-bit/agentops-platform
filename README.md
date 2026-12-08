# AgentOps — Multi-Tenant AI Agent Governance & Reliability Platform

AgentOps is a full-stack, multi-tenant AI agent governance, deterministic policy enforcement, anomaly detection, and Hybrid RAG investigation platform, paired with an accessible **AgentOps Wrapped** experience layer.

## Architecture & Directory Layout

```text
agentops/
├── contracts/
│   ├── schema.sql              # Multi-tenant PostgreSQL/Supabase schema (RLS + monthly partitions + pgvector)
│   ├── openapi.yaml            # OpenAPI 3.1 contract
│   ├── migrations/001_initial.sql
│   └── tests/rls_isolation_test.sql
├── backend/
│   ├── app/
│   │   ├── main.py             # FastAPI API (Policy Gateway, Events, Audit, Approvals, ML, RAG)
│   │   ├── policy_engine.py    # 100% deterministic synchronous rules (NO LLM / NO n8n)
│   │   ├── audit.py            # Append-only SHA-256 hash-chained audit_log + /v1/audit/verify
│   │   ├── auth.py             # JWT, hashed API keys, sliding-window rate limiter
│   │   ├── streams.py          # Valkey/Redis Streams + DLQ + Realtime WebSocket/Supabase broadcast
│   │   └── rag/                # Hybrid RAG (Vector + FTS + RRF) + 4-Store Memory + Write Gate + Eval Lab
│   └── tests/                  # Pytest suite (core policy/audit/hero + RAG tenant/safety)
├── data/
│   ├── generator.py            # Synthetic generator (up to 50 tenants, 500 agents, 1M tool_calls)
│   ├── adapters.py             # CERT, LANL, PaySim, Loghub, CIC-IDS2017, AgentDojo, ToolBench
│   ├── cleaner.py              # Deduplication, outlier clamping, Pydantic validation, quality report
│   ├── loader.py               # Fast PostgreSQL COPY bulk loader
│   └── LICENSE_MANIFEST.md
├── ml/
│   ├── anomaly_models.py       # Pure-NumPy Isolation Forest, Autoencoder, GRU sequence baseline
│   └── train_and_eval.py       # Strict tenant-split evaluation -> ml/evaluation_report.json
├── frontend/                   # Next.js (App Router) + TypeScript + Tailwind + Framer Motion + GSAP + R3F
├── docker-compose.yml          # Postgres (pgvector), Valkey, FastAPI backend, Stream worker, Frontend, Ollama
└── .env.example
```

## Quick Start

### 1. Docker Compose (Full Stack)
```bash
cp .env.example .env
docker compose up --build
```
- Frontend: `http://localhost:3000`
- FastAPI Backend & Docs: `http://localhost:8000/docs`

### 2. Local Development (Backend + Tests)
```bash
pip install -r backend/requirements.txt
python -m pytest backend/tests -v
uvicorn app.main:app --app-dir backend --reload --port 8000
```

### 3. Hero Scenario (End-to-End)
A procurement agent (`Procurement-Bot-01`) with a Rs 50,000 spend limit attempts a Rs 20 lakh (`2,000,000` INR) purchase:
```bash
curl -X POST http://localhost:8000/v1/demo/attack
```
- Deterministic policy `P-17` returns `REQUIRE_APPROVAL` with `"exceeds spend limit policy P-17 by 40x"`.
- Creates a `security_events` alert, an `approval_requests` item, and a SHA-256 hash-chained `audit_log` entry.
- Verify audit integrity:
```bash
curl http://localhost:8000/v1/audit/verify
```

### 4. Data Pipeline & ML Evaluation
```bash
# Generate dev sample (or --scale full for 50 tenants / 1M tool_calls)
python data/generator.py --scale dev --out data/generated

# Train & evaluate Isolation Forest, Autoencoder, and GRU baseline split by tenant_id
python ml/train_and_eval.py
```

### 5. Local Frontend
```bash
cd frontend
npm install
npm run dev
```
