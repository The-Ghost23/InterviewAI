// @vitest-environment jsdom
import {lazy} from 'react'
import {afterEach, expect, it, vi} from 'vitest'
import {act, cleanup, render, screen} from '@testing-library/react'
import {LoadBoundary} from '../src/LoadBoundary'
afterEach(()=>{cleanup();vi.restoreAllMocks();sessionStorage.clear()})
it('shows a loading state until the requested screen is ready',async()=>{
 let resolve!: (value:{default:()=>React.ReactNode})=>void
 const Screen=lazy(()=>new Promise<{default:()=>React.ReactNode}>(done=>{resolve=done}))
 render(<LoadBoundary label="history"><Screen/></LoadBoundary>)
 expect(screen.getByRole('status').textContent).toBe('Opening history…')
 await act(async()=>resolve({default:()=> <h1>Saved interviews</h1>}))
 expect(screen.getByRole('heading').textContent).toBe('Saved interviews')
 expect(screen.queryByRole('status')).toBeNull()
})
it('contains a failed chunk without clearing drafts or automatically retrying',async()=>{
 vi.spyOn(console,'error').mockImplementation(()=>{})
 sessionStorage.setItem('interviewai-answer:owner:session:1','Keep my answer')
 const load=vi.fn().mockRejectedValue(new Error('Chunk unavailable'))
 const Screen=lazy(load)
 const view=render(<LoadBoundary key="history" label="history"><Screen/></LoadBoundary>)
 expect((await screen.findByRole('alert')).textContent).toContain('Could not open history')
 expect(screen.getByRole('button',{name:'Reload page'})).toBeTruthy()
 expect(load).toHaveBeenCalledTimes(1)
 expect(sessionStorage.getItem('interviewai-answer:owner:session:1')).toBe('Keep my answer')
 view.rerender(<LoadBoundary key="setup" label="practice"><h1>Practice</h1></LoadBoundary>)
 expect(screen.getByRole('heading').textContent).toBe('Practice')
 expect(screen.queryByRole('alert')).toBeNull()
})
