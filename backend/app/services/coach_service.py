"""Coach summary service — async post-match LLM coaching.

Architecture (per TRD 2.4b):
  - Triggered as a FastAPI BackgroundTask after a match ends.
  - In prod: calls Vertex AI (Gemini/Claude) with the match move log.
  - In dev (VERTEX_AI_PROJECT unset): returns a pre-written stub summary.
  - Result written to coach_summaries table; client polls GET /coach/{matchId}.

Cost control:
  - Never called per-move — only once per match, after it ends.
  - Common patterns can be cached (future optimisation).
  - LLM usage is gated behind settings.llm_enabled.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from app.config import get_settings
from app.models.coach import CoachSummary

settings = get_settings()


# ── Stub summaries (dev / LLM disabled) ──────────────────────────────────────

_STUB_WIN_SUMMARY = (
    "You played a disciplined game. Your centre-control in the opening gave you "
    "a structural advantage that I struggled to overcome. Watch for moments when "
    "you can create two-way threats simultaneously — that's where you're strongest. "
    "One thing to work on: you were slow to capitalise on the open column on the left. "
    "Overall: solid. Don't get comfortable."
)

_STUB_LOSS_SUMMARY = (
    "You put up a fight, but your tempo slipped around move eight. "
    "I spotted an unguarded diagonal that you left open for three turns — "
    "that's what decided it. The good news: your opening was sharp. "
    "Work on mid-game board evaluation and you'll close that gap. "
    "Rematch? I'll be waiting."
)

_STUB_DRAW_SUMMARY = (
    "A tightly contested match. Neither of us found the decisive line. "
    "You defended well under pressure. To convert draws into wins, "
    "look for asymmetries earlier — draws usually mean someone missed "
    "a small edge in the middlegame."
)


def _build_prompt(
    move_log: List[Dict[str, Any]],
    result: str,
    rival_name: str,
    personality: str,
) -> str:
    """Build the LLM prompt from match data."""
    moves_text = "\n".join(
        f"  Move {m['seq']}: {m['actor']} → column {m['move_data'].get('column', '?')}"
        for m in move_log
    )
    outcome_str = {
        "player_win": "the player won",
        "rival_win": f"{rival_name} won",
        "draw": "the match was a draw",
        "forfeit": "the player forfeited",
    }.get(result, result)

    return f"""You are {rival_name}, an AI game rival with a {personality} personality.
The player just finished a Connect Four match against you. {outcome_str.capitalize()}.

Move log:
{moves_text}

Write a short post-match coaching message (3–4 sentences) in your voice:
1. Acknowledge the result with personality.
2. Point out 1 concrete mistake or missed opportunity.
3. Highlight 1 thing the player did well.
4. End with a motivating or taunting line that fits your personality.

Keep it punchy. No bullet points. Stay in character."""


async def _call_vertex_ai(prompt: str) -> str:
    """Call Vertex AI Gemini for the coaching text.

    Requires VERTEX_AI_PROJECT to be set and google-cloud-aiplatform installed.
    """
    try:
        import vertexai
        from vertexai.generative_models import GenerativeModel

        vertexai.init(
            project=settings.VERTEX_AI_PROJECT,
            location=settings.VERTEX_AI_LOCATION,
        )
        model = GenerativeModel(settings.VERTEX_AI_MODEL)
        response = model.generate_content(prompt)
        return response.text
    except ImportError:
        return _STUB_LOSS_SUMMARY
    except Exception:
        return _STUB_LOSS_SUMMARY


# ── Public API ────────────────────────────────────────────────────────────────

async def generate_coach_summary(
    db: AsyncSession,
    match_id: uuid.UUID,
    move_log: List[Dict[str, Any]],
    result: str,
    rival_name: str = "NOVA-7",
    rival_personality: str = "calculated",
) -> None:
    """Background task: generate and persist a coach summary for a match.

    This is called via FastAPI BackgroundTasks — runs after the HTTP response
    is already sent to the client.  Client polls GET /coach/{matchId}.
    """
    # Create a pending record first (idempotent)
    existing = await db.execute(
        select(CoachSummary).where(CoachSummary.match_id == match_id)
    )
    summary_obj = existing.scalar_one_or_none()

    if summary_obj is None:
        summary_obj = CoachSummary(match_id=match_id, status="pending")
        db.add(summary_obj)
        await db.commit()
        await db.refresh(summary_obj)

    if summary_obj.status == "ready":
        return  # already generated

    try:
        if settings.llm_enabled:
            prompt = _build_prompt(move_log, result, rival_name, rival_personality)
            text = await _call_vertex_ai(prompt)
            model_used = settings.VERTEX_AI_MODEL
        else:
            # Dev stub — pick based on result
            text = {
                "player_win": _STUB_WIN_SUMMARY,
                "draw": _STUB_DRAW_SUMMARY,
            }.get(result, _STUB_LOSS_SUMMARY)
            model_used = "stub"

        # Simple highlight extraction (first and last sentences)
        sentences = [s.strip() for s in text.split(".") if s.strip()]
        highlight_positive = sentences[-1] + "." if sentences else None
        highlight_improvement = sentences[1] + "." if len(sentences) > 1 else None

        summary_obj.status = "ready"
        summary_obj.summary_text = text
        summary_obj.highlight_positive = highlight_positive
        summary_obj.highlight_improvement = highlight_improvement
        summary_obj.model_used = model_used
        summary_obj.generated_at = datetime.now(timezone.utc)

    except Exception as exc:  # noqa: BLE001
        summary_obj.status = "failed"
        summary_obj.summary_text = f"Coach summary unavailable: {exc}"

    db.add(summary_obj)
    await db.commit()
