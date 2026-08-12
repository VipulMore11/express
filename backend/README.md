# Rival — Backend API

FastAPI backend for the **Rival** 1v1 AI games platform.

## Quick Start

```bash
# 1. Create and activate a virtual environment
cd "e:/Google Xpress/backend"
python -m venv .venv
.venv\Scripts\activate          # Windows
# source .venv/bin/activate     # macOS/Linux

# 2. Install dependencies
pip install -r requirements.txt

# 3. Set up environment (SQLite used by default — zero setup)
copy .env.example .env          # Windows
# cp .env.example .env          # macOS/Linux

# 4. Run the dev server
uvicorn app.main:app --reload --port 8000
```

API docs open automatically at:
- **Swagger UI** → http://localhost:8000/docs
- **ReDoc**       → http://localhost:8000/redoc
- **OpenAPI JSON** → http://localhost:8000/openapi.json *(import into Postman or generate TypeScript client)*

---

## API Reference

All endpoints are under `/api/v1`. Authenticated with `Authorization: Bearer <token>`.

> **Dev auth**: With `FIREBASE_PROJECT_ID` unset, any Bearer value is accepted
> as the user ID — no credentials needed locally.

### Auth
| Method | Path | Description |
|---|---|---|
| `POST` | `/auth/verify` | Verify Firebase token, auto-create user on first login |
| `GET` | `/auth/me` | Get current user info |

### Matches
| Method | Path | Description |
|---|---|---|
| `POST` | `/matches` | Start a new match |
| `GET` | `/matches` | Paginated match history |
| `GET` | `/matches/{matchId}` | Live or completed match state |
| `POST` | `/matches/{matchId}/moves` | Submit player move → get AI response |
| `POST` | `/matches/{matchId}/forfeit` | Forfeit active match |

### Profile
| Method | Path | Description |
|---|---|---|
| `GET` | `/profile/me` | Full profile (Elo, streaks, stats) |
| `PATCH` | `/profile/me` | Update display name / avatar |
| `GET` | `/profile/{userId}` | Public profile |

### Rivals
| Method | Path | Description |
|---|---|---|
| `GET` | `/rivals/me` | Your AI Rival (personality, memory, level) |
| `GET` | `/rivals/{rivalId}` | Public rival profile |
| `POST` | `/rivals/me/trigger-mirror` | Activate Mirror Mode (requires ≥20 matches) |

### Leaderboard
| Method | Path | Description |
|---|---|---|
| `GET` | `/leaderboard` | Top players by Elo, current user highlighted |

### Coach
| Method | Path | Description |
|---|---|---|
| `GET` | `/coach/{matchId}` | Post-match coach summary (poll until `status=ready`) |

---

## Game Engine

Connect Four uses a **minimax + alpha-beta pruning** engine (`app/services/game/connect_four.py`).

**Difficulty is adaptive** via Elo-shadowing (`app/services/game/ai_engine.py`):

| Player Elo | Depth | Random move prob |
|---|---|---|
| < 800 | 1 | 40% |
| 800–1000 | 2 | 25% |
| 1000–1100 | 3 | 15% |
| 1100–1200 | 4 | 10% |
| 1200–1350 | 5 | 5% |
| 1350–1500 | 6 | 2% |
| ≥ 1500 | 7 | 0% |

---

## Running Tests

```bash
pytest tests/ -v
```

Tests use an in-memory SQLite database and the dev mock auth. No GCP credentials needed.

---

## Environment Variables

See `.env.example` for all available settings. Key ones:

| Variable | Default | Description |
|---|---|---|
| `DATABASE_URL` | `sqlite+aiosqlite:///./rival_dev.db` | DB connection string |
| `FIREBASE_PROJECT_ID` | *(empty)* | Leave empty for dev mock auth |
| `VERTEX_AI_PROJECT` | *(empty)* | Leave empty to use stub coach summaries |
| `ELO_SHADOW_MULTIPLIER` | `1.07` | AI targets player Elo × this value |
| `CONNECT_FOUR_MAX_DEPTH` | `7` | Minimax depth ceiling |

---

## Architecture Notes

- **No LLM in the move hot path** — minimax handles all game moves. LLM is async-only (coach summary).
- **Match state** is held in an in-memory dict (dev) abstracted behind `MatchStateStore` — swap one line to `aioredis` for prod.
- **Firebase auth** is stubbed in dev — the `auth_service.py` is a one-line swap to the Admin SDK.
- **DB**: SQLite for dev, swap `DATABASE_URL` to `postgresql+asyncpg://...` for Cloud SQL on GCP.
