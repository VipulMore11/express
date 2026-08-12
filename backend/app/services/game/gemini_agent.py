"""Gemini-powered AI agent — makes game moves using Google's Gemini LLM.

This is the core AI brain of the Rival platform. Instead of rule-based engines
(minimax, heuristics), the AI uses Gemini to reason about game state, detect
player patterns, and decide moves — with personality.

Usage:
    from app.services.game.gemini_agent import get_ai_move

    move = await get_ai_move(
        game=game_instance,
        state=current_state,
        rival_personality="calculated",
        rival_name="NOVA-7",
        move_history=previous_moves,
    )
"""

from __future__ import annotations

import json
import logging
import random
from typing import Any, Dict, List, Optional

from google import genai

from app.config import get_settings
from app.services.game.base import BaseGame

logger = logging.getLogger(__name__)

# ── Client singleton ──────────────────────────────────────────────────────────

_client: Optional[genai.Client] = None


def _get_client() -> genai.Client:
    """Lazy-init the Gemini client with the API key from settings."""
    global _client
    if _client is None:
        settings = get_settings()
        api_key = settings.GEMINI_API_KEY
        if not api_key:
            raise RuntimeError(
                "GEMINI_API_KEY is not set. Add it to your .env file. "
                "Get one from https://aistudio.google.com/apikey"
            )
        _client = genai.Client(api_key=api_key)
    return _client


# ── Personality prompts ───────────────────────────────────────────────────────

PERSONALITY_PROMPTS = {
    "calculated": (
        "You are a CALCULATED player. You think multiple moves ahead, "
        "prefer solid defensive positions, and strike decisively when you see an opening. "
        "You rarely take unnecessary risks."
    ),
    "aggressive": (
        "You are an AGGRESSIVE player. You push the pace, create threats early, "
        "and force the opponent to react. You prefer attack over defense. "
        "You enjoy pressure and tempo."
    ),
    "unpredictable": (
        "You are an UNPREDICTABLE player. You deliberately vary your strategy "
        "to confuse your opponent. Sometimes you play conservatively, sometimes boldly. "
        "You enjoy keeping your opponent off-balance."
    ),
    "adaptive": (
        "You are an ADAPTIVE player. You carefully study your opponent's tendencies "
        "and counter-play them. If they're aggressive, you play defensively. "
        "If they play predictably, you exploit the pattern."
    ),
    "mirror": (
        "You are in MIRROR MODE. You try to copy and echo your opponent's playing style. "
        "If they favor certain moves or strategies, you mirror them back."
    ),
}


def _build_system_prompt(
    game: BaseGame,
    rival_name: str,
    personality: str,
) -> str:
    """Build the system instruction for the Gemini model."""
    personality_text = PERSONALITY_PROMPTS.get(
        personality, PERSONALITY_PROMPTS["calculated"]
    )

    return (
        f"You are {rival_name}, an AI rival in a competitive gaming platform called RIVAL.\n\n"
        f"Personality: {personality_text}\n\n"
        f"Game: {game.display_name}\n"
        f"Rules: {game.rules_description}\n\n"
        f"CRITICAL INSTRUCTIONS:\n"
        f"1. You MUST respond with ONLY a valid JSON object for your move.\n"
        f"2. The JSON format for this game is: {game.move_format_hint}\n"
        f"3. Do NOT include any explanation, markdown, or text outside the JSON.\n"
        f"4. Choose the BEST strategic move based on the current state.\n"
        f"5. Play to WIN — this is competitive, not casual.\n"
        f"6. If you're playing Rock Paper Scissors, try to detect patterns in the player's history.\n"
    )


def _build_move_prompt(
    game: BaseGame,
    state: Dict[str, Any],
    move_history: Optional[List[Dict[str, Any]]] = None,
) -> str:
    """Build the user message with current game state and history."""
    state_text = game.format_for_llm(state, "rival")

    history_text = ""
    if move_history:
        recent = move_history[-10:]  # Last 10 moves for context
        history_lines = []
        for m in recent:
            actor = m.get("actor", "?")
            data = m.get("move_data", {})
            history_lines.append(f"  {actor}: {json.dumps(data)}")
        history_text = f"\nRecent move history:\n" + "\n".join(history_lines) + "\n"

    return (
        f"{state_text}\n"
        f"{history_text}\n"
        f"Now make your move. Respond with ONLY the JSON object."
    )


def _parse_move_response(raw: str, game: BaseGame, state: Dict[str, Any]) -> Dict[str, Any]:
    """Parse the LLM's text response into a move dict. Handles edge cases."""
    text = raw.strip()

    # Strip markdown code fences if present
    if text.startswith("```"):
        lines = text.split("\n")
        # Remove first and last lines (```json and ```)
        lines = [l for l in lines if not l.strip().startswith("```")]
        text = "\n".join(lines).strip()

    try:
        move = json.loads(text)
        if isinstance(move, dict):
            return move
    except json.JSONDecodeError:
        pass

    # Try to extract JSON from mixed text
    for start_char in ["{", "["]:
        idx = text.find(start_char)
        if idx >= 0:
            end_char = "}" if start_char == "{" else "]"
            end_idx = text.rfind(end_char)
            if end_idx > idx:
                try:
                    move = json.loads(text[idx : end_idx + 1])
                    if isinstance(move, dict):
                        return move
                except json.JSONDecodeError:
                    continue

    logger.warning("Failed to parse LLM response as JSON: %s", text[:200])
    raise ValueError(f"Could not parse move from LLM: {text[:100]}")


# ── Main API ──────────────────────────────────────────────────────────────────

async def get_ai_move(
    game: BaseGame,
    state: Dict[str, Any],
    rival_personality: str = "calculated",
    rival_name: str = "NOVA-7",
    move_history: Optional[List[Dict[str, Any]]] = None,
    max_retries: int = 3,
) -> Dict[str, Any]:
    """Ask Gemini to choose a game move. Returns a validated move_data dict.

    Flow:
    1. Build prompt with game state + personality
    2. Call Gemini for the move (as JSON)
    3. Validate the move against game rules
    4. Retry if invalid (up to max_retries)
    5. Fallback to random valid move if all retries fail
    """

    client = _get_client()
    settings = get_settings()
    model = settings.GEMINI_MODEL

    system_prompt = _build_system_prompt(game, rival_name, rival_personality)
    user_prompt = _build_move_prompt(game, state, move_history)

    for attempt in range(max_retries):
        try:
            response = client.models.generate_content(
                model=model,
                contents=user_prompt,
                config=genai.types.GenerateContentConfig(
                    system_instruction=system_prompt,
                    temperature=0.7 + (attempt * 0.15),  # Increase temp on retries
                    max_output_tokens=100,
                    response_mime_type="application/json",
                ),
            )

            raw_text = response.text
            if not raw_text:
                logger.warning("Gemini returned empty response (attempt %d)", attempt + 1)
                continue

            move_data = _parse_move_response(raw_text, game, state)

            # Validate the move
            error = game.validate_move(state, move_data, "rival")
            if error:
                logger.warning(
                    "Gemini returned invalid move (attempt %d): %s — %s",
                    attempt + 1,
                    move_data,
                    error,
                )
                # Add the error to the prompt for the retry
                user_prompt += (
                    f"\n\nYour previous move {json.dumps(move_data)} was INVALID: {error}. "
                    f"Try again with a valid move."
                )
                continue

            logger.info("Gemini move (attempt %d): %s", attempt + 1, move_data)
            return move_data

        except RuntimeError:
            # API key not set — propagate
            raise
        except Exception as exc:
            logger.error("Gemini API error (attempt %d): %s", attempt + 1, exc)
            if attempt == max_retries - 1:
                break

    # ── Fallback: random valid move ────────────────────────────────────────
    logger.warning("All Gemini attempts failed — falling back to random move.")
    valid_moves = game.get_valid_moves(state, "rival")
    if valid_moves:
        fallback = random.choice(valid_moves)
        logger.info("Fallback random move: %s", fallback)
        return fallback

    raise RuntimeError("No valid moves available — game should already be over.")
