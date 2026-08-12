# Technical Requirements Document (TRD)
## Project: **Rival** — 1v1 Games vs. AI Agents
Version 0.1 · Draft · August 2026 · Stack: React (frontend) + FastAPI (backend), 100% GCP

---

## 1. Architecture Overview

```
                         ┌─────────────────────┐
                         │   Cloud Load Balancer│
                         │  + Cloud Armor (WAF) │
                         └──────────┬───────────┘
                                    │
                     ┌──────────────┴──────────────┐
                     │        Cloud CDN             │
                     │  (static assets, game client) │
                     └──────────────┬───────────────┘
                                    │
                     ┌──────────────┴───────────────┐
                     │      Frontend (Cloud Run)      │
                     │  React/Vite SPA, served static │
                     └──────────────┬───────────────┘
                                    │ WebSocket / REST
                     ┌──────────────┴───────────────┐
                     │  API Gateway (FastAPI/Cloud Run)│
                     │  Auth, session, REST endpoints │
                     └──────────────┬───────────────┘
                                    │
        ┌───────────────────────────┼───────────────────────────┐
        │                           │                           │
┌───────┴────────┐        ┌─────────┴─────────┐        ┌────────┴────────┐
│ Match Service    │        │  AI Agent Service   │        │ Profile/Progression │
│ (FastAPI, WS,     │◄──────►│ (FastAPI, Cloud     │        │ Service (FastAPI,     │
│ Cloud Run)         │        │ Run/GKE)            │        │ Cloud Run)             │
│ Game state,       │        │ Move engine +       │        │ Elo, unlocks, coach   │
│ turn resolution   │        │ Vertex AI calls      │        │ history               │
└───────┬────────┘        └─────────┬─────────┘        └────────┬────────┘
        │                           │                           │
        └─────────────┬─────────────┴─────────────┬─────────────┘
                       │                           │
              ┌────────┴────────┐         ┌────────┴────────┐
              │ Memorystore Redis │         │ Firestore /       │
              │ (live game state,  │         │ Cloud SQL (Postgres)│
              │ session, matchmaking)│         │ users, matches, Elo │
              └────────┬────────┘         └────────┬────────┘
                       │                           │
              ┌────────┴────────────────────────────┴────────┐
              │              Pub/Sub (event bus)               │
              │  match.started, move.made, match.ended, etc.   │
              └────────┬────────────────────────────┬─────────┘
                       │                            │
              ┌────────┴────────┐         ┌─────────┴─────────┐
              │ Analytics pipeline │         │ Notification/Coach  │
              │ (Dataflow → BigQuery)│       │ worker (Cloud Run)   │
              └───────────────────┘         └────────────────────┘

     Cross-cutting: Cloud Monitoring, Cloud Logging, Cloud Trace, Error
     Reporting, Cloud Build (CI/CD), Terraform (IaC), Secret Manager, IAM
```

## 2. Core Service Breakdown

### 2.0 Stack Summary
- **Frontend**: React (+ Vite) SPA, TypeScript.
- **Backend**: **FastAPI** (Python) for every backend service — API Gateway, Match Service, AI Agent Service, Profile Service, and the async workers. One consistent framework across services simplifies shared code (Pydantic models for game state/events can be reused between services and even partially between the Move Engine and analytics schemas).
- **ASGI server**: Uvicorn (with Gunicorn as process manager) — runs natively in Cloud Run containers.
- **WebSockets**: FastAPI's native WebSocket support handles the real-time match protocol directly — no separate socket framework needed.
- **ORM/validation**: SQLModel or SQLAlchemy 2.0 + Pydantic for Postgres models; Pydantic schemas double as the WebSocket/REST message contracts, keeping client/server payloads type-safe end to end (paired with generated TypeScript types on the React side via `openapi-typescript` from FastAPI's auto-generated OpenAPI schema).
- **Task/async jobs**: FastAPI background tasks for lightweight async work; Cloud Run Jobs (triggered via Pub/Sub push or Cloud Scheduler) for the heavier AI Coach and Mirror Mode batch jobs.

### 2.1 Frontend
- **React + Vite** SPA, deployed as static assets via **Cloud Storage + Cloud CDN**, or served from **Cloud Run** if SSR is needed later.
- WebSocket client (native `WebSocket` API or a thin wrapper) for real-time match state; REST (via `fetch`/`axios`, typed against the FastAPI-generated OpenAPI schema) for auth/profile.
- Game rendering: Canvas/SVG for turn-based logic; keep engine deterministic and lightweight for V1.

### 2.2 API Gateway / Auth Service
- **FastAPI** service on **Cloud Run**.
- **Firebase Authentication** for identity (email + Google OAuth) — issues JWTs, verified in FastAPI via a dependency (`Depends`) that checks the Firebase Admin SDK.
- Rate limiting and WAF via **Cloud Armor** in front of the Load Balancer; FastAPI middleware for request-level throttling as a second layer.

### 2.3 Match Service (real-time core)
- **FastAPI** service on **Cloud Run**, using FastAPI's native `WebSocket` endpoints (or **GKE + Agones** if session-based game servers are needed at scale — Agones is purpose-built for stateful game server fleets and worth adopting once concurrent match volume grows beyond what stateless Cloud Run WS connections handle well).
- Holds authoritative game state per match in **Memorystore (Redis)** for low-latency reads/writes, via `redis-py`/`aioredis`; state is ephemeral and flushed to Postgres/Firestore on match end.
- Publishes match lifecycle events to **Pub/Sub** for downstream consumers (analytics, coach, notifications) via the `google-cloud-pubsub` Python client.
- **V1 recommendation**: start on Cloud Run WebSockets (simpler ops, fine at MVP scale) and only migrate hot-path match serving to GKE/Agones when concurrency demands it — don't over-engineer before there's traffic.

### 2.4 AI Agent Service — the core differentiator
Two distinct layers, kept separate for cost and latency reasons:

**a) Move Engine (fast, cheap, deterministic)**
- Rules-based / minimax / MCTS engine (depending on game) implemented in pure Python, running as a lightweight **FastAPI** service (Cloud Run, autoscaled) or in-process inside the Match Service for lowest latency — a plain importable module called directly from the WebSocket handler avoids an extra network hop for V1's simple board games.
- Difficulty tuning via search depth, randomized suboptimal-move injection, and **live Elo-shadowing**: a controller continuously adjusts engine strength to track ~1.05–1.10x the player's rolling Elo (computed from recent match outcomes).
- This is what actually plays the moves — sub-100ms latency requirement, no LLM in this hot path.

**b) Personality & Narrative Layer (LLM-backed, async)**
- **Vertex AI (Claude or Gemini models)** used for:
  - Rival "voice" — pre/post-match taunts and dialogue, generated in batches and cached per personality/context bucket (not per-request) to control cost.
  - **Post-match AI coach**: async job triggered on `match.ended` Pub/Sub event, summarizes the match log (move sequence + outcome) into a short, personality-flavored critique. Runs on a worker (Cloud Run job or Cloud Functions), result written to Firestore/Postgres and pushed to client via WebSocket or polled.
  - **Mirror Mode**: periodic batch job (Cloud Scheduler + Cloud Run job) that analyzes a user's last N matches and derives a "style profile" (opening preferences, error patterns, aggression score) used to bias the Move Engine's parameters to imitate the player — this is a parameter-tuning task, not a full model fine-tune, keeping it cheap and fast to ship.
- **Cost control is critical**: never call an LLM per-move. LLM usage is bounded to end-of-match and periodic batch jobs only.

### 2.5 Profile / Progression Service
- **FastAPI** service on **Cloud Run**, backed by **Cloud SQL (Postgres)** via SQLModel/SQLAlchemy for relational data: users, Elo history, match records, unlocks, Rival relationship state (level, memory flags, narrative beats triggered).
- Firestore is used instead/alongside for low-latency read paths like leaderboards if Postgres read load becomes a bottleneck (or use a Redis-backed leaderboard sorted set in Memorystore — recommended for leaderboard reads specifically).

### 2.6 Analytics Pipeline
- Match/move events flow through **Pub/Sub → Dataflow → BigQuery**.
- Powers retention dashboards, Elo distribution analysis, AI-difficulty calibration monitoring, and product metrics defined in the PRD (D7 retention, rematch rate, etc.).
- **Looker Studio** (free tier, GCP-native) dashboards on top of BigQuery for the team.

## 3. Data Model (high level)

- `users` (id, auth_id, display_name, created_at, elo, tier)
- `rivals` (id, user_id, personality_type, level, memory_state JSONB, style_profile JSONB)
- `matches` (id, user_id, rival_id, result, elo_delta, move_log JSONB, duration, started_at, ended_at)
- `moves` (match_id, seq, actor, move_data, timestamp) — or embedded as move_log JSONB in `matches` for V1 simplicity
- `coach_summaries` (match_id, summary_text, generated_at)
- `leaderboard` — derived/materialized, or Redis sorted set keyed by elo

## 4. Real-Time Protocol

- WebSocket connection per active match; JSON message protocol: `{type, matchId, payload, seq}`.
- Server is authoritative — client sends intended move, server validates against Move Engine, broadcasts resolved state.
- Reconnect handling: match state persists in Redis with a TTL grace window (e.g., 60s) so a dropped connection can resume rather than forfeit.
- Heartbeat/ping every 15s to detect dead connections and free AI compute early.

## 5. Monitoring & Observability (critical given "bring real users")

- **Cloud Monitoring**: custom dashboards for
  - Matchmaking latency (target < 2s, alert if p95 > 3s)
  - AI move latency (target < 800ms p95, alert if breached — this is the "does the game feel alive" metric)
  - WebSocket connection count / drop rate
  - Error rate per service (SLO: 99.5% success)
- **Cloud Logging**: structured JSON logs from all services, log-based metrics for match completion vs abandonment.
- **Cloud Trace**: distributed tracing across API Gateway → Match Service → AI Agent Service to catch latency regressions.
- **Error Reporting**: automatic aggregation of exceptions across Cloud Run services.
- **Uptime Checks**: on the public endpoint and WebSocket health endpoint.
- **Alerting**: Cloud Monitoring alert policies → Slack/PagerDuty (or email for early stage) on SLO breaches (latency, error rate, crash-free sessions).
- **BigQuery + Looker Studio**: product-level dashboards (retention, rematch rate, DAU) separate from infra dashboards — both are needed since "monitoring" here means both system health and product health.

## 6. Security & Compliance

- **Firebase Auth** for identity; no custom password storage.
- **Secret Manager** for all API keys (Vertex AI, third-party services) — never in code or env files committed to repo.
- **IAM**: least-privilege service accounts per Cloud Run service; no service uses a shared/broad-scope account.
- **Cloud Armor**: basic WAF rules + rate limiting to prevent abuse of the always-on matchmaking (bot farming, scripted play against AI for leaderboard gaming — add server-side move-timing/anomaly checks).
- Move validation always server-side — never trust client-submitted game state.

## 7. CI/CD & Infrastructure as Code

- **Terraform** for all GCP resource provisioning (Cloud Run services, Memorystore, Cloud SQL, Pub/Sub topics, IAM bindings) — keeps infra reproducible and reviewable.
- **Cloud Build** triggers on GitHub push:
  - Backend (FastAPI services): `ruff`/`black` lint → `pytest` → build container (slim Python base image) → deploy to Cloud Run.
  - Frontend (React): `eslint`/`prettier` → `vitest`/`jest` → `vite build` → deploy static bundle to Cloud Storage/CDN (or Cloud Run if SSR).
  - Staging deploy on push to `main`; manual promote to prod, or automatic on tag.
- Each FastAPI service ships with its auto-generated OpenAPI schema exported at build time so the frontend can regenerate typed API clients (`openapi-typescript`) as part of CI, keeping React and FastAPI contracts in sync automatically.
- Environments: `dev`, `staging`, `prod` — separate GCP projects recommended (cleaner IAM boundaries, easier cost tracking against free credits per project if applicable).

## 8. Scalability Plan

- Stateless services (API Gateway, Profile Service, Coach worker) scale horizontally on Cloud Run natively.
- Match Service is the constrained resource (stateful WebSocket + Redis-backed state) — monitor concurrent match count; plan migration path to GKE + Agones when Cloud Run WS concurrency limits are approached.
- Redis (Memorystore) sized for active match state only (ephemeral, small footprint per match); scale via Memorystore tier upgrade, not sharding, until well past MVP scale.
- BigQuery/Dataflow scale automatically — no action needed at MVP volume.

## 9. Cost Notes (using free credits)

- Cloud Run, Pub/Sub, BigQuery, Cloud Build all have generous always-free tiers — good fit for MVP.
- Biggest variable cost: **Vertex AI (LLM) calls** — mitigated by design (LLM only for async narrative/coach/mirror jobs, never per-move) and by caching repeated personality dialogue.
- Memorystore and Cloud SQL are the main fixed costs (no free tier) — start with smallest tier (Basic Memorystore, `db-f1-micro`/shared-core Cloud SQL) and scale up only when metrics justify it.
- Set **budget alerts** in GCP Billing from day one against the free-credit balance.

## 10. Build Sequencing (maps to PRD roadmap)

1. Terraform skeleton + GCP project setup + CI/CD pipeline
2. Move Engine (game logic, no LLM) + Match Service + WebSocket protocol
3. Auth + Profile Service + basic frontend loop (sign in → match → result)
4. Monitoring/alerting wired in from the start, not bolted on later
5. Elo-shadowing controller + leaderboard
6. AI Coach (async LLM layer) + Rival memory/narrative beats
7. Mirror Mode batch job
8. Load testing, security review, public launch
