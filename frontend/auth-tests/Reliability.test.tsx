// @vitest-environment jsdom
import {afterEach,beforeEach,expect,it,vi} from 'vitest'
import {act,cleanup,fireEvent,render,screen,waitFor,renderHook} from '@testing-library/react'
import {InterviewRoom} from '../src/InterviewRoom'
import {useAnswerDraft,clearAccountDrafts} from '../src/drafts'
import {useSlowRequest} from '../src/reliability'
import type {Session} from '../src/types'
const mocks=vi.hoisted(()=>({api:vi.fn()}))
vi.mock('../src/api',async(importOriginal)=>{
    const actual=await importOriginal<typeof import('../src/api')>()
    return {...actual,api:mocks.api}
})
vi.mock('../src/useVoice',()=>({useVoice:()=>({phase:'idle',transcribing:false,speaking:false,canSpeak:false,canRecord:false,server:'unavailable',retryAvailable:false,error:'',pause:vi.fn(),checkServer:vi.fn()})}))
const session={id:'interview-a',created_at:'2026-11-29T00:00:00Z',role:'Software Engineer',topic:'Python',difficulty:'Beginner',question_count:3,question_number:1,question:'Explain a stack.',model:'gemini-3.5-flash-lite',status:'awaiting_answer',history:[],summary:null} as Session
beforeEach(()=>{vi.clearAllMocks();sessionStorage.clear()})
afterEach(()=>{cleanup();vi.useRealTimers()})
it('keeps drafts across remounts, isolates accounts, and clears only the signed-out account',()=>{
    const first=renderHook(()=>useAnswerDraft('user-a','session',1))
    act(()=>first.result.current.setAnswer('Private draft'))
    first.unmount()
    const restored=renderHook(()=>useAnswerDraft('user-a','session',1))
    expect(restored.result.current.answer).toBe('Private draft')
    const other=renderHook(()=>useAnswerDraft('user-b','session',1))
    expect(other.result.current.answer).toBe('')
    act(()=>other.result.current.setAnswer('Other draft'))
    clearAccountDrafts('user-a')
    expect(sessionStorage.getItem('interviewai-answer:user-a:session:1')).toBeNull()
    expect(sessionStorage.getItem('interviewai-answer:user-b:session:1')).toBe('Other draft')
})
it('retains typed answers on a failed POST and recovers saved state with GET only',async()=>{
    const update=vi.fn()
    mocks.api.mockRejectedValueOnce(new Error('Request timed out.')).mockResolvedValueOnce(session)
    render(<InterviewRoom session={session} onUpdate={update} persistent accountId="user-a"/>)
    fireEvent.change(screen.getByLabelText('Your answer'),{target:{value:'A stack uses LIFO.'}})
    fireEvent.click(screen.getByRole('button',{name:'Submit answer'}))
    await screen.findByRole('alert')
    expect((screen.getByLabelText('Your answer') as HTMLTextAreaElement).value).toBe('A stack uses LIFO.')
    fireEvent.click(screen.getByRole('button',{name:'Check saved progress'}))
    await waitFor(()=>expect(update).toHaveBeenCalledWith(session))
    expect(mocks.api.mock.calls.filter(call=>call[1]?.method==='POST')).toHaveLength(1)
    expect(mocks.api.mock.calls[1][0]).toBe('/api/interviews/interview-a')
    expect(sessionStorage.getItem('interviewai-answer:user-a:interview-a:1')).toBe('A stack uses LIFO.')
})
it('clears a draft only after a confirmed successful answer save',async()=>{
    mocks.api.mockResolvedValue({...session,status:'feedback'})
    render(<InterviewRoom session={session} onUpdate={vi.fn()} persistent accountId="user-a"/>)
    fireEvent.change(screen.getByLabelText('Your answer'),{target:{value:'Confirmed answer.'}})
    fireEvent.click(screen.getByRole('button',{name:'Submit answer'}))
    await waitFor(()=>expect(sessionStorage.getItem('interviewai-answer:user-a:interview-a:1')).toBeNull())
})
it('shows a delayed wake-up message only while the request is active',()=>{
    vi.useFakeTimers()
    const hook=renderHook(({active})=>useSlowRequest(active),{initialProps:{active:true}})
    expect(hook.result.current).toBe(false)
    act(()=>vi.advanceTimersByTime(8000))
    expect(hook.result.current).toBe(true)
    hook.rerender({active:false})
    expect(hook.result.current).toBe(false)
})

it('ignores a saved-progress response after leaving the interview', async () => {
    let resolveRecovery!: (value: Session) => void
    const pending = new Promise<Session>(resolve => { resolveRecovery = resolve })
    const update = vi.fn()
    mocks.api.mockRejectedValueOnce(new Error('Request timed out.')).mockReturnValueOnce(pending)
    const view = render(<InterviewRoom session={session} onUpdate={update} persistent accountId="user-a" />)
    fireEvent.change(screen.getByLabelText('Your answer'), {target: {value: 'Keep this draft.'}})
    fireEvent.click(screen.getByRole('button', {name: 'Submit answer'}))
    await screen.findByRole('alert')
    fireEvent.click(screen.getByRole('button', {name: 'Check saved progress'}))
    const signal = mocks.api.mock.calls[1][1].signal as AbortSignal
    view.unmount()
    expect(signal.aborted).toBe(true)
    await act(async () => { resolveRecovery({...session, history: [{question_number: 1}] as Session['history']}) })
    expect(update).not.toHaveBeenCalled()
    expect(sessionStorage.getItem('interviewai-answer:user-a:interview-a:1')).toBe('Keep this draft.')
})

it('explains follow-ups and uses the existing next action without extra question slots',async()=>{
    const feedback={technical_accuracy:8,completeness:8,clarity:8,reasoning:8,score:8,strengths:['Clear.'],missing_concepts:[],suggestions:['Give an example.']}
    const saved={...session,status:'feedback' as const,history:[{question_number:1,question:session.question,answer:'A stack uses LIFO.',feedback}]}
    const next={...session,question_number:2,question:'Show a concrete LIFO example.',history:saved.history}
    mocks.api.mockResolvedValue(next)
    const update=vi.fn()
    render(<InterviewRoom session={saved} onUpdate={update} persistent accountId="user-a"/>)
    expect(screen.getByText(/Follow-ups count toward your selected question total/)).toBeTruthy()
    fireEvent.click(screen.getByRole('button',{name:'Next question'}))
    await waitFor(()=>expect(update).toHaveBeenCalledWith(next))
    expect(mocks.api).toHaveBeenCalledTimes(1)
    expect(mocks.api.mock.calls[0][0]).toBe('/api/interviews/interview-a/next')
    expect(JSON.parse(mocks.api.mock.calls[0][1].body)).toEqual({question_number:1})
})

it('confirms an unknown answer, keeps drafts on failure, and sends only one explicit submission',async()=>{
    mocks.api.mockRejectedValue(new Error('Offline.'))
    render(<InterviewRoom session={session} onUpdate={vi.fn()} persistent accountId="user-a" />)
    fireEvent.change(screen.getByLabelText('Your answer'),{target:{value:'My draft'}})
    fireEvent.click(screen.getByText('I don’t know this answer'))
    expect(mocks.api).not.toHaveBeenCalled()
    fireEvent.click(screen.getByText('Keep working'))
    expect((screen.getByLabelText('Your answer') as HTMLTextAreaElement).value).toBe('My draft')
    fireEvent.click(screen.getByText('I don’t know this answer'))
    fireEvent.click(screen.getByText('Submit “I don’t know”'))
    await screen.findByRole('alert')
    expect(mocks.api).toHaveBeenCalledTimes(1)
    expect(JSON.parse(mocks.api.mock.calls[0][1].body)).toEqual({question_number:1,answer:"I don't know."})
    expect((screen.getByLabelText('Your answer') as HTMLTextAreaElement).value).toBe('My draft')
})
it('submits with Ctrl+Enter only with a valid answer and prevents duplicate pending requests',async()=>{
    mocks.api.mockReturnValue(new Promise(()=>{}))
    render(<InterviewRoom session={session} onUpdate={vi.fn()} persistent />)
    const answer=screen.getByLabelText('Your answer')
    fireEvent.keyDown(answer,{key:'Enter',ctrlKey:true})
    expect(mocks.api).not.toHaveBeenCalled()
    fireEvent.change(answer,{target:{value:'A stack is LIFO.'}})
    fireEvent.keyDown(answer,{key:'Enter',ctrlKey:true})
    fireEvent.keyDown(answer,{key:'Enter',metaKey:true})
    expect(mocks.api).toHaveBeenCalledTimes(1)
})
