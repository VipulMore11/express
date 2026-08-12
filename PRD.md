# Product Requirements Document (PRD)
## Project: **Rival** — 1v1 Games vs. AI Agents
Version 0.1 · Draft · August 2026

---

## 1. Vision

Most "play vs AI" experiences today are throwaway single-player modes bolted onto a real game — the AI is a filler opponent when no human is around. **Rival** flips that: the AI opponent *is* the product. Every match is a 1v1 against a persistent, personality-driven AI agent that remembers you, adapts to you, and gets talked about the way a rival player would.

The wedge: **zero matchmaking wait, infinite availability, and an opponent that evolves with the player** — something no human-vs-human platform can offer.

## 2. Problem Statement

- Human-vs-human multiplayer platforms suffer from cold-start liquidity problems (no players online = no game) and toxic behavior (smurfing, quitting, harassment).
- Existing "vs AI" modes are static, difficulty-slider bots with no memory, no personality, and no reason to come back.
- Players who want to practice, unwind, or play casually at 2 AM have nowhere to go that feels alive.

## 3. Target Users

| Persona | Description | Core need |
|---|---|---|
| **The Grinder** | Competitive player who wants to sharpen skill against a consistent, improving opponent | Adaptive difficulty, stats, replay analysis |
| **The Casual** | Plays for a few minutes during downtime | Instant match, no wait, low commitment |
| **The Collector** | Motivated by progression, cosmetics, rivalries | Persistent rival identity, unlockables, leaderboards |
| **The Insomniac** | Wants a match at any hour regardless of live population | 24/7 available opponent |

## 4. Product Pillars (the "uniqueness")

1. **Persistent AI Rival, Not a Bot**
   Each user is assigned (or can choose/unlock) a named AI Rival with a defined personality, a visible "memory" of past matches, and its own evolving skill curve. The Rival remembers your favorite openings, your tilt patterns, and taunts you about them. This is the single biggest retention lever — the emotional hook of "I need to beat *him* again," not "I need to beat *a* bot."

2. **Mirror Mode**
   Periodically, the AI is trained/fine-tuned on the user's own recent match history so it starts playing *like them* — same habits, same mistakes. Beating "yourself" is a uniquely sticky, shareable moment.

3. **Adaptive Difficulty via Live Elo Shadowing**
   The AI's skill is continuously tuned to sit ~5–10% above the player's rolling Elo, keeping matches close (the "flow state" zone) instead of stomping or being trivial. No lobby ever feels dead because there's no lobby.

4. **AI Post-Match Coach**
   After every match, an LLM-generated breakdown highlights 1–2 concrete mistakes and 1 thing the player did well, in the Rival's voice. Turns every loss into a reason to immediately requeue.

5. **Zero Queue Guarantee**
   Because the opponent is always available, matches start in <2 seconds. This is a hard SLA and a marketing claim.

6. **Rival Roster & Seasons**
   Multiple AI personalities (aggressive, defensive, trickster, "the champion") unlock as the player's rank increases, each with distinct dialogue and play style, refreshed every season with cosmetic and narrative updates.

## 5. Scope — V1 (MVP)

**In scope:**
- 1 game to start (recommend a fast, deterministic, spectator-friendly game — e.g., a turn-based strategy game like Connect-4/checkers-style, or a fast-paced real-time game like a card battler; final pick TBD by team, engine assumed turn-based for MVP simplicity)
- Single AI Rival per user (personality + memory), with adaptive Elo-shadowing difficulty
- Matchmaking = instant AI pairing (no human matchmaking in V1)
- Account system (email/Google sign-in), profile, match history
- Post-match AI coach summary (text-based)
- Basic leaderboard (vs-AI Elo ladder)
- Core monitoring/observability for latency, match completion, AI response time, crash rate

**Out of scope for V1 (roadmap):**
- Human vs human multiplayer
- Multiple concurrent games/titles
- Voice chat / trash talk audio
- Mobile native apps (web-first, responsive)
- Payments / battle pass monetization
- Spectator mode

## 5a. Game Roster — Easy-to-Build-for-Web Candidates

The platform is designed to host multiple games behind the same Rival/memory/coaching system. The list below is filtered specifically for **low web build cost**: playable on HTML5 Canvas/SVG or even plain DOM, no physics engine required, small state representation (easy to sync over WebSocket and store as JSON), and an AI that can be a simple rules engine or minimax — no ML training needed to ship.

| Game | Why it's easy on web | AI approach | Est. build effort |
|---|---|---|---|
| **Tic-Tac-Toe (XO)** | 3x3 grid, tiny state, trivial rendering | Fully solved minimax — can be unbeatable or tuned down move-by-move | Very Low (days) |
| **Connect Four** | 7x6 grid, drop-column input, simple win-check | Minimax with alpha-beta pruning, depth-limited for difficulty tuning | Low |
| **Checkers / Draughts** | Grid-based, well-known rules, no physics | Minimax/alpha-beta, standard and well-documented | Low–Medium |
| **Gomoku (5-in-a-row)** | Simple grid, click-to-place | Minimax/heuristic pattern scoring | Low |
| **Reversi / Othello** | 8x8 grid, flip-logic is simple math | Minimax with positional heuristics (widely documented) | Low–Medium |
| **Dots and Boxes** | Grid of lines/boxes, simple state | Minimax with box-chain heuristics | Low–Medium |
| **Rock-Paper-Scissors (best of N)** | No board at all — just button taps | Pattern-detection AI (predicts player bias) — good "personality" showcase for cheap | Very Low |
| **Memory Match (Concentration) — competitive turns** | Grid of flip cards, simple DOM | AI "memory" simulated via a tracked-cards probability model | Very Low |
| **Word Duel (speed anagram / hangman-style)** | Text-based, minimal rendering | AI solve-speed throttle for difficulty | Low |
| **Simple card duel (War / high-low draw)** | Card sprites only, no physics | Rule-based, near-zero AI complexity | Very Low |
| **Nim / stone-pile strategy game** | Just numbers and buttons | Fully solvable with game theory (perfect play togglable) | Very Low |
| **Battleship (1v1 grid guessing)** | Two grids, click-to-guess | Probability-heatmap AI (classic, well-documented) | Low–Medium |

**Suggested build order for the platform's early game roster:**
1. **Tic-Tac-Toe** — ship first as the technical proof-of-concept for the whole match/AI/coach pipeline (lowest possible risk).
2. **Connect Four** and **Rock-Paper-Scissors** — next, since they showcase two different AI flavors (minimax depth-tuning vs. pattern-prediction "reads you" AI, which fits the Rival personality narrative well).
3. **Checkers**, **Reversi**, **Battleship** — medium-effort games to round out the roster once the core loop is validated.
4. **Dots and Boxes**, **Gomoku**, **Word Duel**, **Memory Match**, **Nim** — fill-in titles to keep the roster growing without much engineering cost, useful for seasonal content drops.

All of these share the same win: minimal server compute for the actual game logic (no LLM in the move-decision hot path, per the TRD), so adding titles is cheap — the differentiation still comes from the Rival memory/personality/coaching layer wrapped around each game, not the games themselves.

## 6. Key User Flows

1. **Sign up → instant match**: New user signs in → immediately placed into a match against a starter-tier AI Rival (no tutorial gate, no empty state).
2. **Post-match loop**: Match ends → coach summary shown → one-tap "Rematch" → next match starts in <2s.
3. **Rival relationship arc**: Every 10 matches, the Rival "levels up" its play style and unlocks a short narrative beat (new dialogue, taunt, or backstory snippet) — visible progress that isn't just a number.
4. **Mirror Mode unlock**: After 20 matches, user can trigger "Play Your Mirror" as a special event mode.

## 7. Success Metrics (North Star + supporting)

- **North Star**: D7 retention rate (target: beat industry casual-game benchmark of ~15–20%)
- Matches per active user per session (target ≥ 3, proving the loop is sticky)
- Median matchmaking latency (target < 2s, always, since there's no real matchmaking)
- Rematch rate after loss (target > 60% — losses shouldn't cause churn)
- AI response latency p95 (target < 800ms per move, game-dependent)
- Crash-free session rate (target > 99.5%)

## 8. Monetization (Post-MVP, not required for launch)

- Cosmetic skins for Rivals and player avatars
- Season pass with cosmetic + narrative content
- Optional: "extra Rival slots" to run parallel rivalries
- No pay-to-win — AI difficulty is never purchasable, to protect competitive integrity

## 9. Risks & Mitigations

| Risk | Mitigation |
|---|---|
| AI feels "gameable" or exploitable once players learn its patterns | Periodic retraining/randomized personality jitter; adaptive Elo-shadow recalibration |
| LLM-based coach commentary is slow/expensive at scale | Cache common patterns, use smaller fine-tuned model for the coach, async delivery |
| Single-player-vs-AI framing feels lonely without visible social proof | Global leaderboard, shareable match recaps, "X players beat their Rival today" ticker |
| Cost of AI inference per match at scale | Tiered inference (lightweight heuristic/minimax engine for game logic + LLM only for narrative/coach layer, not per-move decisioning) |

## 10. Phased Roadmap

- **Phase 0 (Weeks 1–4)**: Core game engine + basic AI opponent (rules-based/minimax), account system, single Rival personality, deploy on GCP, basic monitoring.
- **Phase 1 (Weeks 5–8)**: Adaptive Elo-shadowing, AI coach summaries, leaderboard, Rival memory/narrative beats.
- **Phase 2 (Weeks 9–12)**: Mirror Mode, multiple Rival personalities, seasonal content, polish + load testing, public launch.
- **Phase 3 (Post-launch)**: Human vs human matchmaking, second game title, mobile app, monetization.
