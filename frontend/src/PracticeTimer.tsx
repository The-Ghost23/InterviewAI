import { useEffect, useState } from 'react'

// Expiry never submits an answer or calls an API.
export function PracticeTimer({ questionNumber, answered }: { questionNumber: number; answered: boolean }) {
  const [minutes, setMinutes] = useState(3)
  const [enabled, setEnabled] = useState(false)
  return <section className="voice-panel mt-5" aria-label="Optional practice timer">
    <label className="flex items-center gap-3"><input type="checkbox" checked={enabled} onChange={event => setEnabled(event.target.checked)} />Optional practice timer</label>
    {enabled && <>
      <label className="mt-3 block">Time per question<select value={minutes} onChange={event => setMinutes(Number(event.target.value))}>{[1, 2, 3, 5].map(value => <option key={value} value={value}>{value} {value === 1 ? 'minute' : 'minutes'}</option>)}</select></label>
      <Countdown key={`${questionNumber}:${minutes}`} seconds={minutes * 60} answered={answered} />
      <p className="mt-2 text-sm text-slate-400">Start when ready. The timer continues in the background until paused. It resets for each question and never submits automatically.</p>
    </>}
  </section>
}
function Countdown({ seconds, answered }: { seconds: number; answered: boolean }) {
  const [remaining, setRemaining] = useState(seconds)
  const [deadline, setDeadline] = useState<number | null>(null)
  useEffect(() => {
    if (deadline === null || answered || remaining === 0) return
    const interval = window.setInterval(() => setRemaining(Math.max(0, Math.ceil((deadline - Date.now()) / 1000))), 1000)
    return () => window.clearInterval(interval)
  }, [deadline, answered, remaining])
  const running = deadline !== null && remaining > 0 && !answered
  return <>
    <p role="timer" aria-label="Time remaining" aria-live="off" className="mt-3 text-2xl tabular-nums">{Math.floor(remaining / 60)}:{String(remaining % 60).padStart(2, '0')}</p>
    <div className="mt-3 flex flex-wrap gap-3">
      <button type="button" className="secondary" disabled={answered || remaining === 0} onClick={() => {
        if (running) { setRemaining(Math.max(0, Math.ceil((deadline! - Date.now()) / 1000))); setDeadline(null) }
        else setDeadline(Date.now() + remaining * 1000)
      }}>{running ? 'Pause timer' : 'Start timer'}</button>
      <button type="button" className="secondary" disabled={answered} onClick={() => { setDeadline(null); setRemaining(seconds) }}>Reset timer</button>
    </div>
    {remaining === 0 && <p role="status" className="mt-3 text-amber-200">Practice time is up. Take the time you need; your answer has not been submitted.</p>}
  </>
}
