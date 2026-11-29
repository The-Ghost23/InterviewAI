// @vitest-environment jsdom
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { Progress } from '../src/Progress'
import App from '../src/App'
const mocks=vi.hoisted(()=>({api:vi.fn()}))
vi.mock('../src/api',()=>({api:mocks.api}))
const storage={backend:'supabase',persistent:true,ready:true}
const empty={scope:{limit:200,count:0,has_more:false},total_interviews:0,completed_interviews:0,in_progress_interviews:0,
    answers_submitted:0,average_score:null,categories:{},topics:[],trend:[],recommendation:null,comparison:null}
const sample={...empty,scope:{limit:200,count:1,has_more:false},total_interviews:1,completed_interviews:1,answers_submitted:3,average_score:0,
    categories:{technical_accuracy:0,completeness:0,clarity:0,reasoning:0},
    topics:[{topic:'Python',completed:1,average_score:0,categories:{}}],
    trend:[{id:'sample',created_at:'2026-01-01T00:00:00Z',topic:'Python',difficulty:'Beginner',score:0}],
    recommendation:{role:'Backend Engineer',topic:'Python',difficulty:'Intermediate',question_count:3,category:'clarity',completed:1,average_score:0}}
beforeEach(()=>{vi.clearAllMocks();window.location.hash='';mocks.api.mockResolvedValue(empty)})
afterEach(cleanup)
it('shows an empty state without inventing a score or recommendation',async()=>{
    render(<Progress storage={storage} onPractice={vi.fn()}/>)
    await screen.findByText('Build your first reference point.')
    expect(screen.getByText('—')).toBeTruthy()
    expect(screen.queryByRole('button',{name:'Set up focused practice'})).toBeNull()
})
it('keeps zero ratings visible and offers review before focused practice',async()=>{
    mocks.api.mockResolvedValue(sample);const practice=vi.fn()
    render(<Progress storage={storage} onPractice={practice}/>)
    await screen.findByText('Revisit Python')
    expect(screen.getAllByText('0.0 / 10').length).toBeGreaterThan(0)
    expect(screen.getByRole('link',{name:/Session 1: Python/}).getAttribute('href')).toBe('#session/sample')
    fireEvent.click(screen.getByRole('button',{name:'Set up focused practice'}))
    expect(practice).toHaveBeenCalledWith({role:'Backend Engineer',topic:'Python',difficulty:'Intermediate',question_count:3})
})
it('shows errors and retries instead of reporting empty results',async()=>{
    mocks.api.mockRejectedValueOnce(new Error('Storage unavailable')).mockResolvedValue(empty)
    render(<Progress storage={storage} onPractice={vi.fn()}/>)
    expect((await screen.findByRole('alert')).textContent).toContain('Storage unavailable')
    fireEvent.click(screen.getByRole('button',{name:'Refresh progress'}))
    await screen.findByText('Build your first reference point.')
})
it('focused practice fills the actual setup form and never creates an interview',async()=>{
    window.location.hash='progress'
    mocks.api.mockImplementation(async(path:string)=>{
        if(path==='/api/progress')return sample
        if(path==='/api/storage/status')return storage
        if(path==='/api/ai/status')return {status:'ready',model:'gemini-3.5-flash-lite'}
        if(path==='/api/processing')return {gemini_text:false,gemini_audio:false}
        return {status:'ok'}
    })
    render(<App/>)
    fireEvent.click(await screen.findByRole('button',{name:'Set up focused practice'}))
    await waitFor(()=>expect((screen.getByLabelText('Target role') as HTMLSelectElement).value).toBe('Backend Engineer'))
    expect((screen.getByLabelText('Interview topic') as HTMLSelectElement).value).toBe('Python')
    expect((screen.getByLabelText('Difficulty') as HTMLSelectElement).value).toBe('Intermediate')
    expect((screen.getByLabelText('Number of questions') as HTMLSelectElement).value).toBe('3')
    expect(mocks.api.mock.calls.some(call=>call[1]?.method==='POST')).toBe(false)
})
