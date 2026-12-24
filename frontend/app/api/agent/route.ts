import { NextRequest, NextResponse } from 'next/server'
import { callBackend, errorResponse, visitorHeaders } from '@/lib/backend'

export const dynamic = 'force-dynamic'
export const maxDuration = 300

/** Answer a question in steps. Passes the backend's stream of JSON lines straight through. */
export async function POST(request: NextRequest) {
  const { message, documentIds } = await request.json().catch(() => ({}))
  if (typeof message !== 'string' || !message.trim()) {
    return NextResponse.json({ error: 'Message is required' }, { status: 400 })
  }

  const response = await callBackend('/agent/ask', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', ...visitorHeaders(request) },
    body: JSON.stringify({ query: message, document_ids: documentIds }),
  })
  if (!response.ok) return errorResponse(response)
  return new Response(response.body, {
    headers: { 'Content-Type': 'application/x-ndjson', 'Cache-Control': 'no-cache, no-transform' },
  })
}
