import type { Session } from './types'
type ExportData = { format_version: number; exported_at: string; interviews: Session[]; pdf_parts: string[]; session_id?: string }
export async function buildInterviewPdf(value: ExportData, signal?: AbortSignal) {
  let library: typeof import('pdf-lib')
  try { library = await import('pdf-lib') }
  catch { throw new Error('The PDF tool could not load. Refresh this page, then try the PDF download again. No file was saved.') }
  const { PDFDocument, StandardFonts, rgb } = library
  const check = () => { if (signal?.aborted) throw new DOMException('Download cancelled', 'AbortError') }
  check()
  const result = await PDFDocument.create()
  for (const encoded of value.pdf_parts) {
    check()
    const source = await PDFDocument.load(encoded)
    const pages = await result.copyPages(source, source.getPageIndices())
    for (const page of pages) result.addPage(page)
  }
  if (!result.getPageCount()) throw new Error('The PDF report was empty. Try the download again.')
  const font = await result.embedFont(StandardFonts.Helvetica)
  const pages = result.getPages()
  pages.forEach((page,index) => { check(); page.drawText(`${index + 1} / ${pages.length}`, { x: page.getWidth() - 75, y: 25, size: 8, font, color: rgb(.32,.38,.46) }) })
  result.setTitle(value.session_id ? 'InterviewAI - Interview review' : 'InterviewAI - Interview history')
  result.setAuthor('InterviewAI')
  await result.attach(new TextEncoder().encode(JSON.stringify({format_version:value.format_version,exported_at:value.exported_at,interviews:value.interviews},null,2)), 'interviewai-data.json', { mimeType: 'application/json', description: 'Original interview data with exact text' })
  const bytes = await result.save()
  check()
  return bytes
}
export async function downloadInterviewData(value: ExportData, signal?: AbortSignal) {
  const bytes = await buildInterviewPdf(value, signal)
  if (signal?.aborted) throw new DOMException('Download cancelled', 'AbortError')
  const blob = new Blob([new Uint8Array(bytes).buffer], { type: 'application/pdf' })
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  try {
    link.href = url
    link.download = `interviewai-data-${new Date().toISOString().slice(0, 10)}${value.session_id ? `-${value.session_id}` : ''}.pdf`
    document.body.append(link)
    link.click()
  } finally {
    link.remove()
    setTimeout(() => URL.revokeObjectURL(url), 1500)
  }
}
