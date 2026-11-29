import { useEffect, useState } from 'react'
import { api } from './api'
import type { Preferences, StorageStatus } from './types'

const labels: Record<string, string> = { technical_accuracy: 'Technical accuracy', completeness: 'Completeness', clarity: 'Clarity', reasoning: 'Reasoning' }
type Recommendation = Preferences & { category: string; completed: number; average_score: number }
export type ProgressData = {
  scope: { limit: number; count: number; has_more: boolean }
  total_interviews: number; completed_interviews: number; in_progress_interviews: number
  answers_submitted: number; average_score: number | null; categories: Record<string, number | null>
  topics: { topic: string; completed: number; average_score: number; categories: Record<string, number> }[]
  trend: { id: string; created_at: string; topic: string; difficulty: string; score: number }[]
  recommendation: Recommendation | null
  comparison: { role: string; topic: string; difficulty: string; model: string; recent_average: number; previous_average: number; change: number; interviews_per_group: number } | null
}
const rating = (value: number | null) => value === null ? '—' : `${value.toFixed(1)} / 10`

export function Progress({ storage, onPractice }: { storage: StorageStatus; onPractice: (preferences: Preferences) => void }) {
  const [data, setData] = useState<ProgressData | null>(null)
  const [error, setError] = useState('')
  const [refresh, setRefresh] = useState(0)
  const [loading, setLoading] = useState(true)
  useEffect(() => {
    const controller = new AbortController()
    setLoading(true); setError('')
    api<ProgressData>('/api/progress', { signal: controller.signal })
      .then(value => { if (!controller.signal.aborted) setData(value) })
      .catch(err => { if (!controller.signal.aborted) setError(err instanceof Error ? err.message : 'Could not load progress.') })
      .finally(() => { if (!controller.signal.aborted) setLoading(false) })
    return () => controller.abort()
  }, [refresh])
  return <section className="py-10 md:py-14">
    <div className="mb-6 flex flex-wrap items-center justify-between gap-4"><div><p className="eyebrow">Your progress</p><h1 className="text-3xl font-semibold tracking-tight md:text-4xl">Find your next step.</h1></div><button className="secondary" disabled={loading} onClick={() => setRefresh(value => value + 1)}>Refresh progress</button></div>
    <p className="mb-6 max-w-3xl leading-relaxed text-slate-300">Scores are AI coaching estimates, not a validated measure of interview readiness. Averages use completed interviews with equal weight per interview. Topics, difficulty and questions can differ.</p>
    {storage.backend === 'memory' && <p className="mb-6 text-sm text-amber-200">Temporary storage: these statistics clear when the backend restarts or interviews expire.</p>}
    {loading ? <p className="panel" role="status">Loading progress…</p> : error ? <p className="panel text-red-200" role="alert">{error}</p> : data && <>
      <p className="mb-5 text-sm text-slate-400">{data.scope.has_more ? `Showing your latest ${data.scope.limit} interviews; older sessions are excluded.` : `Based on ${data.scope.count} saved ${data.scope.count === 1 ? 'interview' : 'interviews'}.`}</p>
      <dl className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">{[['Interviews started', data.total_interviews], ['Completed interviews', data.completed_interviews], ['Answers submitted', data.answers_submitted], ['Average coaching score', rating(data.average_score)]].map(([label, value]) => <div className="panel" key={label}><dt className="text-sm text-slate-300">{label}</dt><dd className="mt-3 text-3xl font-semibold">{value}</dd></div>)}</dl>
      {!data.completed_interviews ? <div className="panel mt-6"><h2 className="text-xl font-semibold">Build your first reference point.</h2><p className="mt-3 text-slate-300">Complete an interview to see score trends and topic suggestions. {data.in_progress_interviews ? 'You can resume your unfinished interviews from History.' : 'Start with a topic you want to practise.'}</p><a className="secondary mt-5 inline-block" href={data.in_progress_interviews ? '#history' : '#setup'}>{data.in_progress_interviews ? 'Open history' : 'Set up an interview'}</a></div> : <>
        <div className="mt-6 grid gap-6 lg:grid-cols-2"><section className="panel"><h2 className="text-xl font-semibold">Recent completed interviews</h2><p className="mt-2 text-sm text-slate-400">Up to ten sessions, ordered by when they started. Select a bar to review its report.</p><div className="mt-6 flex h-48 items-end gap-2 border-b border-white/20" aria-label="Recent interview coaching scores">{data.trend.map((item, index) => <a key={item.id} href={`#session/${item.id}`} aria-label={`Session ${index + 1}: ${item.topic}, ${item.difficulty}, score ${item.score} out of 10`} title={`${item.topic}: ${rating(item.score)}`} className="flex h-full min-w-0 flex-1 flex-col justify-end gap-2 text-center"><span className="text-xs text-violet-200">{item.score}</span><span className="block min-h-1 rounded-t bg-violet-400 hover:bg-violet-300" style={{ height: `${item.score * 14}px` }} /><span className="pb-2 text-xs text-slate-400">{index + 1}</span></a>)}</div>
        <details className="mt-4 text-sm"><summary className="cursor-pointer text-violet-200">View dates and scores</summary><ul className="mt-3 space-y-2 text-slate-300">{data.trend.map(item => <li key={item.id}><a href={`#session/${item.id}`} className="underline">{new Intl.DateTimeFormat('en-IN', { dateStyle: 'medium' }).format(new Date(item.created_at))} · {item.topic} · {item.difficulty} · {rating(item.score)}</a></li>)}</ul></details></section>
        <section className="panel"><h2 className="text-xl font-semibold">Coaching dimensions</h2><dl className="mt-6 space-y-5">{Object.entries(data.categories).map(([key, value]) => <div key={key}><div className="status-row"><dt>{labels[key] || key}</dt><dd>{rating(value)}</dd></div><div className="mt-2 h-2 overflow-hidden rounded-full bg-white/10"><div className="h-full bg-violet-400" style={{ width: `${(value ?? 0) * 10}%` }} /></div></div>)}</dl></section></div>
        <section className="panel mt-6"><h2 className="text-xl font-semibold">Practice by topic</h2><p className="mt-2 text-sm text-slate-400">Lower average scores appear first. Small samples and different difficulty levels can affect the comparison.</p><div className="mt-5 overflow-x-auto"><table className="w-full text-left text-sm"><thead><tr className="border-b border-white/15 text-slate-400"><th className="py-3 pr-4 font-medium">Topic</th><th className="py-3 pr-4 font-medium">Completed</th><th className="py-3 font-medium">Average score</th></tr></thead><tbody>{data.topics.map(item => <tr key={item.topic} className="border-b border-white/10"><th className="py-4 pr-4 font-medium">{item.topic}</th><td className="py-4 pr-4">{item.completed}</td><td className="py-4 text-violet-200">{rating(item.average_score)}</td></tr>)}</tbody></table></div></section>
        <div className="mt-6 grid gap-6 lg:grid-cols-2"><section className="panel"><p className="eyebrow">Suggested next practice</p>{data.recommendation && <><h2 className="text-xl font-semibold">Revisit {data.recommendation.topic}</h2><p className="mt-3 leading-relaxed text-slate-300">This topic has your lowest average in this view: {rating(data.recommendation.average_score)} across {data.recommendation.completed} completed {data.recommendation.completed === 1 ? 'interview' : 'interviews'}. Pay particular attention to {labels[data.recommendation.category]?.toLowerCase()} when answering.</p><button className="primary mt-5" onClick={() => { const item = data.recommendation!; onPractice({ role: item.role, topic: item.topic, difficulty: item.difficulty, question_count: item.question_count }) }}>Set up focused practice</button><p className="mt-3 text-sm text-slate-400">Review a three-question setup before starting. This does not start an interview automatically.</p></>}</section>
        <section className="panel"><h2 className="text-xl font-semibold">Compare similar sessions</h2>{data.comparison ? <><p className="mt-3 text-slate-300">{data.comparison.role} · {data.comparison.topic} · {data.comparison.difficulty}</p><p className="mt-2 text-sm text-slate-400">Same saved model: {data.comparison.model}. Three most recent completed sessions versus the previous three, ordered by start date.</p><dl className="mt-5 space-y-3"><div className="status-row"><dt>Recent three</dt><dd>{rating(data.comparison.recent_average)}</dd></div><div className="status-row"><dt>Previous three</dt><dd>{rating(data.comparison.previous_average)}</dd></div><div className="status-row"><dt>Score difference</dt><dd>{data.comparison.change > 0 ? '+' : ''}{data.comparison.change.toFixed(1)} points</dd></div></dl><p className="mt-4 text-sm text-slate-400">Different questions and AI variability can affect scores; a difference does not establish a change in ability.</p></> : <p className="mt-3 leading-relaxed text-slate-300">Complete six interviews with the same role, topic, difficulty and model as your most recent completed interview to compare two groups of three.</p>}</section></div>
      </>}
    </>}
  </section>
}
