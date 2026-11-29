// @vitest-environment jsdom
import {afterEach,beforeEach,expect,it,vi} from 'vitest'
import {cleanup,fireEvent,render,screen,waitFor} from '@testing-library/react'
import {useState} from 'react'
import {ResumeContext} from '../src/ResumeContext'
import App from '../src/App'
import type {Preferences} from '../src/types'
const mocks=vi.hoisted(()=>({api:vi.fn()}))
vi.mock('../src/api',async(importOriginal)=>({...await importOriginal<typeof import('../src/api')>(),api:mocks.api}))
function Harness(){
  const [value,setValue]=useState<Preferences>({role:'Engineer',topic:'Python',difficulty:'Beginner',question_count:3})
  const [reviewed,setReviewed]=useState(false)
  return <ResumeContext value={value} reviewed={reviewed} onReview={setReviewed} onBusy={()=>{}} onChange={patch=>{setValue(old=>({...old,...patch}));setReviewed(false)}} />
}
beforeEach(()=>vi.clearAllMocks())
afterEach(cleanup)
it('requires renewed review after edits and can remove all context',()=>{
  render(<Harness/>);
  fireEvent.change(screen.getByLabelText('Resume text to use'),{target:{value:'Built a queue project.'}})
  const checkbox=screen.getByRole('checkbox') as HTMLInputElement
  expect(checkbox.checked).toBe(false)
  fireEvent.click(checkbox);expect(checkbox.checked).toBe(true)
  fireEvent.change(screen.getByLabelText('Job description'),{target:{value:'Python developer'}})
  expect(checkbox.checked).toBe(false)
  fireEvent.click(screen.getByRole('button',{name:'Clear resume and job text'}))
  expect((screen.getByLabelText('Resume text to use') as HTMLTextAreaElement).value).toBe('')
  expect(screen.queryByRole('checkbox')).toBeNull()
  expect(mocks.api).not.toHaveBeenCalled()
})
it('extracts a PDF for editing without starting an interview',async()=>{
  mocks.api.mockResolvedValue({text:'Extracted Python project',truncated:true})
  render(<Harness/>);
  fireEvent.change(screen.getByLabelText('Resume file (PDF or image)'),{target:{files:[new File(['%PDF-test'],'resume.pdf',{type:'application/pdf'})]}})
  await waitFor(()=>expect((screen.getByLabelText('Resume text to use') as HTMLTextAreaElement).value).toBe('Extracted Python project'))
  expect(screen.getByRole('status').textContent).toContain('first 4,000')
  expect((screen.getByRole('checkbox') as HTMLInputElement).checked).toBe(false)
  expect(mocks.api).toHaveBeenCalledTimes(1)
  expect(mocks.api.mock.calls[0][0]).toBe('/api/resume/extract')
})
it('keeps pasted text when extraction fails',async()=>{
  mocks.api.mockRejectedValue(new Error('Scanned PDF: paste text instead.'))
  render(<Harness/>);
  fireEvent.change(screen.getByLabelText('Resume text to use'),{target:{value:'Keep my projects'}})
  fireEvent.change(screen.getByLabelText('Resume file (PDF or image)'),{target:{files:[new File(['%PDF-test'],'scan.pdf')]}})
  await screen.findByRole('alert')
  expect((screen.getByLabelText('Resume text to use') as HTMLTextAreaElement).value).toBe('Keep my projects')
})

it('blocks interview creation until context is reviewed, then sends the edited text',async()=>{
  window.location.hash='setup'
  mocks.api.mockImplementation(async(path:string,init?:RequestInit)=>{
    if(path==='/api/storage/status')return {backend:'memory',persistent:false,ready:true}
    if(path==='/api/ai/status')return {status:'ready',model:'gemini-3.5-flash-lite'}
    if(path==='/api/processing')return {gemini_text:true,gemini_audio:true}
    if(path==='/api/usage')return {persistent:false,minute:{remaining:6,limit:6},day:{remaining:60,limit:60}}
    if((path==='/api/interviews' && init?.method==='POST') || path==='/api/interviews/new-session')return {id:'new-session',created_at:'2026-11-29T00:00:00Z',role:'Engineer',topic:'Python',difficulty:'Beginner',question_count:3,question_number:1,question:'Explain your project.',model:'gemini-3.5-flash-lite',status:'awaiting_answer',history:[],summary:null}
    return {status:'ok'}
  })
  render(<App accountId="test-user"/>);
  const start=screen.getByRole('button',{name:'Start interview'})
  await waitFor(()=>expect((start as HTMLButtonElement).disabled).toBe(false))
  fireEvent.change(screen.getByLabelText('Resume text to use'),{target:{value:'Reviewed Python project'}})
  expect((start as HTMLButtonElement).disabled).toBe(true)
  expect(mocks.api.mock.calls.filter(call=>call[1]?.method==='POST')).toHaveLength(0)
  fireEvent.click(screen.getByRole('checkbox'))
  fireEvent.click(start)
  await waitFor(()=>expect(mocks.api.mock.calls.filter(call=>call[1]?.method==='POST')).toHaveLength(1))
  const post=mocks.api.mock.calls.find(call=>call[1]?.method==='POST')!
  expect(JSON.parse(post[1].body).resume_text).toBe('Reviewed Python project')
})

it('does not transmit an image until the Gemini extraction button is clicked',async()=>{
  mocks.api.mockResolvedValue({text:'Image resume text',truncated:false})
  render(<Harness/>);
  fireEvent.change(screen.getByLabelText('Resume file (PDF or image)'),{target:{files:[new File(['image'],'resume.png',{type:'image/png'})]}})
  expect(mocks.api).not.toHaveBeenCalled()
  expect(screen.getByText(/Extracting sends this image to Google Gemini/)).toBeTruthy()
  fireEvent.click(screen.getByRole('button',{name:'Extract image with Gemini'}))
  await waitFor(()=>expect((screen.getByLabelText('Resume text to use') as HTMLTextAreaElement).value).toBe('Image resume text'))
  expect(mocks.api.mock.calls[0][1].headers['Content-Type']).toBe('image/png')
  expect((screen.getByRole('checkbox') as HTMLInputElement).checked).toBe(false)
})
it('can cancel an image without transmitting it or losing existing text',()=>{
  render(<Harness/>);
  fireEvent.change(screen.getByLabelText('Resume text to use'),{target:{value:'Keep my project'}})
  fireEvent.change(screen.getByLabelText('Resume file (PDF or image)'),{target:{files:[new File(['image'],'resume.webp',{type:'image/webp'})]}})
  fireEvent.click(screen.getByRole('button',{name:'Cancel image'}))
  expect(mocks.api).not.toHaveBeenCalled()
  expect((screen.getByLabelText('Resume text to use') as HTMLTextAreaElement).value).toBe('Keep my project')
})
it('explains unsupported HEIC instead of uploading it',()=>{
  render(<Harness/>);
  fireEvent.change(screen.getByLabelText('Resume file (PDF or image)'),{target:{files:[new File(['image'],'resume.heic')]}})
  expect(screen.getByRole('alert').textContent).toContain('Export HEIC')
  expect(mocks.api).not.toHaveBeenCalled()
})

it('leaving during extraction aborts the upload and clears the parent busy state',async()=>{
  mocks.api.mockReturnValue(new Promise(()=>{}))
  const onBusy=vi.fn()
  const view=render(<ResumeContext value={{role:'Engineer',topic:'Python',difficulty:'Beginner',question_count:3}} onChange={vi.fn()} reviewed={false} onReview={vi.fn()} onBusy={onBusy}/>)
  fireEvent.change(screen.getByLabelText('Resume file (PDF or image)'),{target:{files:[new File(['%PDF-test'],'resume.pdf')]}})
  expect(onBusy).toHaveBeenLastCalledWith(true)
  const signal=mocks.api.mock.calls[0][1].signal as AbortSignal
  view.unmount()
  expect(signal.aborted).toBe(true)
  expect(onBusy).toHaveBeenLastCalledWith(false)
})
