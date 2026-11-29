from datetime import datetime,timedelta,timezone
from uuid import UUID,uuid4
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from unittest.mock import AsyncMock
import os
import pytest
from fastapi.testclient import TestClient
from app import main,provider,transcription
from app.config import settings
from app.auth import current_user
from app.usage import MemoryUsage,UsageLimited
from app.sessions import SessionStore,SessionRequest,Turn
from app.evaluation import Feedback

A=UUID('11111111-1111-4111-8111-111111111111')
NOW=datetime(2026,11,29,12,30,10,tzinfo=timezone.utc)

@pytest.fixture(autouse=True)
def limits(monkeypatch):
    monkeypatch.setattr(settings,'ai_requests_per_minute',2)
    monkeypatch.setattr(settings,'ai_requests_per_day',3)
    monkeypatch.setattr(settings,'ai_global_requests_per_day',5)


def test_limits_reset_in_utc_and_do_not_increment_denied_requests():
    usage=MemoryUsage();usage.consume(A,NOW);usage.consume(A,NOW)
    with pytest.raises(UsageLimited) as error:usage.consume(A,NOW)
    assert error.value.scope=='minute' and error.value.retry_after==50
    assert usage.status(A,NOW)['day']['used']==2
    usage.consume(A,NOW+timedelta(minutes=1))
    with pytest.raises(UsageLimited) as error:usage.consume(A,NOW+timedelta(minutes=2))
    assert error.value.scope=='day'
    assert usage.status(A,NOW+timedelta(days=1))['day']['used']==0


def test_users_are_independent_but_share_daily_demo_budget():
    usage=MemoryUsage();b=uuid4();c=uuid4()
    for _ in range(2):usage.consume(A,NOW);usage.consume(b,NOW)
    usage.consume(c,NOW)
    with pytest.raises(UsageLimited) as error:usage.consume(c,NOW)
    assert error.value.scope=='shared_day'
    assert usage.status(c,NOW)['day']['used']==1


def test_concurrent_memory_requests_cannot_overspend():
    usage=MemoryUsage()
    def attempt(_):
        try:usage.consume(A,NOW);return True
        except UsageLimited:return False
    with ThreadPoolExecutor(max_workers=8) as pool:results=list(pool.map(attempt,range(20)))
    assert sum(results)==2 and usage.status(A,NOW)['day']['used']==2


def test_api_limits_before_generation_and_exposes_retry_header(monkeypatch):
    generate=AsyncMock(return_value='Explain a stack.')
    monkeypatch.setattr(provider,'generate_question',generate)
    with TestClient(main.app) as client:
        for _ in range(2):assert client.post('/api/interviews',json={}).status_code==201
        response=client.post('/api/interviews',json={},headers={'Origin':'http://localhost:5173'})
        assert response.status_code==429 and response.json()['code']=='usage_limit'
        assert int(response.headers['Retry-After'])>0
        assert 'Retry-After' in response.headers['Access-Control-Expose-Headers']
        assert client.get('/api/usage').json()['day']['used']==2
        main.app.dependency_overrides[current_user]=lambda:uuid4()
        assert client.get('/api/usage').json()['day']['used']==0
        main.app.dependency_overrides.pop(current_user)
        assert client.get('/api/usage').status_code==401
    assert generate.call_count==2


def test_reads_invalid_requests_and_saved_retries_do_not_spend(monkeypatch):
    session=main.store.create(SessionRequest(question_count=1),'Explain a stack.','same-model',A)
    feedback=Feedback(technical_accuracy=5,completeness=5,clarity=5,reasoning=5,strengths=[],missing_concepts=[],suggestions=['Practise.'])
    main.store.save(session.model_copy(update={'status':'completed','history':(Turn(question_number=1,question=session.question,answer='Stored answer.',feedback=feedback),)}))
    with TestClient(main.app) as client:
        assert client.get('/api/progress').status_code==200
        assert client.get(f'/api/interviews/{session.id}').status_code==200
        assert client.post('/api/interviews',json={'unexpected':True}).status_code==422
        assert client.post('/api/speech/transcribe',content=b'',headers={'Content-Type':'audio/wav'}).status_code==400
        assert client.post(f'/api/interviews/{session.id}/answers',json={'question_number':1,'answer':'Stored answer.'}).status_code==200
        assert client.get('/api/usage').json()['day']['used']==0


def test_provider_failure_keeps_answer_and_session_retryable(monkeypatch):
    session=main.store.create(SessionRequest(),'Explain a stack.','same-model',A)
    monkeypatch.setattr(provider,'evaluate_answer',AsyncMock(side_effect=provider.ModelQuotaExceeded('Provider quota reached.',90)))
    with TestClient(main.app) as client:
        result=client.post(f'/api/interviews/{session.id}/answers',json={'question_number':1,'answer':'A stack uses LIFO.'})
        assert result.status_code==429 and result.json()['code']=='provider_quota'
        assert result.headers['Retry-After']=='90'
        saved=client.get(f'/api/interviews/{session.id}').json()
        assert saved['status']=='awaiting_answer' and saved['history']==[]
        assert client.get('/api/usage').json()['day']['used']==1


@pytest.mark.skipif(os.getenv('RUN_SUPABASE_TESTS')!='1',reason='Opt-in private PostgreSQL budget check')
def test_postgresql_budget_atomicity_in_rolled_back_transaction(monkeypatch):
    from app import usage
    original=usage.budgets
    test_shared="test-shared:"+uuid4().hex
    def isolated_budgets(*args,**kwargs):
        result=original(*args,**kwargs)
        for item in result:
            if item["scope"]=="shared_day":item["subject"]=test_shared
        return result
    monkeypatch.setattr(usage,"budgets",isolated_budgets)
    from app.database import DatabaseStore,make_database_engine
    engine=make_database_engine(settings.database_url.get_secret_value())
    # All budget changes are isolated in this outer rollback. No real user's
    # allowance or shared daily budget is spent by the test.
    with engine.connect() as connection:
        outer=connection.begin()
        class IsolatedEngine:
            @contextmanager
            def begin(self):
                with connection.begin_nested():yield connection
        store=DatabaseStore(IsolatedEngine());owner=uuid4()
        try:
            store.consume_usage(owner);store.consume_usage(owner)
            assert store.usage_status(owner)['day']['used']==2
            with pytest.raises(UsageLimited):store.consume_usage(owner)
            restarted=DatabaseStore(IsolatedEngine())
            assert restarted.usage_status(owner)['day']['used']==2
            assert restarted.usage_status(uuid4())['day']['used']==0
        finally:outer.rollback()
    engine.dispose()
