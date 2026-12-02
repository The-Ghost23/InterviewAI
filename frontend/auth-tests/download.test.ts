// @vitest-environment node
import {expect,it} from 'vitest'
import {PDFDocument} from 'pdf-lib'
import {buildInterviewPdf} from '../src/download'
it('combines all report parts into one PDF in page order',async()=>{
 const first=await PDFDocument.create();first.addPage([300,400])
 const second=await PDFDocument.create();second.addPage([400,500]);second.addPage([500,600])
 const bytes=await buildInterviewPdf({format_version:1,exported_at:'2026-12-02',interviews:[],pdf_parts:[await first.saveAsBase64(),await second.saveAsBase64()]})
 const combined=await PDFDocument.load(bytes)
 expect(combined.getPageCount()).toBe(3)
 expect(combined.getPages().map(page=>page.getWidth())).toEqual([300,400,500])
 expect(combined.getTitle()).toBe('InterviewAI - Interview history')
 expect(combined.catalog.has((await import('pdf-lib')).PDFName.of('Names'))).toBe(true)
})
it('cancellation stops PDF creation before a download can occur',async()=>{
 const controller=new AbortController();controller.abort()
 await expect(buildInterviewPdf({format_version:1,exported_at:'now',interviews:[],pdf_parts:[]},controller.signal)).rejects.toThrow(/cancelled/)
})
it('fails instead of producing an incomplete PDF from a corrupt part',async()=>{
 await expect(buildInterviewPdf({format_version:1,exported_at:'now',interviews:[],pdf_parts:['corrupt']})).rejects.toThrow()
})
