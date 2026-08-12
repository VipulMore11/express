'use client'

import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import {
  AlertCircle,
  Brain,
  CheckCircle2,
  ChevronDown,
  CircleHelp,
  Crown,
  Flame,
  Grid3X3,
  Hand,
  Loader2,
  MoreHorizontal,
  RotateCcw,
  Send,
  Sparkles,
  Trophy,
  UserRound,
  Zap,
} from 'lucide-react'
import { Button } from '@/components/ui/button'
import {
  type BoardGrid,
  type CoachSummaryData,
  type GameInfo,
  type LeaderboardEntry,
  type Profile,
  type RPSState,
  type RivalInfo,
  createMatch,
  forfeitMatch,
  getCoachSummary,
  getLeaderboard,
  getMyRival,
  getProfile,
  listGames,
  submitMove,
  verifyUser,
} from '@/lib/api'
import { getDisplayInitials, getOrCreateToken, tierColor } from '@/lib/auth'

// ── Helpers ──────────────────────────────────────────────────────────────────

type Cell = 'player' | 'rival' | null
type Board = Cell[][]

const GAME_ICONS: Record<string, string> = {
  'connect-four': '🔴',
  'tic-tac-toe': '❌',
  rps: '✊',
}

const GAME_COLORS: Record<string, string> = {
  'connect-four': 'from-red-500/20 to-yellow-500/20',
  'tic-tac-toe': 'from-blue-500/20 to-indigo-500/20',
  rps: 'from-purple-500/20 to-pink-500/20',
}

const RPS_EMOJIS: Record<string, string> = {
  rock: '🪨',
  paper: '📄',
  scissors: '✂️',
}

// ── Component ────────────────────────────────────────────────────────────────

export default function Page() {
  // ── Auth ──────────────────────────────────────────────────────────────
  const [token, setToken] = useState('')
  useEffect(() => {
    setToken(getOrCreateToken())
  }, [])

  // ── Game state ────────────────────────────────────────────────────────
  const [selectedGame, setSelectedGame] = useState<string>('connect-four')
  const [availableGames, setAvailableGames] = useState<GameInfo[]>([])
  const [matchId, setMatchId] = useState<string | null>(null)
  const [board, setBoard] = useState<Board>([])
  const [gameState, setGameState] = useState<Record<string, unknown>>({})
  const [gameStatus, setGameStatus] = useState<'idle' | 'active' | 'completed'>('idle')
  const [result, setResult] = useState<string | null>(null)
  const [turn, setTurn] = useState<string>('player')
  const [moveCount, setMoveCount] = useState(0)
  const [eloDelta, setEloDelta] = useState<number | null>(null)
  const [rivalDialogue, setRivalDialogue] = useState<string | null>(null)
  const [statusMessage, setStatusMessage] = useState('Choose a game to begin')
  const [currentGameType, setCurrentGameType] = useState<string>('connect-four')

  // ── Profile & Rival ───────────────────────────────────────────────────
  const [profile, setProfile] = useState<Profile | null>(null)
  const [rivalInfo, setRivalInfo] = useState<RivalInfo | null>(null)

  // ── Coach ─────────────────────────────────────────────────────────────
  const [coachData, setCoachData] = useState<CoachSummaryData | null>(null)
  const [isPollingCoach, setIsPollingCoach] = useState(false)
  const pollRef = useRef<ReturnType<typeof setTimeout> | null>(null)

  // ── Leaderboard ───────────────────────────────────────────────────────
  const [leaderboard, setLeaderboard] = useState<LeaderboardEntry[]>([])
  const [currentUserRank, setCurrentUserRank] = useState<number | null>(null)

  // ── UI ────────────────────────────────────────────────────────────────
  const [isLoading, setIsLoading] = useState(false)
  const [isConnected, setIsConnected] = useState(false)
  const [apiError, setApiError] = useState<string | null>(null)

  // ── Initialize ────────────────────────────────────────────────────────
  const loadData = useCallback(async (t: string) => {
    try {
      await verifyUser(t)
      setIsConnected(true)
      setApiError(null)

      const [profileData, lbData, gamesData] = await Promise.all([
        getProfile(t),
        getLeaderboard(t, 10),
        listGames(t),
      ])
      setProfile(profileData)
      setLeaderboard(lbData.entries)
      setCurrentUserRank(lbData.current_user_rank)
      if (gamesData.length) setAvailableGames(gamesData)

      try {
        const rivalData = await getMyRival(t)
        setRivalInfo(rivalData)
        setRivalDialogue(rivalData.fresh_dialogue)
      } catch { /* no rival yet */ }
    } catch {
      setIsConnected(false)
      setApiError('Cannot reach backend. Make sure the server is running on :8000.')
    }
  }, [])

  useEffect(() => {
    if (token) loadData(token)
  }, [token, loadData])

  // ── Coach polling ─────────────────────────────────────────────────────
  const startCoachPolling = useCallback((mid: string) => {
    if (!token) return
    setIsPollingCoach(true)
    let attempts = 0
    const poll = async () => {
      if (attempts >= 15) { setIsPollingCoach(false); return }
      attempts++
      try {
        const summary = await getCoachSummary(token, mid)
        if (summary.status === 'ready') { setCoachData(summary); setIsPollingCoach(false) }
        else if (summary.status === 'failed') { setIsPollingCoach(false) }
        else { pollRef.current = setTimeout(poll, 2000) }
      } catch { setIsPollingCoach(false) }
    }
    pollRef.current = setTimeout(poll, 2500)
  }, [token])

  useEffect(() => () => { if (pollRef.current) clearTimeout(pollRef.current) }, [])

  // ── Start match ───────────────────────────────────────────────────────
  const startMatch = useCallback(async (gameId?: string) => {
    if (!token || isLoading) return
    const game = gameId ?? selectedGame
    setIsLoading(true)
    setApiError(null)
    setCoachData(null)
    setEloDelta(null)
    setRivalDialogue(null)
    setBoard([])
    setGameState({})
    if (pollRef.current) clearTimeout(pollRef.current)

    try {
      const state = await createMatch(token, game)
      setMatchId(state.match_id)
      setCurrentGameType(state.game)
      setBoard((state.board as Board) ?? [])
      setGameState(state.game_state ?? {})
      setGameStatus('active')
      setResult(null)
      setTurn('player')
      setMoveCount(state.move_count ?? 0)
      setStatusMessage('Your move')
      if (state.rival_dialogue) setRivalDialogue(state.rival_dialogue)

      try { const r = await getMyRival(token); setRivalInfo(r) } catch { /* ok */ }
    } catch (err: unknown) {
      setApiError(err instanceof Error ? err.message : 'Failed to create match')
    } finally { setIsLoading(false) }
  }, [token, isLoading, selectedGame])

  // ── Submit move ───────────────────────────────────────────────────────
  const handleMove = useCallback(async (moveData: Record<string, unknown>) => {
    if (!matchId || gameStatus !== 'active' || turn !== 'player' || isLoading) return
    setIsLoading(true)
    setStatusMessage('Rival is thinking…')

    try {
      const res = await submitMove(token, matchId, moveData)
      setBoard((res.board as Board) ?? [])
      setGameState(res.game_state ?? {})
      setMoveCount(res.move_count)
      if (res.rival_dialogue) setRivalDialogue(res.rival_dialogue)

      if (res.status === 'completed') {
        setGameStatus('completed')
        setResult(res.result)
        setTurn('ended')
        setStatusMessage(res.message)
        setEloDelta(res.elo_delta)

        const [up, lb] = await Promise.all([getProfile(token), getLeaderboard(token, 10)])
        setProfile(up)
        setLeaderboard(lb.entries)
        setCurrentUserRank(lb.current_user_rank)
        startCoachPolling(res.match_id)
      } else {
        setTurn('player')
        setStatusMessage('Your move')
      }
    } catch (err: unknown) {
      setStatusMessage('Error — try again')
      setApiError(err instanceof Error ? err.message : 'Move failed')
      setTurn('player')
    } finally { setIsLoading(false) }
  }, [matchId, gameStatus, turn, isLoading, token, startCoachPolling])

  // ── Forfeit ───────────────────────────────────────────────────────────
  const handleForfeit = useCallback(async () => {
    if (!matchId || gameStatus !== 'active' || isLoading) return
    setIsLoading(true)
    try {
      const res = await forfeitMatch(token, matchId)
      setBoard((res.board as Board) ?? [])
      setGameStatus('completed')
      setResult('forfeit')
      setTurn('ended')
      setStatusMessage('You forfeited.')
      setEloDelta(res.elo_delta)
      const [up, lb] = await Promise.all([getProfile(token), getLeaderboard(token, 10)])
      setProfile(up)
      setLeaderboard(lb.entries)
      setCurrentUserRank(lb.current_user_rank)
      startCoachPolling(matchId)
    } catch (err: unknown) {
      setApiError(err instanceof Error ? err.message : 'Forfeit failed')
    } finally { setIsLoading(false) }
  }, [matchId, gameStatus, isLoading, token, startCoachPolling])

  // ── Derived ───────────────────────────────────────────────────────────
  const displayName = profile?.display_name ?? 'Player'
  const initials = getDisplayInitials(displayName)
  const currentElo = profile?.elo ?? 1000
  const tier = profile?.tier ?? 'Silver'
  const winRate = profile?.win_rate ?? 0
  const streak = profile?.current_streak ?? 0
  const totalWins = profile?.wins ?? 0
  const rivalName = rivalInfo?.name ?? (gameStatus !== 'idle' ? 'NOVA-7' : '—')
  const rivalLevel = rivalInfo?.level ?? 1
  const rivalDesc = rivalInfo?.personality_description ?? 'Calculated · patient · adaptive'
  const canPlay = gameStatus === 'active' && turn === 'player' && !isLoading

  const resultLabel = result === 'player_win' ? 'Victory!' : result === 'rival_win' ? `${rivalName} Wins` : result === 'draw' ? 'Draw' : result === 'forfeit' ? 'Forfeited' : null
  const resultColor = result === 'player_win' ? 'text-green-400' : result === 'draw' ? 'text-yellow-400' : 'text-red-400'

  // ── RPS state helper ──────────────────────────────────────────────────
  const rpsState: RPSState | null = useMemo(() => {
    if (currentGameType !== 'rps') return null
    return (gameState as unknown as RPSState) ?? null
  }, [gameState, currentGameType])

  const lastRound = rpsState?.rounds?.[rpsState.rounds.length - 1] ?? null

  // ── Game display name ─────────────────────────────────────────────────
  const gameDisplayName = useMemo(() => {
    const g = availableGames.find((g) => g.game_id === currentGameType)
    return g?.display_name ?? currentGameType
  }, [availableGames, currentGameType])

  // ── Render ────────────────────────────────────────────────────────────
  return (
    <main className="min-h-screen bg-background text-foreground">
      {/* Header */}
      <header className="flex h-16 items-center justify-between border-b border-border/60 px-5 lg:px-10">
        <div className="flex items-center gap-10">
          <div className="flex items-center gap-2 font-mono text-sm font-bold tracking-[0.28em]">
            <span className="grid size-6 place-items-center rounded-sm bg-primary text-primary-foreground">R</span>
            RIVAL
          </div>
          <nav className="hidden items-center gap-7 text-xs text-muted-foreground md:flex">
            <span className="text-foreground">PLAY</span>
            <span>RIVALS</span>
            <span>LEADERBOARD</span>
          </nav>
        </div>
        <div className="flex items-center gap-4">
          <div className="hidden items-center gap-2 text-xs text-muted-foreground sm:flex">
            <span className={`size-2 rounded-full ${isConnected ? 'bg-primary' : 'bg-red-500'}`} />
            {isConnected ? 'CONNECTED' : 'OFFLINE'}
          </div>
          <Button variant="ghost" size="icon" aria-label="More options"><MoreHorizontal /></Button>
          <div className="grid size-8 place-items-center rounded-full border border-border bg-card text-xs font-semibold">{initials}</div>
        </div>
      </header>

      <div className="mx-auto flex max-w-[1400px] flex-col gap-8 px-5 py-7 lg:px-10 lg:py-10">
        {apiError && (
          <div className="flex items-center gap-3 rounded-lg border border-red-500/30 bg-red-500/10 px-4 py-3 text-sm text-red-400">
            <AlertCircle className="size-4 shrink-0" />{apiError}
          </div>
        )}

        {/* Page header */}
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div>
            <div className="mb-3 flex items-center gap-2 font-mono text-[10px] uppercase tracking-[0.24em] text-muted-foreground">
              <span className={`size-1.5 rounded-full ${gameStatus === 'active' ? 'bg-primary animate-pulse' : 'bg-muted-foreground'}`} />
              {gameStatus === 'active' ? 'LIVE MATCH' : gameStatus === 'completed' ? 'MATCH ENDED' : 'READY'}
              <span className="text-border">/</span>
              {gameDisplayName.toUpperCase()}
            </div>
            <h1 className="font-mono text-3xl font-bold tracking-tight lg:text-4xl">
              The proving ground<span className="text-primary">.</span>
            </h1>
          </div>
          <div className="flex items-center gap-3">
            {gameStatus === 'active' && (
              <Button onClick={handleForfeit} variant="ghost" size="sm" className="gap-2 text-muted-foreground hover:text-red-400" disabled={isLoading}>
                Forfeit
              </Button>
            )}
            {gameStatus === 'completed' && (
              <Button onClick={() => startMatch(currentGameType)} variant="outline" className="gap-2" disabled={isLoading}>
                {isLoading ? <Loader2 className="size-4 animate-spin" /> : <RotateCcw data-icon="inline-start" />}
                Rematch
              </Button>
            )}
          </div>
        </div>

        {/* ── Game selector (shown when idle) ── */}
        {gameStatus === 'idle' && (
          <section className="grid gap-4 sm:grid-cols-3">
            {(availableGames.length > 0 ? availableGames : [
              { game_id: 'connect-four', display_name: 'Connect Four', rules: 'First to 4 in a row wins' },
              { game_id: 'tic-tac-toe', display_name: 'Tic-Tac-Toe', rules: 'Classic 3×3 grid — first to 3' },
              { game_id: 'rps', display_name: 'Rock Paper Scissors', rules: 'Best of 5 rounds' },
            ]).map((g) => (
              <button
                key={g.game_id}
                onClick={() => { setSelectedGame(g.game_id); startMatch(g.game_id) }}
                disabled={isLoading}
                className={`group relative overflow-hidden rounded-xl border border-border bg-card p-6 text-left transition-all hover:border-primary/50 hover:shadow-xl hover:shadow-primary/5 ${selectedGame === g.game_id ? 'border-primary/60 ring-1 ring-primary/30' : ''}`}
              >
                <div className={`absolute inset-0 bg-gradient-to-br ${GAME_COLORS[g.game_id] ?? 'from-primary/10 to-transparent'} opacity-0 transition-opacity group-hover:opacity-100`} />
                <div className="relative">
                  <div className="mb-3 text-3xl">{GAME_ICONS[g.game_id] ?? '🎮'}</div>
                  <h3 className="mb-1 font-mono text-sm font-bold">{g.display_name}</h3>
                  <p className="text-xs leading-5 text-muted-foreground">{g.rules}</p>
                  <div className="mt-4 flex items-center gap-2 font-mono text-[10px] uppercase tracking-wider text-primary opacity-0 transition-opacity group-hover:opacity-100">
                    <Zap className="size-3" /> Start match
                  </div>
                </div>
              </button>
            ))}
          </section>
        )}

        {/* ── Main game area ── */}
        {gameStatus !== 'idle' && (
          <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_330px]">
            {/* ── Game board ── */}
            <section className="rounded-xl border border-border bg-card/70 p-4 shadow-2xl shadow-black/10 sm:p-6">
              {/* Board header */}
              <div className="mb-5 flex items-center justify-between border-b border-border/60 pb-4">
                <div className="flex items-center gap-3">
                  <div className="grid size-10 place-items-center rounded-lg bg-secondary">
                    <Brain className="text-primary" />
                  </div>
                  <div>
                    <p className="font-mono text-sm font-bold">{rivalName}</p>
                    <p className="text-xs text-muted-foreground">Gemini AI · Level {rivalLevel}</p>
                  </div>
                </div>
                <div className={`flex items-center gap-2 rounded-full border px-3 py-1.5 font-mono text-[10px] ${gameStatus === 'active' ? 'border-primary/30 bg-primary/10 text-primary' : 'border-border/60 bg-card text-muted-foreground'}`}>
                  <span className={`size-1.5 rounded-full ${gameStatus === 'active' ? 'bg-primary' : 'bg-muted-foreground'}`} />
                  {gameStatus === 'active' ? 'LIVE' : 'ENDED'}
                </div>
              </div>

              <div className="mx-auto max-w-[690px]">
                {/* Status bar */}
                <div className="mb-4 flex items-center justify-between font-mono text-xs">
                  <span className="text-muted-foreground">
                    {gameDisplayName.toUpperCase()} <span className="text-border">/</span> {currentGameType === 'rps' ? `BEST OF ${rpsState?.best_of ?? 5}` : 'FIRST TO WIN'}
                  </span>
                  <span className={`flex items-center gap-2 ${gameStatus === 'completed' ? resultColor : 'text-primary'}`}>
                    {isLoading && gameStatus === 'active' && <Loader2 className="size-3 animate-spin" />}
                    {gameStatus === 'completed' && resultLabel ? resultLabel : statusMessage}
                  </span>
                </div>

                {/* ── Connect Four Board ── */}
                {currentGameType === 'connect-four' && (
                  <div className="relative rounded-lg border border-border bg-background p-2 sm:p-4">
                    {gameStatus === 'completed' && <GameOverOverlay resultLabel={resultLabel} resultColor={resultColor} eloDelta={eloDelta} isPollingCoach={isPollingCoach} isLoading={isLoading} onRematch={() => startMatch(currentGameType)} />}
                    <div className="grid grid-cols-7 gap-1.5 sm:gap-3">
                      {(board as Board).map((row, ri) =>
                        row.map((cell, ci) => (
                          <button key={`${ri}-${ci}`} onClick={() => handleMove({ column: ci })} disabled={!canPlay} aria-label={`Column ${ci + 1}`}
                            className={`aspect-square rounded-full border border-border/80 bg-secondary/60 transition-all ${canPlay ? 'hover:border-primary/70 hover:bg-primary/10 cursor-pointer' : 'cursor-default'}`}>
                            {cell && <span className={`block size-full rounded-full border-4 transition-all ${cell === 'player' ? 'border-primary/40 bg-primary shadow-[0_0_18px] shadow-primary/20' : 'border-muted-foreground/30 bg-muted-foreground shadow-[0_0_8px] shadow-muted-foreground/10'}`} />}
                          </button>
                        ))
                      )}
                    </div>
                  </div>
                )}

                {/* ── Tic-Tac-Toe Board ── */}
                {currentGameType === 'tic-tac-toe' && (
                  <div className="relative rounded-lg border border-border bg-background p-4 sm:p-8">
                    {gameStatus === 'completed' && <GameOverOverlay resultLabel={resultLabel} resultColor={resultColor} eloDelta={eloDelta} isPollingCoach={isPollingCoach} isLoading={isLoading} onRematch={() => startMatch(currentGameType)} />}
                    <div className="mx-auto grid max-w-[320px] grid-cols-3 gap-3">
                      {(board as Board).map((row, ri) =>
                        row.map((cell, ci) => (
                          <button key={`${ri}-${ci}`} onClick={() => handleMove({ row: ri, col: ci })} disabled={!canPlay || cell !== null} aria-label={`Row ${ri + 1} Col ${ci + 1}`}
                            className={`flex aspect-square items-center justify-center rounded-xl border-2 text-4xl font-bold transition-all ${
                              cell === 'player' ? 'border-primary/50 bg-primary/10 text-primary' :
                              cell === 'rival' ? 'border-muted-foreground/50 bg-muted-foreground/10 text-muted-foreground' :
                              canPlay ? 'border-border hover:border-primary/40 hover:bg-primary/5 cursor-pointer' : 'border-border cursor-default'
                            }`}>
                            {cell === 'player' ? '✕' : cell === 'rival' ? '○' : ''}
                          </button>
                        ))
                      )}
                    </div>
                  </div>
                )}

                {/* ── Rock Paper Scissors ── */}
                {currentGameType === 'rps' && (
                  <div className="relative rounded-lg border border-border bg-background p-4 sm:p-8">
                    {gameStatus === 'completed' && <GameOverOverlay resultLabel={resultLabel} resultColor={resultColor} eloDelta={eloDelta} isPollingCoach={isPollingCoach} isLoading={isLoading} onRematch={() => startMatch(currentGameType)} />}

                    {/* Score bar */}
                    <div className="mb-6 flex items-center justify-center gap-8 font-mono text-2xl font-bold">
                      <div className="text-center">
                        <div className="text-primary">{rpsState?.player_score ?? 0}</div>
                        <div className="text-[10px] uppercase text-muted-foreground">You</div>
                      </div>
                      <div className="text-muted-foreground">—</div>
                      <div className="text-center">
                        <div className="text-muted-foreground">{rpsState?.rival_score ?? 0}</div>
                        <div className="text-[10px] uppercase text-muted-foreground">{rivalName}</div>
                      </div>
                    </div>

                    {/* Last round result */}
                    {lastRound && (
                      <div className="mb-6 flex items-center justify-center gap-6 rounded-lg border border-border/60 bg-card/50 px-6 py-4">
                        <div className="text-center">
                          <div className="text-4xl">{RPS_EMOJIS[lastRound.player_choice] ?? '?'}</div>
                          <div className="mt-1 text-[10px] text-muted-foreground">You</div>
                        </div>
                        <div className={`font-mono text-xs font-bold ${lastRound.winner === 'player' ? 'text-green-400' : lastRound.winner === 'rival' ? 'text-red-400' : 'text-yellow-400'}`}>
                          {lastRound.winner === 'player' ? 'WIN' : lastRound.winner === 'rival' ? 'LOSS' : 'DRAW'}
                        </div>
                        <div className="text-center">
                          <div className="text-4xl">{RPS_EMOJIS[lastRound.rival_choice] ?? '?'}</div>
                          <div className="mt-1 text-[10px] text-muted-foreground">{rivalName}</div>
                        </div>
                      </div>
                    )}

                    {/* Choice buttons */}
                    <div className="flex items-center justify-center gap-4">
                      {['rock', 'paper', 'scissors'].map((choice) => (
                        <button
                          key={choice}
                          onClick={() => handleMove({ choice })}
                          disabled={!canPlay}
                          className={`flex size-24 flex-col items-center justify-center gap-2 rounded-2xl border-2 border-border bg-card text-3xl transition-all ${
                            canPlay ? 'hover:scale-110 hover:border-primary/60 hover:bg-primary/10 hover:shadow-lg hover:shadow-primary/10 cursor-pointer' : 'cursor-default opacity-60'
                          }`}
                        >
                          {RPS_EMOJIS[choice]}
                          <span className="text-[9px] font-mono uppercase text-muted-foreground">{choice}</span>
                        </button>
                      ))}
                    </div>

                    {/* Round history */}
                    {rpsState && rpsState.rounds.length > 0 && (
                      <div className="mt-6 flex flex-wrap justify-center gap-2">
                        {rpsState.rounds.map((r, i) => (
                          <div key={i} className={`flex items-center gap-1 rounded-full border px-3 py-1 text-[10px] font-mono ${
                            r.winner === 'player' ? 'border-green-500/30 bg-green-500/10 text-green-400' :
                            r.winner === 'rival' ? 'border-red-500/30 bg-red-500/10 text-red-400' :
                            'border-border bg-card text-muted-foreground'
                          }`}>
                            R{r.round_number}: {RPS_EMOJIS[r.player_choice]} vs {RPS_EMOJIS[r.rival_choice]}
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                )}

                {/* Board footer */}
                <div className="mt-4 flex justify-between font-mono text-[10px] uppercase tracking-widest text-muted-foreground">
                  <span>{isLoading ? 'Processing…' : canPlay ? 'Make your move' : gameStatus === 'completed' ? 'Match over' : 'Waiting…'}</span>
                  <span>{moveCount} moves</span>
                </div>
              </div>
            </section>

            {/* ── Sidebar ── */}
            <aside className="flex flex-col gap-6">
              {/* Profile card */}
              <section className="rounded-xl border border-border bg-card p-5">
                <div className="mb-5 flex items-start justify-between">
                  <div>
                    <p className="font-mono text-[10px] uppercase tracking-[0.22em] text-muted-foreground">YOUR PROFILE</p>
                    <h2 className="mt-2 text-xl font-semibold">{displayName}</h2>
                  </div>
                  <div className="grid size-11 place-items-center rounded-full bg-primary font-mono text-sm font-bold text-primary-foreground">{initials}</div>
                </div>
                <div className="grid grid-cols-3 gap-2 border-y border-border/60 py-4 text-center">
                  <div>
                    <p className="font-mono text-lg font-bold">{winRate.toFixed(0)}%</p>
                    <p className="text-[10px] text-muted-foreground">WIN RATE</p>
                  </div>
                  <div>
                    <p className="font-mono text-lg font-bold">{currentElo.toLocaleString()}</p>
                    <p className="text-[10px] text-muted-foreground">RATING</p>
                  </div>
                  <div>
                    <p className="font-mono text-lg font-bold">{currentUserRank !== null ? `#${currentUserRank}` : '—'}</p>
                    <p className="text-[10px] text-muted-foreground">GLOBAL</p>
                  </div>
                </div>
                <div className="mt-4 flex items-center justify-between text-xs">
                  <span className="flex items-center gap-2 text-muted-foreground">
                    <Flame className="size-4 text-primary" />
                    {Math.abs(streak)} {streak > 0 ? 'win' : streak < 0 ? 'loss' : 'no'} streak
                  </span>
                  {eloDelta !== null ? (
                    <span className={`font-mono font-semibold ${eloDelta >= 0 ? 'text-green-400' : 'text-red-400'}`}>
                      {eloDelta >= 0 ? '+' : ''}{eloDelta} last match
                    </span>
                  ) : (
                    <span className={`font-mono ${tierColor(tier)}`}>{tier}</span>
                  )}
                </div>
              </section>

              {/* Rival Intel */}
              <section className="rounded-xl border border-border bg-card p-5">
                <div className="mb-4 flex items-center justify-between">
                  <p className="font-mono text-[10px] uppercase tracking-[0.22em] text-muted-foreground">RIVAL INTEL</p>
                  <CircleHelp className="size-4 text-muted-foreground" />
                </div>
                <div className="flex items-center gap-3">
                  <div className="grid size-10 place-items-center rounded-lg bg-primary text-primary-foreground"><Sparkles className="size-5" /></div>
                  <div>
                    <p className="font-semibold">{rivalName}</p>
                    <p className="text-xs text-muted-foreground">{rivalDesc}</p>
                  </div>
                </div>
                {rivalDialogue ? (
                  <p className="mt-4 border-l-2 border-primary pl-3 text-sm italic leading-6 text-muted-foreground">&quot;{rivalDialogue}&quot;</p>
                ) : (
                  <p className="mt-4 border-l-2 border-border/50 pl-3 text-sm leading-6 text-muted-foreground">Start a match to hear from your Rival.</p>
                )}
              </section>

              {/* Match Notes / Coach */}
              <section className="rounded-xl border border-border bg-card p-5">
                <div className="mb-4 flex items-center justify-between">
                  <p className="font-mono text-[10px] uppercase tracking-[0.22em] text-muted-foreground">MATCH NOTES</p>
                  <ChevronDown className="size-4 text-muted-foreground" />
                </div>
                <div className="flex flex-col gap-3 text-sm">
                  <div className="flex items-center justify-between">
                    <span className="text-muted-foreground">Game</span>
                    <span className="font-mono text-xs">{GAME_ICONS[currentGameType]} {gameDisplayName}</span>
                  </div>
                  <div className="flex items-center justify-between">
                    <span className="text-muted-foreground">AI Engine</span>
                    <span className="font-mono text-xs text-primary flex items-center gap-1"><Sparkles className="size-3" /> Gemini</span>
                  </div>
                  <div className="flex items-center justify-between">
                    <span className="text-muted-foreground">Coach</span>
                    <span className="font-mono text-xs flex items-center gap-1">
                      {isPollingCoach && <Loader2 className="size-3 animate-spin" />}
                      {coachData?.status === 'ready' && <CheckCircle2 className="size-3 text-green-400" />}
                      {isPollingCoach ? 'Generating' : coachData?.status === 'ready' ? 'Ready' : 'Watching'}
                    </span>
                  </div>
                </div>
              </section>

              {/* Switch game */}
              {gameStatus === 'completed' && (
                <Button variant="outline" className="w-full gap-2" onClick={() => { setGameStatus('idle'); setMatchId(null) }}>
                  <Grid3X3 className="size-4" /> Choose another game
                </Button>
              )}
            </aside>
          </div>
        )}

        {/* ── Bottom row ── */}
        <div className="grid gap-6 md:grid-cols-3">
          {/* Record */}
          <section className="rounded-xl border border-border bg-card p-5">
            <div className="mb-5 flex items-center gap-3">
              <Trophy className="size-5 text-primary" /><h2 className="font-mono text-xs font-bold uppercase tracking-widest">Your record</h2>
            </div>
            <div className="flex items-end gap-2">
              <span className="font-mono text-4xl font-bold">{totalWins}</span>
              <span className="mb-1 text-xs text-muted-foreground">total wins</span>
            </div>
            <div className="mt-4 h-1.5 rounded-full bg-secondary">
              <div className="h-full rounded-full bg-primary transition-all duration-700" style={{ width: `${Math.min(winRate, 100)}%` }} />
            </div>
            <div className="mt-2 font-mono text-[10px] text-muted-foreground">
              {profile?.total_matches ?? 0} matches · {profile?.losses ?? 0} losses · {winRate.toFixed(1)}% win rate
            </div>
          </section>

          {/* Coach recap */}
          <section className="rounded-xl border border-border bg-card p-5">
            <div className="mb-5 flex items-center gap-3">
              <Zap className="size-5 text-primary" /><h2 className="font-mono text-xs font-bold uppercase tracking-widest">Coach recap</h2>
            </div>
            {isPollingCoach && (
              <div className="flex items-center gap-2 text-sm text-muted-foreground">
                <Loader2 className="size-4 animate-spin text-primary" />Generating coaching report…
              </div>
            )}
            {!isPollingCoach && coachData?.status === 'ready' && (
              <>
                <p className="text-sm leading-6 text-muted-foreground">{coachData.summary_text?.slice(0, 200)}{(coachData.summary_text?.length ?? 0) > 200 ? '…' : ''}</p>
                {coachData.highlight_improvement && <p className="mt-3 text-xs italic text-muted-foreground/70">{coachData.highlight_improvement}</p>}
                <button className="mt-4 flex items-center gap-2 font-mono text-xs text-primary">VIEW FULL RECAP <Send className="size-3" /></button>
              </>
            )}
            {!isPollingCoach && !coachData && (
              <p className="text-sm leading-6 text-muted-foreground">Finish a match to unlock your AI coaching report.</p>
            )}
          </section>

          {/* Leaderboard */}
          <section className="rounded-xl border border-border bg-card p-5">
            <div className="mb-5 flex items-center gap-3">
              <Crown className="size-5 text-primary" /><h2 className="font-mono text-xs font-bold uppercase tracking-widest">Leaderboard</h2>
            </div>
            {leaderboard.length === 0 ? (
              <p className="text-xs text-muted-foreground">{isConnected ? 'No other players yet' : 'Connect to load leaderboard.'}</p>
            ) : (
              <div className="flex flex-col gap-3 text-xs">
                {leaderboard.slice(0, 5).map((entry) => (
                  <div key={entry.user_id} className={`flex justify-between ${entry.is_current_user ? 'text-primary' : ''}`}>
                    <span><b className="mr-3 text-muted-foreground">{String(entry.rank).padStart(2, '0')}</b>{entry.is_current_user ? 'you' : entry.display_name}</span>
                    <span className="font-mono">{entry.elo.toLocaleString()}</span>
                  </div>
                ))}
                {currentUserRank !== null && leaderboard.every((e) => !e.is_current_user) && profile && (
                  <><div className="my-1 border-t border-border/60" />
                    <div className="flex justify-between text-primary"><span><b className="mr-3 text-muted-foreground">#{currentUserRank}</b>you</span><span className="font-mono">{currentElo.toLocaleString()}</span></div>
                  </>
                )}
              </div>
            )}
          </section>
        </div>
      </div>

      <footer className="mt-6 flex flex-wrap items-center justify-between gap-4 border-t border-border/60 px-5 py-5 text-[10px] font-mono uppercase tracking-widest text-muted-foreground lg:px-10">
        <span>RIVAL / THE ARENA FOR HUMAN + MACHINE</span>
        <span className="flex items-center gap-4">
          <span className="flex items-center gap-2"><UserRound className="size-3" />GEMINI AI</span>
          <span>BUILD 0.2.0</span>
        </span>
      </footer>
    </main>
  )
}

// ── Game over overlay component ──────────────────────────────────────────────

function GameOverOverlay({ resultLabel, resultColor, eloDelta, isPollingCoach, isLoading, onRematch }: {
  resultLabel: string | null; resultColor: string; eloDelta: number | null; isPollingCoach: boolean; isLoading: boolean; onRematch: () => void
}) {
  return (
    <div className="absolute inset-0 z-10 flex flex-col items-center justify-center gap-4 rounded-lg bg-background/85 backdrop-blur-sm">
      <div className={`font-mono text-4xl font-bold tracking-tight ${resultColor}`}>{resultLabel}</div>
      {eloDelta !== null && (
        <div className={`flex items-center gap-1 rounded-full border px-4 py-1.5 font-mono text-sm font-semibold ${eloDelta >= 0 ? 'border-green-500/30 bg-green-500/10 text-green-400' : 'border-red-500/30 bg-red-500/10 text-red-400'}`}>
          {eloDelta >= 0 ? '+' : ''}{eloDelta} Elo
        </div>
      )}
      {isPollingCoach && (
        <div className="flex items-center gap-2 text-xs text-muted-foreground"><Loader2 className="size-3 animate-spin" />Coach is reviewing your match…</div>
      )}
      <Button onClick={onRematch} className="mt-1 gap-2" disabled={isLoading}>
        {isLoading ? <Loader2 className="size-4 animate-spin" /> : <RotateCcw className="size-4" />} Rematch
      </Button>
    </div>
  )
}
