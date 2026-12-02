import { useEffect, useRef, useState } from 'react'
import { api } from './api'
import { clearAccountDrafts, clearInterviewDrafts } from './drafts'
import { downloadInterviewData } from './download'
import type { Session } from './types'
export type DeleteTarget = { id: string; label: string } | { all: true } | null

type Props = { disabled?: boolean; accountId: string; target: DeleteTarget; onTarget: (value: DeleteTarget) => void; onChanged: () => void; onBusy: (value: boolean) => void }
type ExportPage = { format_version: number; exported_at: string; interviews: Session[]; next_cursor: string | null; pdf_base64: string }
export function DataControls({ accountId, target, onTarget, onChanged, onBusy, disabled = false }: Props) {
  const [typed, setTyped] = useState<{ target: DeleteTarget; text: string }>({ target: null, text: '' })
  const [busy, setBusy] = useState<'delete' | 'download' | null>(null)
  const [notice, setNotice] = useState('')
  const [error, setError] = useState('')
  const [assembling, setAssembling] = useState(false)
  const [collected, setCollected] = useState(0)
  const pending = useRef(false)
  const alive = useRef(true)
  const controller = useRef<AbortController | null>(null)
  const busyCallback = useRef(onBusy)
  useEffect(() => { busyCallback.current = onBusy }, [onBusy])
  useEffect(() => { alive.current = true; return () => { alive.current = false; controller.current?.abort(); busyCallback.current(false) } }, [])
  const all = Boolean(target && 'all' in target)
  const expected = all ? 'DELETE ALL' : 'DELETE'
  const confirmation = typed.target === target ? typed.text : ''
  function setConfirmation(text: string) { setTyped({ target, text }) }
  function choose(value: DeleteTarget) { setConfirmation(''); setError(''); setNotice(''); onTarget(value) }
  async function remove() {
    if (!target || pending.current || disabled || confirmation !== expected) return
    pending.current = true; setBusy('delete'); onBusy(true); setError(''); setNotice('')
    const abort = new AbortController(); controller.current = abort
    try {
      const result = await api<{ deleted?: boolean; deleted_count?: number }>(all ? '/api/interviews' : `/api/interviews/${'id' in target ? encodeURIComponent(target.id) : ''}`, {
        method: 'DELETE', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ confirmation: expected }), signal: abort.signal,
      })
      if (!alive.current || abort.signal.aborted) return
      if (all ? !Number.isInteger(result.deleted_count) || (result.deleted_count ?? -1) < 0 : typeof result.deleted !== 'boolean') throw new Error('The deletion response was incomplete. Refresh history before trying again.')
      if (all) clearAccountDrafts(accountId)
      else if ('id' in target) clearInterviewDrafts(accountId, target.id)
      setNotice(all ? `History cleared: ${result.deleted_count ?? 0} interviews deleted. Your account and request allowance are unchanged.` : 'Interview removed from saved history. Your request allowance is unchanged.')
      setConfirmation(''); onTarget(null); onChanged()
    } catch (failure) { if (alive.current && !abort.signal.aborted) setError(failure instanceof Error ? failure.message : 'Could not delete. Refresh history before retrying.') }
    finally { pending.current = false; if (alive.current) { setBusy(null); onBusy(false) } }
  }
  async function download() {
    if (pending.current || disabled) return
    pending.current = true; setBusy('download'); onBusy(true); setError(''); setNotice(''); setCollected(0); setAssembling(false)
    const abort = new AbortController(); controller.current = abort
    try {
      const items: Session[] = []; const pdfParts: string[] = []; const ids = new Set<string>(); const cursors = new Set<string>()
      let cursor: string | null = null; let exportedAt = ''
      do {
        const page: ExportPage = await api<ExportPage>(`/api/account/export?format=pdf&limit=25${cursor ? `&cursor=${encodeURIComponent(cursor)}` : ''}`, { signal: abort.signal })
        if (!alive.current || abort.signal.aborted) return
        if (!page || typeof page.pdf_base64 !== 'string' || !page.pdf_base64 || page.format_version !== 1 || !Array.isArray(page.interviews) || (page.next_cursor !== null && typeof page.next_cursor !== 'string')) throw new Error('The export response was incomplete. Start a new download.')
        pdfParts.push(page.pdf_base64)
        if (!exportedAt) exportedAt = page.exported_at
        for (const item of page.interviews) { if (!item || typeof item.id !== 'string') throw new Error('The export response was incomplete.'); if (!ids.has(item.id)) { ids.add(item.id); items.push(item) } }
        setCollected(items.length)
        cursor = page.next_cursor
        if (cursor) { if (cursors.has(cursor) || !page.interviews.length) throw new Error('The export could not continue safely. Start a new download.'); cursors.add(cursor) }
      } while (cursor)
      setAssembling(true)
      await downloadInterviewData({ format_version: 1, exported_at: exportedAt, interviews: items, pdf_parts: pdfParts }, abort.signal)
      if (!alive.current || abort.signal.aborted) return
      setNotice(`Downloaded a PDF with ${items.length} interviews. Store the PDF privately; it can contain resume and answer text.`)
    } catch (failure) { if (alive.current) { if (abort.signal.aborted) setNotice('Download cancelled. No file was saved.'); else setError(failure instanceof Error ? failure.message : 'Could not export. Start a new download.') } }
    finally { pending.current = false; if (alive.current) { setBusy(null); onBusy(false) } }
  }
  return <section className="panel mb-6" aria-label="Your interview data">
    <h2 className="text-xl font-semibold">Your interview data</h2>
    <p className="mt-3 text-sm leading-relaxed text-slate-300">Download saved interviews as a readable PDF, including answers, feedback and reviewed resume/job text. Keep the downloaded file private. Leave history unchanged while downloading.</p>
    <div className="mt-4 flex flex-wrap gap-3"><button type="button" className="secondary" disabled={disabled || busy !== null} onClick={() => void download()}>{busy === 'download' ? assembling ? 'Preparing PDF…' : `Collecting ${collected} interviews…` : 'Download all interviews PDF'}</button><button type="button" className="secondary" disabled={disabled || busy !== null} onClick={() => choose({ all: true })}>Clear saved history</button>{busy === 'download' && <button type="button" className="secondary" onClick={() => controller.current?.abort()}>Cancel download</button>}</div>
    {target && <div key={all ? 'all' : 'id' in target ? target.id : ''} className="mt-5 rounded-xl border border-red-300/30 bg-red-400/5 p-4" role="group" aria-label="Confirm deletion"><h3 className="font-semibold text-red-200">{all ? 'Clear all saved interviews?' : 'Delete this interview?'}</h3>{'label' in target && <p className="mt-2 break-words text-slate-300">{target.label}</p>}<p className="mt-3 text-sm leading-relaxed text-slate-300">This permanently removes {all ? 'all your currently saved interviews' : 'this saved interview'}, including answers, feedback, reviewed resume/job text and its improvement plan. {all ? 'This tab’s answer drafts are also cleared.' : 'This interview’s answer drafts in this tab are also cleared.'} Your sign-in account and request counters stay. Downloaded copies and provider-held data are not deleted. Close interviews in other tabs before deleting.</p><label htmlFor="delete-confirmation" className="mt-4 block text-sm">Type {expected} to confirm<input id="delete-confirmation" value={confirmation} autoComplete="off" disabled={disabled || busy !== null} onChange={event => setConfirmation(event.target.value)} /></label><div className="mt-4 flex flex-wrap gap-3"><button type="button" className="secondary" disabled={disabled || busy !== null || confirmation !== expected} onClick={() => void remove()}>{busy === 'delete' ? 'Deleting…' : all ? 'Clear history permanently' : 'Delete permanently'}</button><button type="button" className="secondary" disabled={disabled || busy !== null} onClick={() => choose(null)}>Cancel deletion</button></div></div>}
    {busy === 'download' && <p role="status" className="mt-3 text-sm text-violet-200">Collected {collected} interviews. No file is saved until the whole download succeeds.</p>}
    {notice && <p role="status" className="mt-4 text-sm text-violet-200">{notice}</p>}{error && <p role="alert" className="mt-4 text-sm text-red-200">{error}</p>}
  </section>
}
