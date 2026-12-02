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

const publicChecks = new Set(['/api/health', '/api/ai/status', '/api/storage/status', '/api/processing', '/api/speech/status'])
async function sessionForRequest() {
  if (!supabase) return { data: { session: null }, error: null }
  let timer: ReturnType<typeof setTimeout> | undefined
  try {
    return await Promise.race([
      supabase.auth.getSession(),
      new Promise<never>((_, reject) => { timer = setTimeout(() => reject(new Error('Authentication timed out')), 10_000) }),
    ])
  } catch {
    throw new ApiError('Could not check your sign-in session. Try again or sign in again; your unsent text has not been cleared.', 0, 'auth_unavailable')
  } finally { clearTimeout(timer) }
}

export async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const isCheck = publicChecks.has(path) && (!init?.method || init.method.toUpperCase() === 'GET')
  const changingHistory = init?.method?.toUpperCase() === 'DELETE'
  const timeout = isCheck ? 20_000 : init?.method?.toUpperCase() === 'POST' ? 240_000 : 30_000
  const { data, error } = isCheck ? { data: { session: null }, error: null } : await sessionForRequest()
  if (error) throw new ApiError('Your session could not be restored. Sign in again; keep a copy of any unsent answer.', 401, 'session_expired')
  const headers = new Headers(init?.headers)
  if (data.session) headers.set('Authorization', `Bearer ${data.session.access_token}`)
  let response: Response
  try {
    response = await fetch(`${apiBase}${path}`, { ...init, headers, signal: init?.signal
      ? AbortSignal.any([init.signal, AbortSignal.timeout(timeout)]) : AbortSignal.timeout(timeout) })
  } catch (err) {
    if (init?.signal?.aborted) throw err
    if (changingHistory) throw new ApiError('The history change could not be confirmed. Refresh history before trying again; the deletion may already have completed.', 0, 'history_unconfirmed')
    if (err instanceof Error && err.name === 'TimeoutError' && isCheck) throw new ApiError('Connection check timed out. Check that the backend is running, then try again. The hosted server may need time to wake up.', 0, 'timeout')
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
  catch { if (changingHistory) throw new ApiError('The deletion response could not be read. Refresh history before trying again.', response.status, 'history_unconfirmed'); throw new ApiError('The service returned an unexpected response. It may be starting up. Check saved progress before resubmitting.', response.status, 'invalid_response') }
}
