"""Readable paginated PDF reports from already-authorized interview records."""
from io import BytesIO
from pathlib import Path
from xml.sax.saxutils import escape
import reportlab
from reportlab.lib import colors
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import SimpleDocTemplate, Paragraph, PageBreak, Table, TableStyle
from .improvement import build_plan

FONT_DIR = Path(reportlab.__file__).parent / 'fonts'
pdfmetrics.registerFont(TTFont('ExportRegular', str(FONT_DIR / 'Vera.ttf')))
pdfmetrics.registerFont(TTFont('ExportBold', str(FONT_DIR / 'VeraBd.ttf')))


def build_pdf(sessions, exported_at, single=False):
    output = BytesIO()
    styles = {
        'body': ParagraphStyle('body',fontName='ExportRegular',fontSize=9,leading=14,spaceAfter=7,splitLongWords=True),
        'small': ParagraphStyle('small',fontName='ExportRegular',fontSize=8,leading=11,textColor=colors.HexColor('#526075'),spaceAfter=7),
        'title': ParagraphStyle('title',fontName='ExportBold',fontSize=23,leading=29,spaceAfter=12,keepWithNext=True),
        'heading': ParagraphStyle('heading',fontName='ExportBold',fontSize=13,leading=19,spaceBefore=14,spaceAfter=8,keepWithNext=True),
        'label': ParagraphStyle('label',fontName='ExportBold',fontSize=9,leading=14,spaceAfter=5,keepWithNext=True),
    }
    unsupported = set()
    chars = pdfmetrics.getFont('ExportRegular').face.charToGlyph
    def text(value):
        cleaned = ''.join(c if c in '\n\t' or (ord(c)>=32 and ord(c) in chars) else f'[U+{ord(c):04X}]' for c in str(value))
        unsupported.update(c for c in str(value) if ord(c)>=32 and ord(c) not in chars)
        return escape(cleaned).replace('\n','<br/>')
    def p(value,style='body'):return Paragraph(text(value),styles[style])
    def body(value):
        # Small paragraphs let labels stay with their first lines without moving
        # an entire long answer to the next page.
        remaining = str(value)
        chunks = []
        while len(remaining) > 900:
            cut = remaining.rfind(' ', 0, 900)
            if cut < 200: cut = 900
            chunks.append(remaining[:cut]); remaining = remaining[cut:].lstrip()
        chunks.append(remaining)
        return [p(chunk) for chunk in chunks]

    story=[]
    story.extend([p('InterviewAI - Interview review' if single else 'InterviewAI - Interview history','title'),p('Private export. Includes saved answers and reviewed resume/job text.','small'),p('Exported: '+exported_at.isoformat(timespec='seconds'),'small')])
    if not sessions:story.append(p('No saved interviews were available for this export.'))
    for index,session in enumerate(sessions):
        if index:story.append(PageBreak())
        story.extend([p(session.role,'heading'),p(f'{session.topic} | {session.difficulty} | {session.status.replace("_"," ")}'),p('Started: '+session.created_at.isoformat(timespec='minutes')+' | Interview: '+str(session.id),'small'),p(f'Answers submitted: {len(session.history)} of {session.question_count}')])
        if session.practice_focus:story.extend([p('Practice focus','label'),p(session.practice_focus)])
        summary=session.summary
        if summary:
            story.append(p(f'Overall coaching score: {summary["overall_score"]} / 10','heading'))
            rows=[[p(key.replace('_',' ').title(),'small'),p(str(value)+' / 10','small')] for key,value in summary['category_scores'].items()]
            table=Table(rows,colWidths=[330,145],hAlign='LEFT')
            table.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,-1),colors.HexColor('#F1F3F8')),('VALIGN',(0,0),(-1,-1),'TOP'),('LEFTPADDING',(0,0),(-1,-1),10),('TOPPADDING',(0,0),(-1,-1),7)]))
            story.append(table)
        for label,value in [('Reviewed resume text',session.resume_text),('Reviewed job description',session.job_description)]:
            if value:story.extend([p(label,'heading'),*body(value)])
        for turn in session.history:
            story.extend([p(f'Question {turn.question_number}','heading'),p(turn.question),p('Your answer','label'),*body(turn.answer),p(f'Coaching score: {turn.feedback.score} / 10','label')])
            story.append(p(' | '.join(f'{key.replace("_"," ")}: {getattr(turn.feedback,key)} / 10' for key in ['technical_accuracy','completeness','clarity','reasoning']),'small'))
            for label,notes in [('Strengths',turn.feedback.strengths),('Missing concepts',turn.feedback.missing_concepts),('Suggestions',turn.feedback.suggestions)]:
                story.append(p(label,'label'))
                for note in notes:story.append(p('- '+note))
                if not notes:story.append(p('None recorded.','small'))
        if session.status=='awaiting_answer':story.extend([p('Current unanswered question','heading'),p(session.question)])
        if session.status=='completed' and session.history:
            plan=build_plan(session);story.append(p('Improvement plan','heading'))
            for task in plan['tasks']:
                story.extend([p(f'Priority {task["id"]}: {task["observation"]}','label'),p('Source questions: '+', '.join(str(item['question_number']) for item in task['evidence']),'small')])
                for step in task['steps']:story.append(p('- '+step))
            story.append(p(plan['disclosure'],'small'))
        story.append(p('Scores and suggestions are AI coaching estimates, not a validated assessment.','small'))
    if unsupported:story.extend([p('Text rendering note','heading'),p('Characters not available in the embedded font are shown as Unicode identifiers such as [U+XXXX]. Exact original text is retained in the data attachment in the final downloaded PDF.','small')])
    def footer(canvas,doc):
        canvas.saveState();canvas.setFont('ExportRegular',7);canvas.setFillColor(colors.HexColor('#526075'));canvas.drawString(42,25,'InterviewAI - private interview export');canvas.restoreState()
    doc=SimpleDocTemplate(output,pagesize=A4,leftMargin=42,rightMargin=42,topMargin=40,bottomMargin=44,title='InterviewAI interview history',author='InterviewAI')
    doc.build(story,onFirstPage=footer,onLaterPages=footer)
    return output.getvalue()
