import base64
from datetime import datetime,timezone
from io import BytesIO
from unittest.mock import AsyncMock
from uuid import uuid4
from fastapi.testclient import TestClient
from pypdf import PdfReader
from app import main,provider
from app.pdf_export import build_pdf
from app.sessions import SessionStore
from test_improvement import completed


def text(data):return '\n'.join(page.extract_text() for page in PdfReader(BytesIO(data)).pages)


def test_pdf_includes_answers_context_scores_and_plan_without_markup_execution():
    session=completed(SessionStore())
    turn=session.history[0].model_copy(update={'answer':'Résumé café <script>not executable</script>'})
    session=session.model_copy(update={'history':(turn,)})
    data=build_pdf([session],datetime.now(timezone.utc));content=text(data)
    assert data.startswith(b'%PDF-')
    for expected in ['Résumé café','<script>not executable</script>','Private resume','Private role','FIFO order.','Improvement plan','Overall coaching score']:
        assert expected in content
    root=PdfReader(BytesIO(data)).trailer['/Root']
    assert '/OpenAction' not in root


def test_long_answers_wrap_across_pages_without_losing_the_end():
    session=completed(SessionStore())
    turn=session.history[0].model_copy(update={'answer':('A clear explanation with an example. '*150)+'END_OF_ANSWER'})
    data=build_pdf([session.model_copy(update={'history':(turn,)})],datetime.now(timezone.utc))
    assert len(PdfReader(BytesIO(data)).pages)>1
    assert 'END_OF_ANSWER' in text(data)


def test_empty_export_is_a_valid_readable_pdf():
    data=build_pdf([],datetime.now(timezone.utc))
    assert len(PdfReader(BytesIO(data)).pages)==1
    assert 'No saved interviews' in text(data)


def test_unsupported_characters_are_visible_identifiers_instead_of_blank_glyphs():
    session=completed(SessionStore()).model_copy(update={'resume_text':'Example: \U0001f680'})
    content=text(build_pdf([session],datetime.now(timezone.utc)))
    assert '[U+1F680]' in content and 'Text rendering note' in content


def test_pdf_export_is_owner_scoped_paginated_and_uses_no_model(monkeypatch):
    from test_data_controls import create,A
    own=create(main.store,A,True);other=create(main.store,uuid4(),True)
    main.store.save(other.model_copy(update={'resume_text':'OTHER_OWNER_MARKER'}))
    generate=AsyncMock();monkeypatch.setattr(provider,'generate_question',generate)
    with TestClient(main.app) as client:
        response=client.get('/api/account/export?format=pdf&limit=1')
        assert response.status_code==200 and response.headers['Cache-Control']=='no-store'
        page=response.json();content=text(base64.b64decode(page['pdf_base64']))
        assert len(page['interviews'])==1 and page['interviews'][0]['id']==str(own.id)
        assert 'Synthetic resume' in content and 'OTHER_OWNER_MARKER' not in content
        assert client.get('/api/usage').json()['day']['used']==0
        assert client.get('/api/account/export?format=invalid').status_code==422
    generate.assert_not_called()


def test_selected_interview_pdf_does_not_include_other_own_or_other_account_sessions():
    from test_data_controls import create,A,B
    selected=create(main.store,A,True)
    another=create(main.store,A,True);main.store.save(another.model_copy(update={'resume_text':'OTHER_INTERVIEW_MARKER'}))
    outsider=create(main.store,B,True)
    with TestClient(main.app) as client:
        response=client.get('/api/account/export',params={'format':'pdf','session_id':str(selected.id)})
        assert response.status_code==200
        data=response.json();content=text(base64.b64decode(data['pdf_base64']))
        assert len(data['interviews'])==1 and data['interviews'][0]['id']==str(selected.id)
        assert data['next_cursor'] is None
        assert 'InterviewAI - Interview review' in content and 'OTHER_INTERVIEW_MARKER' not in content
        assert client.get('/api/account/export',params={'format':'pdf','session_id':str(outsider.id)}).status_code==404
        assert client.get('/api/account/export',params={'format':'pdf','session_id':str(uuid4())}).status_code==404
        assert client.get('/api/usage').json()['day']['used']==0


def test_selected_unfinished_interview_shows_its_current_question():
    from test_data_controls import create,A
    selected=create(main.store,A)
    with TestClient(main.app) as client:
        data=client.get('/api/account/export',params={'format':'pdf','session_id':str(selected.id)}).json()
        content=text(base64.b64decode(data['pdf_base64']))
        assert 'Current unanswered question' in content and 'Explain FIFO.' in content
