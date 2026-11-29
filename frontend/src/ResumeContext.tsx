import { useEffect, useRef, useState } from 'react'
import { api, ApiError } from './api'
import { useCooldown } from './reliability'
import type { Preferences } from './types'

type Props = { value: Preferences; onChange: (patch: Partial<Preferences>) => void; reviewed: boolean; onReview: (value: boolean) => void; onBusy: (value: boolean) => void }
export function ResumeContext({ value, onChange, reviewed, onReview, onBusy }: Props) {
  const [imageFile, setImageFile] = useState<File | null>(null)
  const cooldown = useCooldown()
  const [busy, setBusy] = useState(false)
  const [notice, setNotice] = useState('')
  const [error, setError] = useState('')
  const controller = useRef<AbortController | null>(null)
  const pending = useRef(false)
  const busyCallback = useRef(onBusy)
  useEffect(() => { busyCallback.current = onBusy }, [onBusy])
  useEffect(() => () => { controller.current?.abort(); busyCallback.current(false) }, [])
  async function upload(file?: File) {
    if (!file || pending.current || cooldown.remaining > 0) return
    setError(''); setNotice('')
    const mime = fileMime(file)
    if (!mime) { setError('Choose a PDF, PNG, JPEG or WebP, or paste resume text.'); return }
    if (file.size > 2 * 1024 * 1024) { setError('Resume files must be 2 MB or smaller.'); return }
    pending.current = true; setBusy(true); onBusy(true); onReview(false)
    const abort = new AbortController(); controller.current = abort
    try {
      const result = await api<{ text: string; truncated: boolean }>('/api/resume/extract', {
        method: 'POST', headers: { 'Content-Type': mime }, body: file, signal: abort.signal,
      })
      if (abort.signal.aborted) return
      onChange({ resume_text: result.text }); setImageFile(null)
      setNotice(result.truncated ? 'Only the first 4,000 characters were extracted. Edit the text to keep the most relevant skills and projects.' : 'Text extracted. Check its order and accuracy, remove contact details, and edit before starting.')
    } catch (failure) { if (!abort.signal.aborted) { setError(failure instanceof Error ? failure.message : 'Could not read this file. Paste text instead.'); if (failure instanceof ApiError && failure.status === 429) cooldown.wait(failure.retryAfterSeconds || 60) } }
    finally { pending.current = false; if (!abort.signal.aborted) { setBusy(false); onBusy(false) } }
  }
  function fileMime(file: File) {
    const extension = file.name.split('.').pop()?.toLowerCase() || ''
    return ({ pdf: 'application/pdf', png: 'image/png', jpg: 'image/jpeg', jpeg: 'image/jpeg', webp: 'image/webp' } as Record<string, string>)[extension]
  }
  function chooseFile(file?: File) {
    if (!file) return
    setError(''); setNotice(''); setImageFile(null)
    const mime = fileMime(file)
    if (!mime) { setError('Choose a PDF, PNG, JPEG or WebP. Export HEIC photos as JPEG first.'); return }
    if (file.size > 2 * 1024 * 1024) { setError('Resume files must be 2 MB or smaller.'); return }
    if (mime === 'application/pdf') { void upload(file); return }
    onReview(false); setImageFile(file)
  }
  return <section className="rounded-xl border border-violet-300/20 bg-violet-300/5 p-4">
    <h3 className="font-semibold text-violet-200">Tailor to your resume or a job</h3>
    <p className="mt-2 text-sm leading-relaxed text-slate-300">Optional. Paste skills and projects, a job description, or upload a PDF or resume image (PNG, JPEG or WebP). Files must be up to 2 MB; PDFs up to 3 pages, images up to 16 megapixels. Contact details are not needed. Unsaved text clears on refresh. Each extraction uses one request. PDFs are read locally; images use Gemini. Clear photos and screenshots work best.</p>
    <label className="mt-4 block text-sm" htmlFor="resume-file">Resume file (PDF or image)</label>
    <input id="resume-file" type="file" accept="application/pdf,image/png,image/jpeg,image/webp,.pdf,.png,.jpg,.jpeg,.webp" disabled={busy || cooldown.remaining > 0} className="mt-2 block w-full text-sm" onChange={event => { const file = event.target.files?.[0]; event.target.value = ''; chooseFile(file) }} />
    {imageFile && <div className="mt-4 rounded-lg border border-amber-300/20 p-3"><p className="break-words text-sm text-slate-300">Selected image: {imageFile.name}</p><p className="mt-2 text-sm leading-relaxed text-amber-100">Extracting sends this image to Google Gemini to read its text. Google’s free-tier terms may allow it to be used to improve products. Crop out contact details or sensitive information first. The app does not save the image; you will review the extracted text next.</p><button type="button" className="secondary mt-3" disabled={busy || cooldown.remaining > 0} onClick={() => void upload(imageFile)}>Extract image with Gemini</button><button type="button" className="secondary ml-2 mt-3" disabled={busy} onClick={() => setImageFile(null)}>Cancel image</button></div>}
    {cooldown.remaining > 0 && <p role="status" className="mt-3 text-sm text-amber-200">Wait {cooldown.remaining}s before another extraction.</p>}
    {busy && <p role="status" className="mt-3 text-sm text-violet-200">Extracting text. The free backend may need a moment to wake up…</p>}
    {error && <p role="alert" className="mt-3 text-sm text-red-200">{error}</p>}
    {notice && <p role="status" className="mt-3 text-sm text-amber-200">{notice}</p>}
    <label htmlFor="resume-text" className="mt-4 block text-sm font-semibold">Resume text to use</label>
    <textarea id="resume-text" rows={5} maxLength={4000} disabled={busy} value={value.resume_text || ''} onChange={e => onChange({resume_text: e.target.value})} placeholder="Relevant skills, projects, coursework and experience…" />
    <p className="text-right text-xs text-slate-400">{(value.resume_text || '').length} / 4,000</p>
    <label htmlFor="job-description" className="mt-4 block text-sm font-semibold">Job description</label>
    <textarea id="job-description" rows={4} maxLength={3000} disabled={busy} value={value.job_description || ''} onChange={e => onChange({job_description: e.target.value})} placeholder="Paste the role’s responsibilities and requirements…" />
    <p className="text-right text-xs text-slate-400">{(value.job_description || '').length} / 3,000</p>
    {(value.resume_text?.trim() || value.job_description?.trim()) && <>
      <p className="mt-3 text-sm leading-relaxed text-amber-100">Starting sends this reviewed text to the configured AI provider and saves it privately with the interview for follow-up questions. Uploaded files are discarded after extraction. Text is not automatically anonymized. On Gemini’s free tier, Google may use submitted content to improve its products.</p>
      <label className="mt-4 flex items-start gap-3 text-sm"><input type="checkbox" className="mt-1" checked={reviewed} disabled={busy || Boolean(imageFile)} onChange={e => onReview(e.target.checked)} />I reviewed the text and want to use it for this interview.</label>
    </>}
    <button type="button" className="secondary mt-4" disabled={busy} onClick={() => { onChange({resume_text: '', job_description: ''}); setNotice(''); setError(''); setImageFile(null) }}>Clear resume and job text</button>
  </section>
}
