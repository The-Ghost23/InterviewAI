import { useEffect, useState } from 'react'
import { api } from './api'
type Budget = { used: number; limit: number; remaining: number }
type Status = { persistent: boolean; minute: Budget; day: Budget; reset_timezone: string }
export function Usage() {
  const [status, setStatus] = useState<Status | null>(null)
  const [error, setError] = useState('')
  const [refresh, setRefresh] = useState(0)
  useEffect(() => {
    const controller = new AbortController()
    api<Status>('/api/usage', { signal: controller.signal }).then(value => { if (!controller.signal.aborted) { setStatus(value?.day && value?.minute ? value : null); setError('') } })
      .catch(() => { if (!controller.signal.aborted) setError('Could not check request limits.') })
    return () => controller.abort()
  }, [refresh])
  return <section className="panel"><p className="eyebrow">Practice requests</p>{status ? <><p className="text-xl font-semibold">{status.day.remaining} of {status.day.limit} left today</p><p className="mt-3 text-sm text-slate-300">{status.minute.remaining} of {status.minute.limit} available this minute. Daily limits reset at midnight UTC.</p><p className="mt-3 text-sm text-slate-400">Creating a question, evaluating an answer, transcribing audio, or extracting a resume file uses one attempt, including failed attempts. Saved retries and reading reports use none. Shared app and Gemini limits may be reached sooner.</p>{!status.persistent && <p className="mt-3 text-sm text-amber-200">Local temporary counters reset with the backend.</p>}</> : <p className="text-sm text-slate-400">Checking request allowance…</p>}{error && <p role="status" className="mt-3 text-sm text-amber-200">{error}</p>}<button type="button" className="secondary mt-4" onClick={() => setRefresh(value => value + 1)}>Refresh allowance</button></section>
}
