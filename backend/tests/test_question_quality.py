import asyncio
import json
from unittest.mock import AsyncMock
from uuid import uuid4
import pytest
from fastapi.testclient import TestClient
from app import main, provider
from app.follow_up import choose_focus, mentions_concept
from app.question_quality import recent_questions, question_plan, RECENT_QUESTIONS, RECENT_SESSIONS
from app.sessions import SessionRequest, SessionStore


def test_focus_prefers_unused_then_least_recent_and_ignores_substring_collisions():
    recent=['Explain arrays.','Explain linked lists.','Explain stacks.','Explain queues.']
    focus=choose_focus('Data Structures',[],recent,0)
    assert focus['label']=='hash maps'
    assert choose_focus('Data Structures',['Explain arrays.'],[],0)['label']=='linked lists'
    assert not mentions_concept('Reset an asset.', ['set'])
    assert mentions_concept('How do sets work?', ['set'])
    assert mentions_concept('Explain sorting.', ['sort'])
    all_topics=['Explain '+label for label in ['arrays','linked lists','stacks','queues','hash maps','trees','graphs','heaps','sets','tries']]
    assert choose_focus('Data Structures',[],all_topics,0)['label']=='tries'
    assert choose_focus('Data Structures',all_topics,[],0) is None


def test_recent_scope_is_owner_topic_level_and_session_filtered():
    store=SessionStore();owner=uuid4();other=uuid4()
    store.create(SessionRequest(),'Explain arrays.','test',owner)
    store.create(SessionRequest(),'Other account secret question.','test',other)
    store.create(SessionRequest(topic='Python'),'Explain generators.','test',owner)
    store.create(SessionRequest(difficulty='Advanced'),'Explain graph constraints.','test',owner)
    current=store.create(SessionRequest(),'Current question.','test',owner)
    assert recent_questions(store,owner,'Data Structures','Beginner',current.id)==['Explain arrays.']
    for index in range(20): store.create(SessionRequest(),f'Question {index}?','test',owner)
    recent=recent_questions(store,owner,'Data Structures','Beginner')
    assert len(recent)==RECENT_SESSIONS and len(recent)<=RECENT_QUESTIONS
    assert recent[0]=='Question 19?'
    assert recent_questions(store,uuid4(),'Data Structures','Beginner')==[]


@pytest.mark.parametrize('difficulty,term',[('Beginner','foundational'),('Intermediate','mechanism'),('Advanced','constraint')])
def test_level_anchors_and_explicit_focus_priority(difficulty,term):
    request=SessionRequest(difficulty=difficulty)
    plan=question_plan(request,['Explain arrays.'])
    assert term in plan['depth_guidance']
    assert plan['selected_difficulty']==difficulty
    assert plan['suggested_focus']['label']!='arrays'
    focused=question_plan(SessionRequest(difficulty=difficulty,practice_focus='arrays'),['Explain arrays.'])
    assert focused['suggested_focus'] is None and focused['avoid_recent_questions']==[]


def test_recent_exact_repeat_rejected_without_automatic_second_model_call(monkeypatch):
    model=AsyncMock(return_value={'question':'Explain arrays!'})
    monkeypatch.setattr(provider,'structured_chat',model)
    with pytest.raises(provider.InvalidModelResponse,match='recent interview question'):
        asyncio.run(provider.generate_question('Engineer','Data Structures','Beginner',question_plan={'avoid_recent_questions':['Explain arrays.']}))
    assert model.await_count==1


def test_api_sends_only_owner_questions_and_one_model_call_per_creation(monkeypatch):
    from tests.conftest import TEST_USER
    main.store.create(SessionRequest(),'Explain arrays.','test',TEST_USER)
    main.store.create(SessionRequest(),'PRIVATE OTHER QUESTION','test',uuid4())
    model=AsyncMock(return_value={'question':'Explain queues.'})
    monkeypatch.setattr(provider,'structured_chat',model)
    with TestClient(main.app) as client:
        response=client.post('/api/interviews',json={})
        assert response.status_code==201
        preferences=json.loads(model.call_args.args[1][1]['content'])
        assert preferences['question_plan']['avoid_recent_questions']==['Explain arrays.']
        assert 'PRIVATE OTHER' not in json.dumps(preferences)
        assert model.await_count==1
        assert main.store.usage_status(TEST_USER)['day']['used']==1


def test_low_score_plan_stays_at_selected_level_and_retry_is_stable():
    from app.evaluation import Feedback
    from app.sessions import Turn
    from app.follow_up import follow_up_context
    feedback=Feedback(technical_accuracy=0,completeness=0,clarity=0,reasoning=0,strengths=[],missing_concepts=['LIFO'],suggestions=['Review basics.'])
    session=SessionStore().create(SessionRequest(difficulty='Advanced'),'Explain stacks.','test').model_copy(update={'status':'feedback','history':(Turn(question_number=1,question='Explain stacks.',answer="I don't know.",feedback=feedback),)})
    recent=['Explain arrays.','Explain queues.']
    follow=follow_up_context(session,recent)
    assert follow==follow_up_context(session,recent)
    assert follow['intent']=='new_concept' and follow['next_focus']['label'] not in {'stacks','arrays','queues'}
    plan=question_plan(session,recent,session,follow)
    assert plan['selected_difficulty']=='Advanced' and 'constraint' in plan['depth_guidance']
    assert follow['candidate_answer']==''


def test_unknown_topics_and_prompt_history_remain_bounded():
    recent=[f'Question {index}?' for index in range(24)]
    plan=question_plan(SessionRequest(topic='Custom topic'),recent)
    assert plan['suggested_focus'] is None
    assert plan['avoid_recent_questions']==recent[:6]


def test_history_failure_does_not_spend_a_model_attempt(monkeypatch):
    from tests.conftest import TEST_USER
    from app.database import StorageUnavailable
    def fail(*args, **kwargs): raise StorageUnavailable()
    monkeypatch.setattr(main.store,'list',fail)
    model=AsyncMock()
    monkeypatch.setattr(provider,'generate_question',model)
    with TestClient(main.app) as client:
        assert client.post('/api/interviews',json={}).status_code==503
    assert model.await_count==0
    assert main.store.usage_status(TEST_USER)['day']['used']==0
