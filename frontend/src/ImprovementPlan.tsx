import { useEffect, useState } from 'react'
import { api } from './api'
import type { PlanEvidence, PracticePlan, Preferences } from './types'

type Props = { sessionId: string; onPractice?: (preferences: Preferences) => void; onReview: (number: number) => void }
export function ImprovementPlan({ sessionId, onPractice, onReview }: Props) {
  const [plan, setPlan] = useState<PracticePlan | null>(null)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)
  const [refresh, setRefresh] = useState(0)
  useEffect(() => {
    const controller = new AbortController()
    api<PracticePlan>(`/api/interviews/${encodeURIComponent(sessionId)}/plan`, { signal: controller.signal })
      .then(value => { if (!controller.signal.aborted) { if (!value || !Array.isArray(value.tasks) || !Array.isArray(value.strengths)) throw new Error('The plan response was incomplete. Try again.'); setPlan(value) } })
      .catch(failure => { if (!controller.signal.aborted) setError(failure instanceof Error ? failure.message : 'Could not load your plan.') })
      .finally(() => { if (!controller.signal.aborted) setLoading(false) })
    return () => controller.abort()
  }, [sessionId, refresh])
  function evidence(items: PlanEvidence[]) {
    return <div className="mt-3 flex flex-wrap gap-2">{items.map(item => <button type="button" key={item.question_number} className="secondary text-sm" title={item.question} onClick={() => onReview(item.question_number)}>Review question {item.question_number}</button>)}</div>
  }
  return <section className="mt-8 border-t border-white/10 pt-6" aria-label="Personal improvement plan">
    <p className="eyebrow">Your improvement plan</p><h3 className="text-2xl font-semibold">Turn feedback into practice.</h3>
    <p className="mt-3 text-sm leading-relaxed text-slate-400">Built from this interview’s saved coaching feedback. Opening this plan uses no model request. Check each note against your answer before relying on it.</p>
    {loading ? <p role="status" className="mt-4 text-slate-300">Loading your practice plan…</p> : error ? <div className="mt-4"><p role="alert" className="text-amber-200">{error}</p><button type="button" className="secondary mt-3" onClick={() => { setError(''); setLoading(true); setRefresh(old => old + 1) }}>Retry plan</button></div> : plan && <>
      <div className="mt-5"><h4 className="font-semibold text-violet-200">Strengths noted in your answers</h4>{plan.strengths.length ? plan.strengths.map((item,index) => <div className="mt-3 rounded-xl bg-white/5 p-4" key={index}><p className="break-words text-slate-300">{item.note}</p>{evidence(item.evidence)}</div>) : <p className="mt-2 text-sm text-slate-400">No specific strengths were recorded. You can still review your answers below.</p>}</div>
      <h4 className="mt-6 font-semibold text-violet-200">Your next practice priorities</h4>
      {plan.basis === 'suggestions' && <p className="mt-2 text-sm text-slate-400">No missing concepts were recorded. These are suggestions for extending practice, rather than confirmed gaps.</p>}
      {plan.tasks.length ? plan.tasks.map(task => <article key={task.id} className="mt-4 rounded-xl border border-violet-300/20 bg-violet-300/5 p-5"><p className="text-xs font-semibold uppercase tracking-widest text-violet-300">Priority {task.id} · {task.basis === 'missing_concepts' ? 'From missing-concept feedback' : 'From a coaching suggestion'}</p><h5 className="mt-3 break-words font-semibold text-slate-100">{task.observation}</h5>{evidence(task.evidence)}<ol className="mt-4 list-decimal space-y-2 pl-5 text-sm leading-relaxed text-slate-300">{task.steps.map(step => <li key={step}>{step}</li>)}</ol>{onPractice && <button type="button" className="primary mt-5" onClick={() => onPractice(task.practice)}>Set up practice for priority {task.id}</button>}<p className="mt-3 text-xs leading-relaxed text-slate-400">Review an editable three-question setup before starting. Resume and job text are not copied into the new session.</p></article>) : <p className="mt-3 text-slate-400">No practice notes were recorded. Review your answers or choose another topic.</p>}
      <p className="mt-5 text-sm leading-relaxed text-slate-400">{plan.disclosure}</p><a href="#progress" className="secondary mt-4 inline-block">Track focused practice in Progress</a>
    </>}
  </section>
}
