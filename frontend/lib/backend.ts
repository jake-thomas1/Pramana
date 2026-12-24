import { createHmac } from 'crypto'
import { NextResponse, type NextRequest } from 'next/server'
import { isDemo } from '@/lib/demo'

const BACKEND_URL = (process.env.BACKEND_URL || 'http://127.0.0.1:8001').replace(/\/$/, '')

/** Call the FastAPI backend from a Next.js route. Network failures become a 503. */
export async function callBackend(path: string, init?: RequestInit): Promise<Response> {
  try {
    return await fetch(`${BACKEND_URL}${path}`, { cache: 'no-store', ...init })
  } catch (error) {
    console.error(`Backend request to ${path} failed:`, error)
    return NextResponse.json(
      { detail: isDemo ? 'The demo is still waking up. Try again in a minute.' : `Cannot reach the backend at ${BACKEND_URL}. Is it running?` },
      { status: 503 }
    )
  }
}

/**
 * Tell the demo's backend who is asking, so it can limit questions per visitor.
 * The address is hashed with the demo key and never sent as it is. Vercel sets
 * these headers itself, so visitors cannot fake them there.
 */
export function visitorHeaders(request: NextRequest): Record<string, string> {
  const key = process.env.DEMO_KEY
  if (!isDemo || !key) return {}
  const address =
    request.headers.get('x-real-ip') ?? request.headers.get('x-forwarded-for')?.split(',')[0].trim() ?? 'unknown'
  return { 'X-Demo-Key': key, 'X-Visitor-Id': createHmac('sha256', key).update(address).digest('hex') }
}

/** Turn a failed backend response into the { error } shape the UI expects. */
export async function errorResponse(response: Response) {
  const body = await response.json().catch(() => null)
  const detail = typeof body?.detail === 'string' ? body.detail : `Backend error (${response.status})`
  return NextResponse.json({ error: detail }, { status: response.status })
}

export interface BackendFile {
  id: string
  original_filename: string
  document_id: string | null
  status: 'pending' | 'completed' | 'failed'
  error: string | null
  created_at: string
  size: number | null
}

export const toSource = (file: BackendFile) => ({
  id: file.id,
  name: file.original_filename,
  size: file.size ?? 0,
  status: file.status === 'pending' ? ('uploading' as const) : file.status,
  uploadedAt: new Date(file.created_at).toLocaleDateString(),
  previewUrl: `/api/preview/${file.id}`,
  documentId: file.document_id ?? undefined,
  error: file.error ?? undefined,
})
