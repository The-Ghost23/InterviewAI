// @vitest-environment jsdom
import {afterEach,beforeEach,expect,it,vi} from 'vitest'
import {act,cleanup,fireEvent,render,screen,waitFor} from '@testing-library/react'
import App from '../src/App'
import type {Session} from '../src/types'
const mocks=vi.hoisted(()=>({api:vi.fn(),download:vi.fn()}))
vi.mock('../src/api',async original=>({...await original<typeof import('../src/api')>(),api:mocks.api}))
vi.mock('../src/download',()=>({downloadInterviewData:mocks.download}))
vi.mock('../src/useVoice',()=>({useVoice:()=>({phase:'idle',transcribing:false,canSpeak:false,canRecord:false,server:'unavailable',error:'',pause:vi.fn()})}))
const saved={id:'saved-session',created_at:'2026-12-03T00:00:00Z',role:'Software Engineer',topic:'Python',difficulty:'Beginner',question_count:3,question_number:1,question:'Explain a stack.',model:'gemini-3.5-flash-lite',status:'awaiting_answer',history:[],summary:null} as Session
beforeEach(()=>{
 vi.clearAllMocks();sessionStorage.clear();window.history.replaceState({},'', '/#history')
 mocks.api.mockImplementation(async(path:string)=>{
  if(path==='/api/usage') return {persistent:true,minute:{used:0,limit:6,remaining:6},day:{used:0,limit:60,remaining:60},reset_timezone:'UTC'}
  if(path==='/api/processing') return {gemini_text:false,gemini_audio:false}
  if(path==='/api/health') return {status:'ok'}
  if(path==='/api/ai/status') return {status:'ready',model:saved.model}
  if(path==='/api/storage/status') return {backend:'supabase',persistent:true,ready:true}
  if(path.startsWith('/api/interviews?')) return {items:[{...saved,answered:0,score:null}],has_more:false}
  if(path==='/api/interviews/saved-session') return saved
  if(path.startsWith('/api/account/export?')) return {format_version:1,exported_at:'2026-12-03',interviews:[saved],pdf_base64:'synthetic-pdf',next_cursor:null}
  throw new Error(`Unexpected API: ${path}`)
 })
})
afterEach(()=>{cleanup();window.history.replaceState({},'', '/');sessionStorage.clear()})
it('opens lazy history, resumes the selected interview, and restores its draft without POSTs',async()=>{
 sessionStorage.setItem('interviewai-answer:owner:saved-session:1','My saved draft')
 render(<App accountId="owner"/>)
 const resume=await screen.findByRole('link',{name:'Resume interview'})
 await act(async()=>{window.location.hash=resume.getAttribute('href')!;window.dispatchEvent(new HashChangeEvent('hashchange'))})
 expect(await screen.findByText('Explain a stack.')).toBeTruthy()
 expect((screen.getByLabelText('Your answer') as HTMLTextAreaElement).value).toBe('My saved draft')
 expect(mocks.api.mock.calls.some(call=>call[1]?.method==='POST')).toBe(false)
})
it('exports a selected interview and all history through their distinct PDF actions',async()=>{
 render(<App accountId="owner"/>)
 fireEvent.click(await screen.findByRole('button',{name:'Download PDF: Software Engineer · Python'}))
 await waitFor(()=>expect(mocks.download).toHaveBeenCalledTimes(1))
 expect(mocks.download.mock.calls[0][0].session_id).toBe(saved.id)
 fireEvent.click(screen.getByRole('button',{name:'Download all interviews PDF'}))
 await waitFor(()=>expect(mocks.download).toHaveBeenCalledTimes(2))
 expect(mocks.api.mock.calls.some(call=>call[0]==='/api/account/export?format=pdf&session_id=saved-session')).toBe(true)
 expect(mocks.download.mock.calls[1][0].session_id).toBeUndefined()
})
it('starts a session, saves an answer, and advances through the lazy interview room',async()=>{
 window.history.replaceState({},'', '/#setup')
 const fallback=mocks.api.getMockImplementation()!
 const feedback={technical_accuracy:8,completeness:8,clarity:8,reasoning:8,score:8,strengths:['Clear.'],missing_concepts:[],suggestions:['Give an example.']}
 let server=saved
 mocks.api.mockImplementation(async(path:string,init?:RequestInit)=>{
  if(path==='/api/interviews' && init?.method==='POST') return server
  if(path==='/api/interviews/saved-session') return server
  if(path.endsWith('/answers')) {
   server={...server,status:'feedback',history:[{question_number:1,question:saved.question,answer:JSON.parse(init!.body as string).answer,feedback}]}
   return server
  }
  if(path.endsWith('/next')) {server={...server,status:'awaiting_answer',question_number:2,question:'Explain a queue.'};return server}
  return fallback(path,init)
 })
 render(<App accountId="owner"/>)
 const start=screen.getByRole('button',{name:'Start interview'}) as HTMLButtonElement
 await waitFor(()=>expect(start.disabled).toBe(false))
 fireEvent.click(start)
 await screen.findByText('Explain a stack.')
 fireEvent.change(screen.getByLabelText('Your answer'),{target:{value:'A stack uses LIFO.'}})
 fireEvent.click(screen.getByRole('button',{name:'Submit answer'}))
 await screen.findByText('Your submitted answer')
 fireEvent.click(screen.getByRole('button',{name:'Next question'}))
 await screen.findByText('Explain a queue.')
 expect(screen.getByText('Question 2 of 3')).toBeTruthy()
 expect(mocks.api.mock.calls.filter(call=>call[1]?.method==='POST')).toHaveLength(3)
 expect((screen.getByLabelText('Your answer') as HTMLTextAreaElement).value).toBe('')
})
it('ignores a late session restoration after navigating back to setup',async()=>{
 window.history.replaceState({},'', '/#session/saved-session')
 const fallback=mocks.api.getMockImplementation()!
 let resolve!: (value:Session)=>void
 mocks.api.mockImplementation((path:string,init?:RequestInit)=>path==='/api/interviews/saved-session'?new Promise<Session>(done=>{resolve=done}):fallback(path,init))
 render(<App accountId="owner"/>)
 await screen.findByText('Opening your interview…')
 await act(async()=>{window.location.hash='setup';window.dispatchEvent(new HashChangeEvent('hashchange'))})
 await screen.findByRole('button',{name:'Start interview'})
 await act(async()=>resolve(saved))
 expect(screen.queryByText('Explain a stack.')).toBeNull()
 expect(screen.getByRole('button',{name:'Start interview'})).toBeTruthy()
})
