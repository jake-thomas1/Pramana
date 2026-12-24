import { NextRequest, NextResponse } from 'next/server'
import { callBackend, errorResponse, visitorHeaders } from '@/lib/backend'

export const maxDuration = 300

/** Answer a question from the selected documents. */
export async function POST(request: NextRequest) {
  const { message, documentIds } = await request.json().catch(() => ({}))
  if (typeof message !== 'string' || !message.trim()) {
    return NextResponse.json({ error: 'Message is required' }, { status: 400 })
  }

  const response = await callBackend('/rag/ask', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', ...visitorHeaders(request) },
    body: JSON.stringify({ query: message, document_ids: documentIds }),
  })
  if (!response.ok) return errorResponse(response)

  const answer = await response.json()
  return NextResponse.json({
    answer: answer.text,
    is_fallback: answer.is_fallback,
    sources: answer.retrieved,
  })
}
