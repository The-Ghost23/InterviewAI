import os
from datetime import datetime, timezone
from uuid import UUID, uuid4
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import AsyncMock
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete,select,update
from app import main,provider
from app.auth import current_user
from app.config import settings
from app.data_controls import encode_cursor
from app.database import DatabaseStore,RevisionConflict,make_database_engine,interviews,turns
from app.evaluation import Feedback
from app.sessions import SessionRequest,SessionStore,Turn
A=UUID('11111111-1111-4111-8111-111111111111')
B=UUID('22222222-2222-4222-8222-222222222222')


def create(store,owner=A,finished=False):
    session=store.create(SessionRequest(question_count=1,resume_text='Synthetic resume',job_description='Synthetic job',practice_focus='FIFO'),'Explain FIFO.','test-model',owner)
    if finished:
        feedback=Feedback(technical_accuracy=0,completeness=0,clarity=0,reasoning=0,strengths=[],missing_concepts=['FIFO'],suggestions=['Use an example.'])
        turn=Turn(question_number=1,question=session.question,answer='Synthetic answer.',feedback=feedback)
        session=store.save(session.model_copy(update={'status':'completed','history':(turn,)}))
    return session


def test_delete_and_clear_are_confirmed_owner_scoped_and_do_not_reset_usage(monkeypatch):
    own=create(main.store,finished=True);other=create(main.store,B)
    main.store.consume_usage(A)
    generate=AsyncMock();monkeypatch.setattr(provider,'generate_question',generate)
    with TestClient(main.app) as client:
        path=f'/api/interviews/{own.id}'
        assert client.request('DELETE',path,json={}).status_code==422
        assert client.request('DELETE',path,json={'confirmation':'delete'}).status_code==422
        assert client.get(path).status_code==200
        assert client.request('DELETE',f'/api/interviews/{other.id}',json={'confirmation':'DELETE'}).json()=={'deleted':False}
        assert main.store.get(other.id,B) is not None
        assert client.request('DELETE',path,json={'confirmation':'DELETE'}).json()=={'deleted':True}
        assert client.request('DELETE',path,json={'confirmation':'DELETE'}).json()=={'deleted':False}
        assert client.get(path).status_code==404 and client.get(path+'/plan').status_code==404
        assert client.get('/api/progress').json()['total_interviews']==0
        for _ in range(3):create(main.store)
        assert client.request('DELETE','/api/interviews',json={'confirmation':'DELETE'}).status_code==422
        assert client.request('DELETE','/api/interviews',json={'confirmation':'DELETE ALL'}).json()=={'deleted_count':3}
        assert client.request('DELETE','/api/interviews',json={'confirmation':'DELETE ALL'}).json()=={'deleted_count':0}
        assert main.store.get(other.id,B) is not None
        assert client.get('/api/usage').json()['day']['used']==1
    generate.assert_not_called()


@pytest.mark.parametrize('path,method,payload', [('/api/interviews','DELETE',{'confirmation':'DELETE ALL'}),('/api/interviews/11111111-1111-4111-8111-111111111111','DELETE',{'confirmation':'DELETE'}),('/api/account/export','GET',None)])
def test_data_controls_require_verified_sign_in(path,method,payload):
    main.app.dependency_overrides.pop(current_user)
    with TestClient(main.app) as client:
        assert client.request(method,path,json=payload).status_code==401


def test_export_covers_all_owner_data_with_stable_ties_and_no_credentials(monkeypatch):
    when=datetime.now(timezone.utc).replace(microsecond=0)
    ids=[]
    for _ in range(31):
        session=create(main.store,finished=True)
        main.store._sessions[session.id]=session.model_copy(update={'created_at':when})
        ids.append(str(session.id))
    other=create(main.store,B,True)
    generate=AsyncMock();monkeypatch.setattr(provider,'generate_question',generate)
    with TestClient(main.app) as client:
        cursor=None;found=[]
        while True:
            response=client.get('/api/account/export',params={'limit':7,**({'cursor':cursor} if cursor else {})})
            assert response.status_code==200 and response.headers['Cache-Control']=='no-store'
            page=response.json();found.extend(page['interviews']);cursor=page['next_cursor']
            assert len(page['interviews'])<=7
            if not cursor:break
        assert {item['id'] for item in found}==set(ids) and len(found)==31
        assert str(other.id) not in [item['id'] for item in found]
        item=found[0]
        assert item['resume_text']=='Synthetic resume' and item['job_description']=='Synthetic job'
        assert item['history'][0]['answer']=='Synthetic answer.'
        assert item['summary']['overall_score']==0
        assert 'owner_id' not in item and 'database_url' not in response.text and 'api_key' not in response.text
        assert client.get('/api/usage').json()['day']['used']==0
        assert client.get('/api/account/export',params={'cursor':encode_cursor(other)}).status_code==200
        assert client.get('/api/account/export',params={'limit':26}).status_code==422
        assert client.get('/api/account/export',params={'cursor':'not-json'}).status_code==400
    generate.assert_not_called()


def test_export_empty_history_is_valid():
    with TestClient(main.app) as client:
        data=client.get('/api/account/export').json()
        assert data['format_version']==1 and data['interviews']==[] and data['next_cursor'] is None


def test_delete_preflight_is_allowed_for_the_frontend():
    with TestClient(main.app) as client:
        response=client.options('/api/interviews',headers={'Origin':'http://localhost:5173','Access-Control-Request-Method':'DELETE','Access-Control-Request-Headers':'authorization,content-type'})
        assert response.status_code==200 and 'DELETE' in response.headers['Access-Control-Allow-Methods']


def test_concurrent_memory_delete_is_idempotent_and_stale_saves_cannot_resurrect():
    store=SessionStore();session=create(store)
    with ThreadPoolExecutor(max_workers=8) as pool:
        outcomes=list(pool.map(lambda _:store.delete(session.id,A),range(20)))
    assert sum(outcomes)==1
    with pytest.raises(KeyError):store.save(session)
    assert store.list(25,0,A)==[]


def test_clear_during_inference_cannot_restore_a_deleted_memory_interview():
    store=SessionStore();session=create(store)
    assert store.clear_history(A)==1
    with pytest.raises(KeyError):store.save(session.model_copy(update={'question':'Late result'}))


@pytest.mark.skipif(os.getenv('RUN_SUPABASE_TESTS')!='1',reason='Opt-in synthetic PostgreSQL delete/cascade/export check')
def test_postgresql_delete_clear_and_export_are_owner_scoped():
    engine=make_database_engine(settings.database_url.get_secret_value());store=DatabaseStore(engine)
    owner,other=uuid4(),uuid4();created=[]
    try:
        first=create(store,owner,True);created.append(first.id)
        second=create(store,owner);created.append(second.id)
        outsider=create(store,other);created.append(outsider.id)
        when=datetime.now(timezone.utc).replace(microsecond=0)
        with engine.begin() as connection:
            connection.execute(update(interviews).where(interviews.c.id.in_(created)).values(created_at=when))
        page=store.list(1,0,owner);assert len(page)==1
        remaining=store.list(2,0,owner,after=(page[0].created_at,page[0].id))
        assert len(remaining)==1 and {page[0].id,remaining[0].id}=={first.id,second.id}
        assert store.delete(outsider.id,owner) is False
        assert store.delete(first.id,owner) is True
        assert store.get(first.id,owner) is None
        with engine.begin() as connection:
            assert connection.execute(select(turns).where(turns.c.interview_id==first.id)).first() is None
        with pytest.raises(RevisionConflict):store.save(first)
        assert store.clear_history(owner)==1
        assert store.get(outsider.id,other) is not None
        assert store.list(25,0,owner)==[]
    finally:
        if created:
            with engine.begin() as connection:connection.execute(delete(interviews).where(interviews.c.id.in_(created)))
        engine.dispose()
