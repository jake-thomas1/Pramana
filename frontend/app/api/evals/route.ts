import { NextRequest, NextResponse } from 'next/server'
import { callBackend, errorResponse } from '@/lib/backend'

export const dynamic = 'force-dynamic'

/** Saved evaluation reports, plus the progress of a running one. */
export async function GET() {
  const response = await callBackend('/evals')
  return response.ok ? NextResponse.json(await response.json()) : errorResponse(response)
}

/** Start an evaluation. */
export async function POST(request: NextRequest) {
  const { note } = await request.json().catch(() => ({}))
  const response = await callBackend('/evals/run', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ note: typeof note === 'string' ? note : '' }),
  })
  return response.ok ? NextResponse.json(await response.json()) : errorResponse(response)
}
