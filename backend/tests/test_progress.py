from datetime import datetime, timedelta, timezone
from uuid import uuid4, UUID
from unittest.mock import AsyncMock
import pytest
from fastapi.testclient import TestClient
from app import main, provider
from app.auth import current_user
from app.progress import build_progress, session_row, CATEGORIES, LIMIT
from app.sessions import SessionStore, SessionRequest, Turn
from app.evaluation import Feedback

A=UUID('11111111-1111-4111-8111-111111111111')
B=uuid4()

def row(score=5,days=0,**changes):
    value=dict(id=uuid4(),created_at=datetime(2026,1,1,tzinfo=timezone.utc)+timedelta(days=days),
        role='Software Engineer',topic='Python',difficulty='Beginner',model='unchanged-model',
        status='completed',answered=3,score=score,categories={key:score for key in CATEGORIES})
    value.update(changes)
    return value


def test_empty_and_unfinished_sessions_have_no_fabricated_scores():
    assert build_progress([])['average_score'] is None
    data=build_progress([row(None,status='awaiting_answer',categories=None,answered=0)])
    assert data['total_interviews']==1 and data['completed_interviews']==0
    assert data['average_score'] is None and data['trend']==[]
    assert data['recommendation'] is None and data['comparison'] is None


def test_zero_score_is_valid_and_equal_weight_is_per_interview():
    data=build_progress([row(0,answered=1),row(10,answered=10,days=1)])
    assert data['average_score']==5 and data['answers_submitted']==11
    assert data['categories']['clarity']==5
    assert data['trend'][0]['score']==0


def test_partial_scores_do_not_enter_averages_or_suggestions():
    data=build_progress([row(8),row(None,status='feedback',categories=None,answered=1,topic='Algorithms')])
    assert data['average_score']==8 and data['in_progress_interviews']==1
    assert [item['topic'] for item in data['topics']]==['Python']
    assert data['answers_submitted']==4


def test_topic_suggestion_preserves_latest_role_level_without_starting_interview():
    data=build_progress([row(9,topic='DBMS'),row(2,days=1),row(4,days=2,role='Backend Engineer',difficulty='Advanced')])
    suggestion=data['recommendation']
    assert suggestion['topic']=='Python' and suggestion['average_score']==3
    assert suggestion['role']=='Backend Engineer' and suggestion['difficulty']=='Advanced'
    assert suggestion['question_count']==3 and suggestion['completed']==2


def test_comparison_requires_same_role_topic_difficulty_and_model():
    rows=[row(2,days=i) for i in range(3)]+[row(8,days=i) for i in range(3,6)]
    data=build_progress(rows)
    assert data['comparison']['change']==6
    assert data['comparison']['recent_average']==8
    for key in ['role','topic','difficulty','model']:
        changed=[dict(item) for item in rows]
        changed[0][key]='different'
        assert build_progress(changed)['comparison'] is None


def test_window_is_bounded_and_trend_is_chronological():
    data=build_progress([row(4,days=i) for i in range(LIMIT+5)])
    assert data['scope']=={'limit':200,'count':200,'has_more':True}
    assert data['total_interviews']==200 and len(data['trend'])==10
    assert data['trend'][0]['created_at'] < data['trend'][-1]['created_at']


def completed(store,owner,score):
    session=store.create(SessionRequest(question_count=1),'Explain a queue.','unchanged-model',owner)
    feedback=Feedback(**{key:score for key in CATEGORIES},strengths=['Example.'],missing_concepts=[],suggestions=['Practise.'])
    return store.save(session.model_copy(update={'status':'completed','history':(Turn(question_number=1,question=session.question,answer='Private answer should not be in progress.',feedback=feedback),)}))


def test_progress_api_is_private_and_never_calls_ai(monkeypatch):
    store=SessionStore();monkeypatch.setattr(main,'store',store)
    completed(store,A,3);completed(store,B,9)
    generate=AsyncMock();monkeypatch.setattr(provider,'generate_question',generate)
    with TestClient(main.app) as client:
        data=client.get('/api/progress').json()
        assert data['total_interviews']==1 and data['average_score']==3
        assert 'Private answer' not in str(data) and 'owner_id' not in str(data)
        main.app.dependency_overrides[current_user]=lambda:B
        assert client.get('/api/progress').json()['average_score']==9
        main.app.dependency_overrides.pop(current_user)
        assert client.get('/api/progress').status_code==401
    generate.assert_not_called()


def test_storage_failure_is_not_reported_as_empty_progress(monkeypatch):
    from app.database import StorageUnavailable
    store=SessionStore()
    def fail(*args):raise StorageUnavailable('Storage unavailable')
    store.progress_rows=fail;monkeypatch.setattr(main,'store',store)
    with TestClient(main.app) as client:assert client.get('/api/progress').status_code==503
