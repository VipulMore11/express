import { NextResponse } from 'next/server'

export async function POST(request: Request) {
  const body = await request.json().catch(() => ({}))
  const game = typeof body.game === 'string' ? body.game : 'connect-four'
  return NextResponse.json({
    matchId: crypto.randomUUID(),
    game,
    status: 'active',
    createdAt: new Date().toISOString(),
    transport: 'websocket-ready',
    message: 'Match persistence and realtime transport can be connected here.',
  }, { status: 201 })
}

export async function GET() {
  return NextResponse.json({ matches: [], message: 'Replace with repository-backed match history.' })
}
