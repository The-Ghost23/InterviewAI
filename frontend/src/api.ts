import { supabase } from './auth'

const apiBase = (import.meta.env.VITE_API_BASE_URL || '').trim().replace(/\/$/, '')
export class ApiError extends Error {
  status: number
  code: string
  retryAfterSeconds: number
  constructor(message: string, status = 0, code = 'request_failed', retryAfterSeconds = 0) {
    super(message); this.name = 'ApiError'; this.status = status; this.code = code; this.retryAfterSeconds = retryAfterSeconds
  }
}

export async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const { data, error } = supabase ? await supabase.auth.getSession() : { data: { session: null }, error: null }
  if (error) throw new ApiError('Your session could not be restored. Sign in again; keep a copy of any unsent answer.', 401, 'session_expired')
  const headers = new Headers(init?.headers)
  if (data.session) headers.set('Authorization', `Bearer ${data.session.access_token}`)
  let response: Response
  try {
    response = await fetch(`${apiBase}${path}`, { ...init, headers, signal: init?.signal
      ? AbortSignal.any([init.signal, AbortSignal.timeout(240_000)]) : AbortSignal.timeout(240_000) })
  } catch (err) {
    if (init?.signal?.aborted) throw err
    if (err instanceof Error && err.name === 'TimeoutError') throw new ApiError('The request timed out. The free server may be waking up, or processing may still be running. Check saved progress before resubmitting.', 0, 'timeout')
    throw new ApiError('Could not reach the interview service. Check your connection; the free server may be waking up. Your answer has not been cleared. Check saved progress before retrying.', 0, 'network')
  }
  if (!response.ok) {
    const body = await response.json().catch(() => ({}))
    const raw = Number(body.retry_after_seconds ?? response.headers?.get('Retry-After') ?? 0)
    const retry = Number.isFinite(raw) ? Math.max(0, Math.min(86400, Math.ceil(raw))) : 0
    const fallback = response.status === 401 ? 'Your sign-in session expired. Sign in again; keep a copy of your unsent answer.'
      : [502, 503, 504].includes(response.status) ? 'The service is temporarily unavailable or waking up. Wait a moment, then check the connection. Your answer has not been cleared.'
      : `Request failed (${response.status}). Please check your settings and try again.`
    throw new ApiError(typeof body.detail === 'string' ? body.detail : fallback,
      response.status, typeof body.code === 'string' ? body.code : response.status === 429 ? 'usage_limit' : 'request_failed', retry)
  }
  try { return await response.json() as T }
  catch { throw new ApiError('The service returned an unexpected response. It may be starting up. Check saved progress before resubmitting.', response.status, 'invalid_response') }
}
