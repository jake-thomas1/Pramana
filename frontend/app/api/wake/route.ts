import { callBackend } from '@/lib/backend'

export const dynamic = 'force-dynamic'
export const maxDuration = 60

/** Start the demo's backend, which sleeps when nobody is using it. */
export async function GET() {
  const response = await callBackend('/health')
  return new Response(null, { status: response.ok ? 204 : 503 })
}
