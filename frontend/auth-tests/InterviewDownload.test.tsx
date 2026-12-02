// @vitest-environment jsdom
import {afterEach,beforeEach,expect,it,vi} from 'vitest'
import {cleanup,fireEvent,render,screen,waitFor} from '@testing-library/react'
import {InterviewDownload} from '../src/InterviewDownload'
const mocks=vi.hoisted(()=>({api:vi.fn(),download:vi.fn()}))
vi.mock('../src/api',()=>({api:mocks.api}))
vi.mock('../src/download',()=>({downloadInterviewData:mocks.download}))
beforeEach(()=>{mocks.api.mockReset();mocks.download.mockReset()})
afterEach(cleanup)
it('requests only the selected interview and downloads a distinct review file',async()=>{
 mocks.api.mockResolvedValue({format_version:1,exported_at:'now',interviews:[{id:'selected'}],pdf_base64:'pdf-part'})
 render(<InterviewDownload id="selected" label="Engineer · Python" disabled={false} onBusy={vi.fn()}/>)
 fireEvent.click(screen.getByRole('button',{name:'Download PDF: Engineer · Python'}))
 await waitFor(()=>expect(mocks.download).toHaveBeenCalledOnce())
 expect(mocks.api.mock.calls[0][0]).toBe('/api/account/export?format=pdf&session_id=selected')
 expect(mocks.download.mock.calls[0][0].session_id).toBe('selected')
 expect(mocks.download.mock.calls[0][0].interviews).toEqual([{id:'selected'}])
})
it('never downloads a response containing the wrong or multiple interviews',async()=>{
 mocks.api.mockResolvedValue({format_version:1,exported_at:'now',interviews:[{id:'other'}],pdf_base64:'pdf-part'})
 render(<InterviewDownload id="selected" label="Engineer" disabled={false} onBusy={vi.fn()}/>)
 fireEvent.click(screen.getByRole('button',{name:'Download PDF: Engineer'}))
 expect((await screen.findByRole('alert')).textContent).toContain('selected interview report was incomplete')
 expect(mocks.download).not.toHaveBeenCalled()
})
it('aborts a selected download when leaving history',()=>{
 mocks.api.mockReturnValue(new Promise(()=>{}))
 const view=render(<InterviewDownload id="selected" label="Engineer" disabled={false} onBusy={vi.fn()}/>)
 fireEvent.click(screen.getByRole('button',{name:'Download PDF: Engineer'}))
 const signal=mocks.api.mock.calls[0][1].signal as AbortSignal
 view.unmount()
 expect(signal.aborted).toBe(true)
 expect(mocks.download).not.toHaveBeenCalled()
})
