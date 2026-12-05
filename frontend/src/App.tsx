import { lazy, useEffect, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { LoadBoundary } from './LoadBoundary'
import { api, ApiError } from './api'
import type { Preferences, Session, StorageStatus } from './types'
import { useSlowRequest, useCooldown } from './reliability'
import { Usage } from './Usage'
import { ResumeContext } from './ResumeContext'

const History = lazy(() => import('./History').then(module => ({ default: module.History })))
const Progress = lazy(() => import('./Progress').then(module => ({ default: module.Progress })))
const InterviewRoom = lazy(() => import('./InterviewRoom').then(module => ({ default: module.InterviewRoom })))

type AIStatus = { status: string; model: string }
const defaults: Preferences = { role: 'Software Engineer', topic: 'Data Structures', difficulty: 'Beginner', question_count: 5 }

function App({ accountId = '' }: { accountId?: string }) {
  const [processing, setProcessing] = useState({ gemini_text: false, gemini_audio: false })
  const [storage, setStorage] = useState<StorageStatus>({ backend: 'unknown', persistent: false, ready: false })
  const [backend, setBackend] = useState('Checking')
  const [ai, setAI] = useState<AIStatus>({ status: 'checking', model: 'qwen3:4b' })
  const [preferences, setPreferences] = useState<Preferences>(defaults)
  const [contextReviewed, setContextReviewed] = useState(false)
  const [extracting, setExtracting] = useState(false)
  const hasContext = Boolean(preferences.resume_text?.trim() || preferences.job_description?.trim())
  const [session, setSession] = useState<Session | null>(null)
  const [route, setRoute] = useState(() => window.location.hash)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [restoring, setRestoring] = useState(false)
  const [checking, setChecking] = useState(false)
  const cooldown = useCooldown()
  const slow = useSlowRequest(busy || checking || restoring)
  const starting = useRef(false)
  const heading = useRef<HTMLHeadingElement>(null)
  const inRoom = route.startsWith('#session/')
  const inHistory = route === '#history'
  const inProgress = route === '#progress'

  async function checkStatus() {
    setChecking(true)
    await Promise.all([
      api<{ gemini_text: boolean; gemini_audio: boolean }>('/api/processing').then(setProcessing).catch(() => setProcessing({ gemini_text: false, gemini_audio: false })),
      api<{ status: string }>('/api/health').then(data => setBackend(data.status === 'ok' ? 'Connected' : 'Unavailable')).catch(() => setBackend('Unavailable')),
      api<StorageStatus>('/api/storage/status').then(setStorage).catch(() => setStorage({ backend: 'unknown', persistent: false, ready: false })),
      api<AIStatus>('/api/ai/status').then(setAI).catch(() => setAI({ status: 'unknown', model: 'qwen3:4b' })),
    ])
    setChecking(false)
  }

  useEffect(() => {
    void checkStatus()
    const onRoute = () => setRoute(window.location.hash)
    window.addEventListener('hashchange', onRoute)
    return () => window.removeEventListener('hashchange', onRoute)
  }, [])

  useEffect(() => {
    setError('')
    if (!route.startsWith('#session/')) {
      setSession(null)
      setRestoring(false)
      return
    }
    const controller = new AbortController()
    const id = route.slice('#session/'.length)
    setRestoring(true)
    setSession(null)
    api<Session>(`/api/interviews/${encodeURIComponent(id)}`, { signal: controller.signal })
      .then(data => { if (controller.signal.aborted) return; setSession(data); setPreferences({ role: data.role, topic: data.topic, difficulty: data.difficulty, question_count: data.question_count }) })
      .catch(err => { if (!controller.signal.aborted) setError(err instanceof Error ? err.message : 'Unable to reopen this interview.') })
      .finally(() => { if (!controller.signal.aborted) setRestoring(false) })
    return () => controller.abort()
  }, [route])

  useEffect(() => { if (session) heading.current?.focus() }, [session?.id, session?.question_number])

  async function startInterview(event: FormEvent) {
    event.preventDefault()
    if (starting.current || cooldown.remaining > 0 || extracting || (hasContext && !contextReviewed)) return
    starting.current = true
    setBusy(true)
    setError('')
    try {
      const data = await api<Session>('/api/interviews', {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(preferences),
      })
      window.location.hash = `session/${data.id}`
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to start your interview. Please retry.')
      if (err instanceof ApiError && err.status === 429) cooldown.wait(err.retryAfterSeconds || 60)
    } finally {
      starting.current = false
      setBusy(false)
      void checkStatus()
    }
  }

  function backToSetup() {
    setError('')
    window.location.hash = 'setup'
  }

  function focusPractice(value: Preferences) {
    setPreferences(value)
    setContextReviewed(false)
    backToSetup()
  }

  const ready = backend === 'Connected' && ai.status === 'ready' && storage.ready

  return (
    <main className="mx-auto max-w-6xl px-6 py-8 md:px-12 md:py-12">
      <header className="flex flex-wrap items-center justify-between gap-4 border-b border-white/10 pb-6">
        <a href="#setup" className="text-xl font-bold tracking-tight" aria-label="InterviewAI home">Interview<span className="text-violet-400">AI</span></a>
        <nav aria-label="Main navigation" className="flex items-center gap-4"><a href="#setup" aria-current={!inRoom && !inHistory && !inProgress ? 'page' : undefined} className="text-sm text-slate-300 hover:text-white">Practice</a><a href="#history" aria-current={inHistory ? 'page' : undefined} className="text-sm text-violet-200 hover:text-white">History</a><a href="#progress" aria-current={inProgress ? 'page' : undefined} className="text-sm text-violet-200 hover:text-white">Progress</a></nav>
      </header>
      {(processing.gemini_text || processing.gemini_audio) && <aside className="mt-6 rounded-xl border border-amber-300/20 bg-amber-300/5 p-4 text-sm leading-relaxed text-amber-100">{processing.gemini_text && processing.gemini_audio ? 'Your answers and voice recordings' : processing.gemini_audio ? 'Your voice recordings' : 'Your answers'} are sent to Google Gemini for processing. Google's free-tier terms allow this content to be used to improve its products. Avoid sensitive personal information. You can choose to type instead of recording. <a className="underline" href="https://ai.google.dev/gemini-api/terms" target="_blank" rel="noreferrer">Data-use terms</a></aside>}
      {slow && <p role="status" className="mt-5 rounded-xl bg-white/5 p-4 text-sm text-slate-300">This is taking longer than usual. The free backend may be waking up. Please keep this page open; no automatic resubmission will be made.</p>}
      <LoadBoundary key={route} label={inProgress ? 'progress' : inHistory ? 'interview history' : inRoom ? 'interview room' : 'practice setup'}>
      {inProgress ? <Progress storage={storage} onPractice={focusPractice} /> : inHistory ? <History storage={storage} accountId={accountId} /> : inRoom ? (
        <section className="py-10 md:py-14" aria-busy={restoring}>
          <div className="mb-8 flex flex-wrap items-center justify-between gap-4">
            <div><p className="eyebrow">Interview room</p><h1 ref={heading} tabIndex={-1} className="text-3xl font-semibold tracking-tight md:text-4xl">Take a breath. You’ve got this.</h1></div>
            <button type="button" className="secondary" onClick={backToSetup}>Back to setup</button>
          </div>
          {restoring && <p role="status" className="panel">Opening your interview…</p>}
          {error && <div role="alert" className="panel border-red-400/30 text-red-200">{error}<p className="mt-3 text-slate-300">If the interview is no longer available, return to setup or check your history.</p></div>}
          {session && !restoring && <InterviewRoom session={session} onUpdate={setSession} accountId={accountId} onPractice={focusPractice} persistent={storage.persistent && storage.ready} />}
        </section>
      ) : <>
        <section className="max-w-3xl py-10 md:py-14"><p className="mb-5 text-sm font-semibold uppercase tracking-widest text-violet-300">Make your next interview feel familiar</p><h1 className="text-4xl font-semibold leading-tight tracking-tight md:text-6xl">Your goal.<br /><span className="text-violet-300">Your practice session.</span></h1><p className="mt-6 max-w-xl text-lg leading-relaxed text-slate-300">Choose the role you’re working toward and a topic to sharpen. Your AI interviewer will meet you there.</p></section>
        <div className="grid gap-6 md:grid-cols-[1.25fr_1fr]">
          <section className="panel"><p className="eyebrow">Interview setup</p><h2 className="mb-6 text-2xl font-semibold">Set your focus</h2>
            <form onSubmit={startInterview}>
              <fieldset disabled={busy} className="space-y-5">
                <label htmlFor="role" className="block">Target role<select id="role" value={preferences.role} onChange={e => setPreferences(p => ({ ...p, role: e.target.value }))}>{['Software Engineer', 'Backend Engineer', 'Frontend Engineer', 'Full Stack Engineer', 'Data Engineer'].map(role => <option key={role}>{role}</option>)}</select></label>
                <label htmlFor="topic" className="block">Interview topic<select id="topic" value={preferences.topic} onChange={e => setPreferences(p => ({ ...p, topic: e.target.value }))}>{['Data Structures', 'Algorithms', 'Python', 'JavaScript', 'DBMS', 'OOP', 'Operating Systems', 'Computer Networks'].map(topic => <option key={topic}>{topic}</option>)}</select></label>
                <label htmlFor="practice-focus" className="block">Practice focus (optional)<textarea id="practice-focus" value={preferences.practice_focus || ''} maxLength={240} rows={2} onChange={e => setPreferences(previous => ({ ...previous, practice_focus: e.target.value }))} placeholder="A concept or coaching suggestion to practise…" /><span className="mt-2 block text-sm text-slate-400">The first question targets this focus. Later questions may broaden if you cannot answer. Keep it to a technical concept; { (preferences.practice_focus || '').length } / 240 characters.</span></label>
                <label htmlFor="difficulty" className="block">Difficulty<select id="difficulty" value={preferences.difficulty} onChange={e => setPreferences(p => ({ ...p, difficulty: e.target.value }))}><option>Beginner</option><option>Intermediate</option><option>Advanced</option></select></label>
                <label htmlFor="question-count" className="block">Number of questions<select id="question-count" value={preferences.question_count} onChange={e => setPreferences(p => ({ ...p, question_count: Number(e.target.value) }))}><option value={3}>3 questions · Quick practice</option><option value={5}>5 questions · Focused session</option><option value={10}>10 questions · Deep practice</option></select></label>
                <p className="text-sm leading-relaxed text-slate-400">Answer in your own words, get coaching feedback, and practise focused follow-ups between new concepts. Follow-ups are included in your selected question count. Recent saved interviews help vary concepts at this difficulty; a practice focus lets you revisit a specific skill.</p>
                <ResumeContext value={preferences} reviewed={contextReviewed} onReview={setContextReviewed} onBusy={setExtracting} onChange={patch => { setPreferences(previous => ({ ...previous, ...patch })); setContextReviewed(false) }} />
                {hasContext && !contextReviewed && <p className="text-sm text-amber-200">Review the resume/job text and confirm above to start a tailored interview.</p>}
                <button className="primary w-full" disabled={busy || checking || extracting || !ready || cooldown.remaining > 0 || (hasContext && !contextReviewed)}>{busy ? 'Preparing your first question…' : cooldown.remaining > 0 ? `Try again in ${cooldown.remaining}s` : 'Start interview'}</button>
              </fieldset>
            </form>
            <div aria-live="polite" className="mt-5">{busy && <p role="status" className="text-slate-300">Your interviewer is preparing. Loading the model for the first time may take a moment.</p>}{error && <p role="alert" className="rounded-xl bg-red-950/60 p-4 text-red-200">{error}<a href="#history" className="mt-3 block underline">Check History before starting again; the first request may have finished.</a></p>}</div>
          </section>
          <aside className="space-y-6"><Usage /><section className="panel"><p className="eyebrow">Session preview</p><h2 className="mb-5 text-2xl font-semibold">A clear place to begin</h2><dl className="space-y-4"><div className="status-row"><dt>Your role</dt><dd>{preferences.role}</dd></div><div className="status-row"><dt>Your focus</dt><dd>{preferences.topic}</dd></div><div className="status-row"><dt>Your level</dt><dd>{preferences.difficulty}</dd></div><div className="status-row"><dt>Your plan</dt><dd>{preferences.question_count} questions</dd></div></dl></section>
            <section className="panel" aria-live="polite"><p className="eyebrow">Connection</p><h2 className="mb-5 text-xl font-semibold">Ready when you are</h2><dl className="space-y-4"><div className="status-row"><dt>Interview service</dt><dd>{backend}</dd></div><div className="status-row"><dt>AI service</dt><dd className="capitalize">{ai.status}</dd></div><div className="status-row"><dt>Interview storage</dt><dd>{storage.ready ? storage.persistent ? 'Supabase connected' : 'Temporary memory' : 'Unavailable'}</dd></div></dl>
              {backend === 'Unavailable' ? <p className="mt-4 text-amber-200">The interview service is unavailable. Start the backend, then check again.</p> : ai.status === 'missing' ? <p className="mt-4 text-amber-200">The configured AI model is unavailable. Check the model setup, then try again.</p> : ai.status === 'unavailable' ? <p className="mt-4 text-amber-200">The AI service is unavailable. Check the service connection, then try again.</p> : null}
              {storage.backend === 'memory' && <p className="mt-4 text-sm leading-relaxed text-amber-200">Supabase is not connected yet. Interviews remain temporary until the backend database connection is configured.</p>}
              {!storage.ready && backend === 'Connected' && <p className="mt-4 text-sm text-amber-200">Interview storage is unavailable. Check the backend connection and migrations, then check again.</p>}
              <button type="button" onClick={() => void checkStatus()} disabled={checking || busy} className="secondary mt-6">{checking ? 'Checking…' : 'Check connection'}</button>
            </section>
          </aside>
        </div>
      </>}
      </LoadBoundary>
      <footer className="mt-10 border-t border-white/10 pt-6 text-sm text-slate-400">AI feedback · Optional voice answers</footer>
    </main>
  )
}
export default App
