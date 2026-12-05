from typing import Literal
from uuid import UUID
from datetime import datetime, timezone
from .data_controls import DeleteInterview, ClearHistory, decode_cursor, encode_cursor
from fastapi import FastAPI, HTTPException, Request, Query, Depends
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from starlette.concurrency import run_in_threadpool
from .auth import current_user
from .usage import UsageLimited
from .follow_up import follow_up_context
from .question_quality import recent_questions, question_plan
from . import transcription
from . import provider
from .config import settings
from .main_types import QuestionRequest, QuestionResponse
from .database import DatabaseStore, StorageUnavailable, RevisionConflict, make_database_engine
from .sessions import SessionRequest, InterviewSession, AnswerRequest, NextRequest, Turn, SessionBusy, store

if settings.database_url:
    store = DatabaseStore(make_database_engine(settings.database_url.get_secret_value()))

app = FastAPI(title="InterviewAI", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_methods=["GET", "POST", "DELETE"],
    allow_headers=["Content-Type", "Authorization"],
    expose_headers=["Retry-After"],
)


@app.get("/api/health")
async def health():
    # Liveness stays independent of the model server.
    return {"status": "ok", "service": "InterviewAI API"}


@app.get("/api/ai/status")
async def ai_status():
    return {"status": await provider.model_status(), "model": settings.active_model}


@app.post("/api/interview/question", dependencies=[Depends(current_user)], response_model=QuestionResponse)
async def question(request: QuestionRequest, user: UUID = Depends(current_user)):
    return await generate_first_question(request, user)


async def generate_first_question(request: QuestionRequest, user: UUID):
    try:
        recent = await run_in_threadpool(recent_questions, store, user, request.topic, request.difficulty)
        await run_in_threadpool(store.consume_usage, user)
        content = await provider.generate_question(request.role, request.topic, request.difficulty,
                                                   question_plan=question_plan(request, recent), **context_fields(request))
        return QuestionResponse(question=content, model=settings.active_model)
    except provider.ModelQuotaExceeded:
        raise
    except provider.ModelUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except provider.InvalidModelResponse as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.post("/api/interviews", response_model=InterviewSession, status_code=201)
async def create_interview(request: SessionRequest, user: UUID = Depends(current_user)):
    # Only commit a session once generation succeeds. Failures can be retried.
    await run_in_threadpool(store.check)
    generated = await generate_first_question(request, user)
    return await run_in_threadpool(store.create, request, generated.question, generated.model, user)


@app.get("/api/interviews/{session_id}", response_model=InterviewSession)
async def get_interview(session_id: UUID, user: UUID = Depends(current_user)):
    session = await run_in_threadpool(store.get, session_id, user)
    if session is None:
        raise HTTPException(status_code=404, detail="This interview was not found or has expired. Please start a new interview.")
    return session

@app.exception_handler(provider.ModelUnavailable)
async def unavailable_handler(request: Request, exc: provider.ModelUnavailable):
    return JSONResponse(status_code=503, content={"detail": str(exc)})


@app.exception_handler(provider.InvalidModelResponse)
async def invalid_model_handler(request: Request, exc: provider.InvalidModelResponse):
    return JSONResponse(status_code=502, content={"detail": str(exc)})


@app.exception_handler(SessionBusy)
async def busy_handler(request: Request, exc: SessionBusy):
    return JSONResponse(status_code=409, content={"detail": "This interview is processing another request. Please wait and retry."})


async def require_session(session_id: UUID, user: UUID) -> InterviewSession:
    session = await run_in_threadpool(store.get, session_id, user)
    if session is None:
        raise HTTPException(status_code=404, detail="This interview was not found or has expired. Please start a new interview.")
    return session


async def save_session(session: InterviewSession):
    try:
        return await run_in_threadpool(store.save, session)
    except KeyError:
        raise HTTPException(status_code=404, detail="This interview expired during processing. Please start a new interview.")


@app.post("/api/interviews/{session_id}/answers", response_model=InterviewSession)
async def submit_answer(session_id: UUID, request: AnswerRequest, user: UUID = Depends(current_user)):
    with store.operation(session_id):
        session = await require_session(session_id, user)
        previous = next((turn for turn in session.history if turn.question_number == request.question_number), None)
        if previous:
            if previous.answer == request.answer:
                return session  # Retried response after a timeout: don't evaluate twice.
            raise HTTPException(status_code=409, detail="This question already has a submitted answer.")
        if session.status != "awaiting_answer" or request.question_number != session.question_number:
            raise HTTPException(status_code=409, detail="This is not the current unanswered question. Refresh the interview.")
        await run_in_threadpool(store.consume_usage, user)
        feedback = await provider.evaluate_answer(session.role, session.topic, session.difficulty, session.question, request.answer, **context_fields(session))
        turn = Turn(question_number=session.question_number, question=session.question, answer=request.answer, feedback=feedback)
        updated = session.model_copy(update={
            "history": (*session.history, turn),
            "status": "completed" if session.question_number == session.question_count else "feedback",
        })
        return await save_session(updated)


@app.post("/api/interviews/{session_id}/next", response_model=InterviewSession)
async def next_question(session_id: UUID, request: NextRequest, user: UUID = Depends(current_user)):
    with store.operation(session_id):
        session = await require_session(session_id, user)
        if request.question_number == session.question_number - 1:
            return session  # A retry must not skip forward again.
        if request.question_number != session.question_number or session.status != "feedback":
            raise HTTPException(status_code=409, detail="Submit the current answer before continuing. If the interview is complete, start a new one.")
        recent = await run_in_threadpool(recent_questions, store, user, session.topic, session.difficulty, session.id)
        follow_up = follow_up_context(session, recent)
        await run_in_threadpool(store.consume_usage, user)
        content = await provider.generate_question(session.role, session.topic, session.difficulty,
                                                   previous_questions=[turn.question for turn in session.history],
                                                   follow_up=follow_up, question_plan=question_plan(session, recent, session, follow_up), **context_fields(session))
        updated = session.model_copy(update={"question_number": session.question_number + 1, "question": content, "status": "awaiting_answer"})
        return await save_session(updated)


@app.get("/api/speech/status")
async def speech_status():
    return {"status": "ready" if transcription.speech_ready() else "unavailable", "max_seconds": transcription.MAX_SECONDS}


@app.post("/api/speech/transcribe", dependencies=[Depends(current_user)])
async def transcribe_recording(request: Request, user: UUID = Depends(current_user)):
    content_type = request.headers.get('content-type', '').split(';')[0].lower()
    if not content_type.startswith('audio/') and content_type != 'application/octet-stream':
        raise HTTPException(status_code=415, detail="Please upload an audio recording.")
    content = bytearray()
    async for chunk in request.stream():
        if len(content) + len(chunk) > transcription.MAX_AUDIO_BYTES:
            raise HTTPException(status_code=413, detail="Recordings must be smaller than 15 MB.")
        content.extend(chunk)
    if not content:
        raise HTTPException(status_code=400, detail="The recording is empty. Please record again.")
    try:
        # Validate size/type before spending a transcription attempt.
        await run_in_threadpool(store.consume_usage, user)
        if settings.speech_provider == 'gemini':
            return await transcription.transcribe_gemini(bytes(content))
        return await run_in_threadpool(transcription.transcribe, bytes(content))
    except transcription.AudioTooLong as exc:
        raise HTTPException(status_code=413, detail=str(exc)) from exc
    except transcription.InvalidAudio as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except transcription.SpeechQuotaExceeded as exc:
        raise provider.ModelQuotaExceeded(str(exc), exc.retry_after) from None
    except transcription.SpeechUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.exception_handler(StorageUnavailable)
async def storage_error(request: Request, exc: StorageUnavailable):
    return JSONResponse(status_code=503, content={"detail": str(exc)})


@app.exception_handler(RevisionConflict)
async def revision_error(request: Request, exc: RevisionConflict):
    return JSONResponse(status_code=409, content={"detail": str(exc)})


@app.get("/api/storage/status")
async def storage_status():
    try:
        await run_in_threadpool(store.check)
        ready = True
    except StorageUnavailable:
        ready = False
    return {"backend": store.backend, "persistent": store.persistent, "ready": ready}


@app.get("/api/interviews")
async def list_interviews(limit: int = Query(default=10, ge=1, le=25), offset: int = Query(default=0, ge=0), user: UUID = Depends(current_user)):
    sessions = await run_in_threadpool(store.list, limit + 1, offset, user)
    return {"items": [{"id": session.id, "created_at": session.created_at, "role": session.role,
            "topic": session.topic, "difficulty": session.difficulty, "question_count": session.question_count,
            "question_number": session.question_number, "status": session.status,
            "answered": len(session.history), "score": session.summary['overall_score'] if session.summary else None}
            for session in sessions[:limit]], "has_more": len(sessions) > limit}


@app.get("/api/processing")
async def processing_disclosure():
    return {"gemini_text": settings.ai_provider == 'gemini',
            "gemini_audio": settings.speech_provider == 'gemini'}


@app.get("/api/progress")
async def get_progress(user: UUID = Depends(current_user)):
    from .progress import build_progress
    rows = await run_in_threadpool(store.progress_rows, user)
    return build_progress(rows)


@app.exception_handler(UsageLimited)
async def usage_limited(request: Request, exc: UsageLimited):
    return JSONResponse(status_code=429,headers={'Retry-After':str(exc.retry_after)},
        content={'detail':str(exc),'code':'usage_limit','scope':exc.scope,'retry_after_seconds':exc.retry_after})


@app.get('/api/usage')
async def get_usage(user: UUID = Depends(current_user)):
    return await run_in_threadpool(store.usage_status,user)


@app.exception_handler(provider.ModelQuotaExceeded)
async def provider_quota(request: Request, exc: provider.ModelQuotaExceeded):
    return JSONResponse(status_code=429,headers={'Retry-After':str(exc.retry_after)},
        content={'detail':str(exc),'code':'provider_quota','retry_after_seconds':exc.retry_after})


def context_fields(value):
    # Preserve ordinary interview prompts and call signatures when no context exists.
    return {key: getattr(value, key) for key in ('resume_text', 'job_description', 'practice_focus') if getattr(value, key)}


@app.post('/api/resume/extract')
async def extract_resume(request: Request, user: UUID = Depends(current_user)):
    from .resume import MAX_BYTES, IMAGE_TYPES, extract_pdf, prepare_image, extract_image, ResumeError, ResumeBusy
    from . import gemini
    mime_type = request.headers.get('content-type', '').split(';')[0].lower()
    if mime_type not in {'application/pdf', *IMAGE_TYPES}:
        raise HTTPException(415, 'Upload a PDF, PNG, JPEG or WebP resume, or paste text instead.')
    content = bytearray()
    async for chunk in request.stream():
        if len(content) + len(chunk) > MAX_BYTES:
            raise HTTPException(413, 'Resume files must be 2 MB or smaller. Paste relevant text instead.')
        content.extend(chunk)
    try:
        if mime_type == 'application/pdf':
            if not content.startswith(b'%PDF-'):
                raise ResumeError('This is not a readable PDF. Paste resume text instead.')
            await run_in_threadpool(store.consume_usage, user)
            return await run_in_threadpool(extract_pdf, bytes(content))
        if not settings.gemini_api_key:
            raise HTTPException(503, 'Image text extraction needs the backend Gemini API key. Paste text or use a text-based PDF instead.')
        prepared = await run_in_threadpool(prepare_image, bytes(content), mime_type)
        await run_in_threadpool(store.consume_usage, user)
        return await extract_image(prepared)
    except ResumeBusy:
        raise HTTPException(429, 'Another resume file is being processed. Try again shortly or paste text.', headers={'Retry-After': '10'}) from None
    except ResumeError as exc:
        raise HTTPException(422, str(exc)) from None
    except gemini.GeminiQuotaExceeded as exc:
        raise provider.ModelQuotaExceeded(str(exc), exc.retry_after) from None
    except gemini.GeminiInvalidResponse as exc:
        raise HTTPException(502, str(exc)) from None
    except gemini.GeminiUnavailable as exc:
        raise HTTPException(503, str(exc)) from None


@app.get('/api/interviews/{session_id}/plan')
async def improvement_plan(session_id: UUID, user: UUID = Depends(current_user)):
    from .improvement import build_plan
    session = await require_session(session_id, user)
    if session.status != 'completed' or not session.history:
        raise HTTPException(409, 'Complete this interview before opening its improvement plan.')
    return build_plan(session)


@app.delete('/api/interviews/{session_id}')
async def delete_interview(session_id: UUID, request: DeleteInterview, user: UUID = Depends(current_user)):
    # Nonexistent and other-owner IDs have the same result; the operation is retry-safe.
    deleted = await run_in_threadpool(store.delete, session_id, user)
    return {'deleted': deleted}


@app.delete('/api/interviews')
async def clear_interview_history(request: ClearHistory, user: UUID = Depends(current_user)):
    count = await run_in_threadpool(store.clear_history, user)
    return {'deleted_count': count}


@app.get('/api/account/export')
async def export_interview_data(limit: int = Query(default=25, ge=1, le=25),
        cursor: str | None = Query(default=None, max_length=512), format: Literal['json', 'pdf'] = 'json', session_id: UUID | None = None, user: UUID = Depends(current_user)):
    try:
        after = decode_cursor(cursor)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from None
    if session_id is not None:
        if cursor is not None:
            raise HTTPException(400, 'A single interview export cannot use a history cursor.')
        rows = [await require_session(session_id, user)]
    else:
        rows = await run_in_threadpool(store.list, limit + 1, 0, user, after=after)
    items = rows[:limit]
    # Private fields are only returned to their verified owner; never cache exports.
    from fastapi.encoders import jsonable_encoder
    exported_at = datetime.now(timezone.utc)
    payload = {'format_version': 1, 'exported_at': exported_at,
        'interviews': items, 'next_cursor': encode_cursor(items[-1]) if len(rows) > limit else None}
    if format == 'pdf':
        import base64
        from .pdf_export import build_pdf
        document = await run_in_threadpool(build_pdf, items, exported_at, single=session_id is not None)
        payload['pdf_base64'] = base64.b64encode(document).decode('ascii')
    return JSONResponse(headers={'Cache-Control': 'no-store'}, content=jsonable_encoder(payload))
