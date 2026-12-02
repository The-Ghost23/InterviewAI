"""Temporary, single-process interview sessions. A restart clears all data."""
from __future__ import annotations

import threading
from functools import wraps
from collections import OrderedDict
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from typing import Literal
from uuid import UUID, uuid4
from pydantic import BaseModel, Field, ConfigDict, computed_field
from .main_types import QuestionRequest
from .evaluation import Feedback


class SessionRequest(QuestionRequest):
    question_count: int = Field(default=5, ge=1, le=10, strict=True)


class AnswerRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    question_number: int = Field(ge=1, le=10, strict=True)
    answer: str = Field(min_length=2, max_length=4000)


class NextRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    question_number: int = Field(ge=1, le=10, strict=True)


class Turn(BaseModel):
    model_config = ConfigDict(frozen=True)
    question_number: int
    question: str
    answer: str
    feedback: Feedback


class InterviewSession(SessionRequest):
    model_config = ConfigDict(frozen=True)
    owner_id: UUID | None = Field(default=None, exclude=True)
    id: UUID
    created_at: datetime
    question_number: int = 1
    question: str
    model: str
    status: Literal["awaiting_answer", "feedback", "completed"] = "awaiting_answer"
    history: tuple[Turn, ...] = ()
    revision: int = Field(default=0, ge=0)

    @computed_field
    @property
    def summary(self) -> dict | None:
        if self.status != "completed":
            return None
        categories = ("technical_accuracy", "completeness", "clarity", "reasoning")
        return {
            "answered": len(self.history),
            "overall_score": round(sum(turn.feedback.score for turn in self.history) / len(self.history), 1),
            "category_scores": {key: round(sum(getattr(turn.feedback, key) for turn in self.history) / len(self.history), 1) for key in categories},
            "suggestions": list(dict.fromkeys(note for turn in self.history for note in turn.feedback.suggestions))[:5],
        }


class SessionBusy(Exception):
    pass


def locked(method):
    @wraps(method)
    def call(self, *args, **kwargs):
        with self._state_lock:
            return method(self, *args, **kwargs)
    return call


class SessionStore:
    persistent = False
    backend = 'memory'

    def __init__(self, capacity: int = 100, ttl: timedelta = timedelta(hours=4)):
        from .usage import MemoryUsage
        self.usage = MemoryUsage()
        self._state_lock = threading.RLock()
        self.capacity = capacity
        self.ttl = ttl
        self._sessions: OrderedDict[UUID, InterviewSession] = OrderedDict()
        self._busy: set[UUID] = set()

    @locked
    def create(self, request: SessionRequest, question: str, model: str, owner_id: UUID | None = None) -> InterviewSession:
        session = InterviewSession(**request.model_dump(), owner_id=owner_id, id=uuid4(),
                                   created_at=datetime.now(timezone.utc), question=question, model=model)
        self._sessions[session.id] = session
        while len(self._sessions) > self.capacity:
            self._sessions.popitem(last=False)
        return session

    @locked
    def get(self, session_id: UUID, owner_id: UUID | None = None) -> InterviewSession | None:
        session = self._sessions.get(session_id)
        if session and datetime.now(timezone.utc) - session.created_at >= self.ttl:
            del self._sessions[session_id]
            return None
        return session if session and session.owner_id == owner_id else None

    @locked
    def save(self, session: InterviewSession) -> InterviewSession:
        # Never resurrect a session that expired or was evicted during inference.
        if self.get(session.id, session.owner_id) is None:
            raise KeyError(session.id)
        saved = session.model_copy(update={'revision': session.revision + 1})
        self._sessions[session.id] = saved
        return saved

    def check(self):
        return None

    @locked
    def list(self, limit: int, offset: int, owner_id: UUID | None = None, after: tuple[datetime, UUID] | None = None) -> list[InterviewSession]:
        sessions = [session for key in list(self._sessions) if (session := self.get(key, owner_id)) is not None]
        if after is not None:
            sessions = [session for session in sessions if (session.created_at, session.id) < after]
        return sorted(sessions, key=lambda session: (session.created_at, session.id), reverse=True)[offset:offset + limit]

    @locked
    def delete(self, session_id: UUID, owner_id: UUID) -> bool:
        if self.get(session_id, owner_id) is None:
            return False
        del self._sessions[session_id]
        return True

    @locked
    def clear_history(self, owner_id: UUID) -> int:
        ids = [key for key, session in self._sessions.items() if session.owner_id == owner_id]
        for key in ids:
            del self._sessions[key]
        return len(ids)

    def consume_usage(self, owner_id):
        self.usage.consume(owner_id)

    def usage_status(self, owner_id):
        return self.usage.status(owner_id)

    def progress_rows(self, owner_id: UUID) -> list[dict]:
        from .progress import session_row, LIMIT
        return [session_row(session) for session in self.list(LIMIT + 1, 0, owner_id)]

    @contextmanager
    def operation(self, session_id: UUID):
        if session_id in self._busy:
            raise SessionBusy()
        self._busy.add(session_id)
        try:
            yield
        finally:
            self._busy.discard(session_id)


store = SessionStore()
