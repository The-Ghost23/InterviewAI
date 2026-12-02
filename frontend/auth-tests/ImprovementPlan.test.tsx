// @vitest-environment jsdom
import {afterEach,beforeEach,expect,it,vi} from 'vitest'
import {cleanup,fireEvent,render,screen} from '@testing-library/react'
import {ImprovementPlan} from '../src/ImprovementPlan'
import App from '../src/App'
import {Progress} from '../src/Progress'
const mocks=vi.hoisted(()=>({api:vi.fn()}))
vi.mock('../src/api',async(importOriginal)=>({...await importOriginal<typeof import('../src/api')>(),api:mocks.api}))
vi.mock('../src/useVoice',()=>({useVoice:()=>({phase:'idle',transcribing:false,speaking:false,canSpeak:false,canRecord:false,server:'unavailable',retryAvailable:false,error:'',pause:vi.fn(),checkServer:vi.fn()})}))
const practice={role:'Backend Engineer',topic:'Data Structures',difficulty:'Beginner',question_count:3,practice_focus:'Explain FIFO order.'}
const plan={session_id:'completed-session',topic:'Data Structures',answered:1,basis:'missing_concepts',disclosure:'Saved coaching feedback may be imperfect.',strengths:[{note:'Clear definition.',evidence:[{question_number:1,question:'Explain FIFO.'}]}],tasks:[{id:1,observation:'Explain FIFO order.',basis:'missing_concepts',evidence:[{question_number:1,question:'Explain FIFO.'}],steps:['Review your answer.','Explain a concrete example.','Try focused practice.'],practice}]}
const feedback={technical_accuracy:4,completeness:4,clarity:4,reasoning:4,score:4,strengths:['Clear definition.'],missing_concepts:['Explain FIFO order.'],suggestions:['Use an example.']}
const session={id:'completed-session',created_at:'2026-12-02T00:00:00Z',role:'Backend Engineer',topic:'Data Structures',difficulty:'Beginner',question_count:1,question_number:1,question:'Explain FIFO.',model:'gemini-3.5-flash-lite',status:'completed',history:[{question_number:1,question:'Explain FIFO.',answer:'Private answer.',feedback}],summary:{answered:1,overall_score:4,category_scores:{technical_accuracy:4,completeness:4,clarity:4,reasoning:4},suggestions:['Use an example.']}}
const storage={backend:'memory',persistent:false,ready:true}
beforeEach(()=>{mocks.api.mockReset();window.location.hash='setup'})
afterEach(()=>cleanup())
it('links evidence and prefills practice without submitting anything',async()=>{
  mocks.api.mockResolvedValue(plan)
  const start=vi.fn(),review=vi.fn()
  render(<ImprovementPlan sessionId="completed-session" onPractice={start} onReview={review}/>)
  await screen.findByText('Explain FIFO order.')
  fireEvent.click(screen.getAllByRole('button',{name:'Review question 1'})[0])
  expect(review).toHaveBeenCalledWith(1)
  fireEvent.click(screen.getByRole('button',{name:'Set up practice for priority 1'}))
  expect(start).toHaveBeenCalledWith(practice)
  expect(mocks.api).toHaveBeenCalledTimes(1)
  expect(mocks.api.mock.calls[0][0]).toBe('/api/interviews/completed-session/plan')
  expect(mocks.api.mock.calls[0][1].method).toBeUndefined()
})
it('uses suggestion wording rather than inventing gaps when none were recorded',async()=>{
  mocks.api.mockResolvedValue({...plan,basis:'suggestions',strengths:[],tasks:[]})
  render(<ImprovementPlan sessionId="completed-session" onReview={vi.fn()}/>)
  expect(await screen.findByText(/rather than confirmed gaps/)).toBeTruthy()
  expect(screen.getByText(/No specific strengths were recorded/)).toBeTruthy()
  expect(screen.queryByRole('button',{name:'Set up practice for priority 1'})).toBeNull()
})
it('shows a retryable plan error while the interview report remains usable',async()=>{
  mocks.api.mockRejectedValueOnce(new Error('Storage unavailable')).mockResolvedValueOnce(plan)
  render(<ImprovementPlan sessionId="completed-session" onReview={vi.fn()}/>)
  expect((await screen.findByRole('alert')).textContent).toContain('Storage unavailable')
  fireEvent.click(screen.getByRole('button',{name:'Retry plan'}))
  await screen.findByText('Explain FIFO order.')
  expect(mocks.api).toHaveBeenCalledTimes(2)
})
it('ignores a late plan response after navigation',async()=>{
  let resolve!: (value:typeof plan)=>void
  mocks.api.mockReturnValue(new Promise(done=>{resolve=done}))
  const view=render(<ImprovementPlan sessionId="completed-session" onReview={vi.fn()}/>)
  const signal=mocks.api.mock.calls[0][1].signal as AbortSignal
  view.unmount();expect(signal.aborted).toBe(true)
  resolve(plan)
})
it('opens the source answer and fills an editable setup from the real report',async()=>{
  window.location.hash='session/completed-session'
  mocks.api.mockImplementation(async(path:string)=>{
    if(path==='/api/interviews/completed-session')return session
    if(path==='/api/interviews/completed-session/plan')return plan
    if(path==='/api/storage/status')return storage
    if(path==='/api/ai/status')return {status:'ready',model:'gemini-3.5-flash-lite'}
    if(path==='/api/processing')return {gemini_text:true,gemini_audio:true}
    if(path==='/api/usage')return {persistent:false,minute:{remaining:6,limit:6},day:{remaining:60,limit:60}}
    return {status:'ok'}
  })
  render(<App accountId="test-user"/>)
  await screen.findByRole('button',{name:'Set up practice for priority 1'})
  fireEvent.click(screen.getAllByRole('button',{name:'Review question 1'})[0])
  expect(screen.getByText('Question 1 · 4 / 10').closest('details')?.hasAttribute('open')).toBe(true)
  fireEvent.click(screen.getByRole('button',{name:'Set up practice for priority 1'}))
  const focus=await screen.findByLabelText(/Practice focus/)
  expect((focus as HTMLTextAreaElement).value).toBe('Explain FIFO order.')
  expect((screen.getByLabelText('Number of questions') as HTMLSelectElement).value).toBe('3')
  expect((screen.getByLabelText('Target role') as HTMLSelectElement).value).toBe('Backend Engineer')
  expect((screen.getByLabelText('Resume text to use') as HTMLTextAreaElement).value).toBe('')
  fireEvent.change(focus,{target:{value:'FIFO examples'}})
  expect((focus as HTMLTextAreaElement).value).toBe('FIFO examples')
  expect(mocks.api.mock.calls.some(call=>call[1]?.method==='POST')).toBe(false)
})
it('shows focused sessions in Progress including a real zero score and unfinished work',async()=>{
  mocks.api.mockResolvedValue({scope:{limit:200,count:2,has_more:false},total_interviews:2,completed_interviews:0,in_progress_interviews:2,answers_submitted:0,average_score:null,categories:{},topics:[],trend:[],recommendation:null,comparison:null,focused_interviews:2,focused_practice:[{id:'zero',topic:'Data Structures',focus:'FIFO',status:'completed',score:0},{id:'pending',topic:'Python',focus:'Generators',status:'awaiting_answer',score:null}]})
  render(<Progress storage={storage} onPractice={vi.fn()}/>)
  await screen.findByRole('heading',{name:'Focused practice'})
  expect(screen.getByText('Data Structures · 0.0 / 10')).toBeTruthy()
  expect(screen.getByRole('link',{name:'Resume focused session'}).getAttribute('href')).toBe('#session/pending')
  expect(screen.getByRole('link',{name:'Review focused session'}).getAttribute('href')).toBe('#session/zero')
})
