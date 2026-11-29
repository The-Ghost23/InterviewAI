import base64
import json
import sys
from unittest.mock import AsyncMock
import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from app import main, gemini, provider, transcription
from app.config import settings
from test_transcription import wav

@pytest.fixture
def remote(monkeypatch):
    monkeypatch.setattr(settings,'ai_provider','gemini')
    monkeypatch.setattr(settings,'speech_provider','gemini')
    monkeypatch.setattr(settings,'gemini_api_key',SecretStr('private-test-gemini-key'))
    monkeypatch.setattr(settings,'gemini_model','gemini-3.5-flash-lite')


def response(value,status=200):
    return httpx.Response(status,json=value,request=httpx.Request('POST','https://generativelanguage.googleapis.com/test'))

def output(value,reason='STOP'):
    return {'candidates':[{'finishReason':reason,'content':{'parts':[{'text':json.dumps(value)}]}}]}


def test_gemini_question_uses_header_auth_schema_and_preserves_validation(remote,monkeypatch):
    post=AsyncMock(return_value=response(output({'question':'Explain FIFO.'})))
    monkeypatch.setattr(httpx.AsyncClient,'post',post)
    with TestClient(main.app) as client:r=client.post('/api/interview/question',json={})
    assert r.status_code==200 and r.json()['model']=='gemini-3.5-flash-lite'
    args=post.call_args
    assert args.args[0].endswith('/gemini-3.5-flash-lite:generateContent')
    assert 'private-test-gemini-key' not in args.args[0]
    assert args.kwargs['headers']=={'x-goog-api-key':'private-test-gemini-key'}
    body=args.kwargs['json']
    assert body['generationConfig']['responseJsonSchema']['required']==['question']
    assert body['generationConfig']['responseMimeType']=='application/json'
    assert body['contents'][0]['role']=='user'
    assert 'technical interviewer' in body['systemInstruction']['parts'][0]['text']


@pytest.mark.parametrize('status',[400,401,403,429,500,503])
def test_gemini_errors_hide_provider_body_and_key(remote,monkeypatch,status):
    post=AsyncMock(return_value=response({'error':{'message':'private-test-gemini-key'}},status))
    monkeypatch.setattr(httpx.AsyncClient,'post',post)
    with TestClient(main.app) as client:r=client.post('/api/interview/question',json={})
    assert r.status_code==(429 if status==429 else 503) and 'private-test-gemini-key' not in r.text
    if status==429:assert 'quota' in r.text
    assert post.call_count==1


@pytest.mark.parametrize('payload',[
    {}, {'candidates':[]},output({'question':'Explain FIFO.'},'MAX_TOKENS'),
    output({'question':'Explain FIFO.'},'SAFETY'),output([]),
    {'candidates':[{'finishReason':'STOP','content':{'parts':[{'text':'not json'}]}}]},
    output({'question':123}),
])
def test_bad_gemini_responses_do_not_become_questions(remote,monkeypatch,payload):
    monkeypatch.setattr(httpx.AsyncClient,'post',AsyncMock(return_value=response(payload)))
    with TestClient(main.app) as client:assert client.post('/api/interview/question',json={}).status_code==502


def test_gemini_feedback_still_enforces_rating_schema(remote,monkeypatch):
    monkeypatch.setattr(httpx.AsyncClient,'post',AsyncMock(return_value=response(output({'technical_accuracy':99}))))
    import asyncio
    with pytest.raises(provider.InvalidModelResponse):
        asyncio.run(provider.evaluate_answer('Engineer','Python','Beginner','Explain a queue.','FIFO'))


def test_audio_is_duration_checked_and_normalized_before_upload(remote,monkeypatch):
    post=AsyncMock(return_value=response(output({'text':' A stack uses LIFO. '})))
    monkeypatch.setattr(httpx.AsyncClient,'post',post)
    # No local Whisper model is constructed on the cloud path.
    monkeypatch.setattr(transcription,'_model',None)
    with TestClient(main.app) as client:
        r=client.post('/api/speech/transcribe',content=wav(),headers={'Content-Type':'audio/wav'})
    assert r.status_code==200 and r.json()=={'text':'A stack uses LIFO.','duration_seconds':0.2}
    part=post.call_args.kwargs['json']['contents'][0]['parts'][1]['inlineData']
    assert part['mimeType']=='audio/wav'
    assert base64.b64decode(part['data']).startswith(b'RIFF')
    assert transcription._model is None


def test_invalid_and_long_audio_never_reach_google(remote,monkeypatch):
    post=AsyncMock();monkeypatch.setattr(httpx.AsyncClient,'post',post)
    monkeypatch.setattr(transcription,'MAX_SECONDS',1)
    with TestClient(main.app) as client:
        assert client.post('/api/speech/transcribe',content=b'invalid',headers={'Content-Type':'audio/webm'}).status_code==422
        assert client.post('/api/speech/transcribe',content=wav(2),headers={'Content-Type':'audio/wav'}).status_code==413
    post.assert_not_called()


@pytest.mark.parametrize('text',['',None,'x'*4001])
def test_bad_transcript_is_not_submitted(remote,monkeypatch,text):
    monkeypatch.setattr(httpx.AsyncClient,'post',AsyncMock(return_value=response(output({'text':text}))))
    with TestClient(main.app) as client:
        assert client.post('/api/speech/transcribe',content=wav(),headers={'Content-Type':'audio/wav'}).status_code==422


def test_speech_quota_failure_releases_gate(remote,monkeypatch):
    monkeypatch.setattr(httpx.AsyncClient,'post',AsyncMock(return_value=response({},429)))
    with TestClient(main.app) as client:
        r=client.post('/api/speech/transcribe',content=wav(),headers={'Content-Type':'audio/wav'})
    assert r.status_code==429 and 'quota' in r.text
    assert transcription._gate.acquire(blocking=False)
    transcription._gate.release()


def test_readiness_uses_model_metadata_without_consuming_generation(remote,monkeypatch):
    get=AsyncMock(return_value=response({'supportedGenerationMethods':['generateContent']}))
    monkeypatch.setattr(httpx.AsyncClient,'get',get)
    post=AsyncMock();monkeypatch.setattr(httpx.AsyncClient,'post',post)
    with TestClient(main.app) as client:
        assert client.get('/api/ai/status').json()['status']=='ready'
        assert client.get('/api/speech/status').json()['status']=='ready'
    post.assert_not_called()


def test_missing_key_and_timeout_fail_closed(remote,monkeypatch):
    post=AsyncMock(side_effect=httpx.ReadTimeout('private-test-gemini-key'))
    monkeypatch.setattr(httpx.AsyncClient,'post',post)
    with TestClient(main.app) as client:
        r=client.post('/api/interview/question',json={})
        assert r.status_code==503 and 'private-test-gemini-key' not in r.text
        monkeypatch.setattr(settings,'gemini_api_key',None)
        assert client.post('/api/interview/question',json={}).status_code==503
    assert post.call_count==1
