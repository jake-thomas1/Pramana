import { NextResponse } from 'next/server'
import { callBackend, errorResponse } from '@/lib/backend'

export async function GET(_request: Request, { params }: { params: { id: string } }) {
  const response = await callBackend(`/ingest/files/${encodeURIComponent(params.id)}/content`)
  if (!response.ok) return errorResponse(response)

  return new NextResponse(response.body, {
    headers: {
      'Content-Type': response.headers.get('Content-Type') ?? 'application/octet-stream',
      'Content-Disposition': response.headers.get('Content-Disposition') ?? 'inline',
    },
  })
}
