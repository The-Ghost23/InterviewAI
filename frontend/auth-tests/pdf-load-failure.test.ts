// @vitest-environment node
import {expect,it,vi} from 'vitest'
vi.mock('pdf-lib',()=>{throw new Error('Failed to fetch dynamically imported module: internal URL')})
import {buildInterviewPdf} from '../src/download'
it('explains how to recover from a failed PDF library load without exposing internal URLs',async()=>{
 await expect(buildInterviewPdf({format_version:1,exported_at:'now',interviews:[],pdf_parts:[]})).rejects.toThrow('The PDF tool could not load. Refresh this page')
})
