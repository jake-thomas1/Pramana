import { NextRequest, NextResponse } from 'next/server'
import { BackendFile, callBackend, errorResponse, toSource } from '@/lib/backend'

export const dynamic = 'force-dynamic'

/** List uploaded files that exist on this machine. */
export async function GET() {
  const response = await callBackend('/ingest/files')
  if (!response.ok) return errorResponse(response)

  const { files } = (await response.json()) as { files: BackendFile[] }
  return NextResponse.json(files.filter((file) => file.size !== null).reverse().map(toSource))
}

/** Upload one file. Ingestion continues in the background; poll GET for its status. */
export async function POST(request: NextRequest) {
  const formData = await request.formData().catch(() => null)
  const file = formData?.get('file')
  if (!(file instanceof File)) {
    return NextResponse.json({ error: 'File is required' }, { status: 400 })
  }

  const body = new FormData()
  body.append('file', file, file.name)
  const response = await callBackend('/ingest/file', { method: 'POST', body })
  if (!response.ok) return errorResponse(response)

  return NextResponse.json(toSource(await response.json()), { status: 202 })
}
