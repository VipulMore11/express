import { NextResponse } from 'next/server'

type Move = { column: number; player: 'player' | 'rival'; createdAt: string }

export async function POST(request: Request, { params }: { params: Promise<{ matchId: string }> }) {
  const { matchId } = await params
  const body = await request.json().catch(() => ({}))
  const column = Number(body.column)
  if (!Number.isInteger(column) || column < 0 || column > 6) return NextResponse.json({ error: 'Column must be an integer from 0 to 6.' }, { status: 400 })
  const move: Move = { column, player: body.player === 'rival' ? 'rival' : 'player', createdAt: new Date().toISOString() }
  return NextResponse.json({ matchId, move, event: 'match.move.created' }, { status: 201 })
}

export async function GET(_request: Request, { params }: { params: Promise<{ matchId: string }> }) {
  const { matchId } = await params
  return NextResponse.json({ matchId, moves: [], event: 'match.state.snapshot' })
}
