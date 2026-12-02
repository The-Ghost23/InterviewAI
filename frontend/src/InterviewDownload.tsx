import { useEffect, useRef, useState } from 'react'
import { api } from './api'
import { downloadInterviewData } from './download'
import type { Session } from './types'

type Props = { id: string; label: string; disabled: boolean; onBusy: (value: boolean) => void }
export function InterviewDownload({ id, label, disabled, onBusy }: Props) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const pending = useRef(false)
  const alive = useRef(true)
  const controller = useRef<AbortController | null>(null)
  const busyCallback = useRef(onBusy)
  useEffect(() => { busyCallback.current = onBusy }, [onBusy])
  useEffect(() => { alive.current = true; return () => { alive.current = false; controller.current?.abort(); busyCallback.current(false) } }, [])
  async function download() {
    if (pending.current || disabled) return
    pending.current = true; setBusy(true); onBusy(true); setError(''); setNotice('')
    const abort = new AbortController(); controller.current = abort
    try {
      const data = await api<{ format_version: number; exported_at: string; interviews: Session[]; pdf_base64: string }>(`/api/account/export?format=pdf&session_id=${encodeURIComponent(id)}`, { signal: abort.signal })
      if (!alive.current || abort.signal.aborted) return
      if (!data || data.format_version !== 1 || typeof data.pdf_base64 !== 'string' || !data.pdf_base64 || !Array.isArray(data.interviews) || data.interviews.length !== 1 || data.interviews[0]?.id !== id) throw new Error('The selected interview report was incomplete. Refresh history and try again.')
      await downloadInterviewData({ format_version: 1, exported_at: data.exported_at, interviews: data.interviews, pdf_parts: [data.pdf_base64], session_id: id }, abort.signal)
      if (alive.current && !abort.signal.aborted) setNotice('Selected interview PDF downloaded. Keep it private.')
    } catch (failure) {
      if (alive.current) { if (abort.signal.aborted) setNotice('Download cancelled. No file was saved.'); else setError(failure instanceof Error ? failure.message : 'Could not download this interview.') }
    } finally { pending.current = false; if (alive.current) { setBusy(false); onBusy(false) } }
  }
  return <div className="max-w-sm"><button type="button" className="secondary" disabled={disabled || busy} aria-label={`Download PDF: ${label}`} onClick={() => void download()}>{busy ? 'Preparing review PDF…' : 'Download this interview PDF'}</button>{busy && <button type="button" className="secondary ml-2 mt-2" onClick={() => controller.current?.abort()}>Cancel PDF download</button>}{error && <p role="alert" className="mt-2 break-words text-sm text-red-200">{error}</p>}{notice && <p role="status" className="mt-2 text-sm text-violet-200">{notice}</p>}</div>
}
