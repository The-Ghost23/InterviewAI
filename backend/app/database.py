"""Supabase PostgreSQL storage. Credentials and SQL stay in the backend."""
from __future__ import annotations

import logging
from contextlib import contextmanager
from datetime import datetime, timezone
from uuid import UUID, uuid4
from pydantic import ValidationError
from sqlalchemy import (MetaData, Table, Column, String, Integer, DateTime, Text, ForeignKey,
                        CheckConstraint, Index, select, insert, update, create_engine, Float, cast, tuple_, delete)
from sqlalchemy.dialects.postgresql import UUID as PGUUID, JSONB, insert as pg_insert
from sqlalchemy.engine import make_url
from sqlalchemy.exc import SQLAlchemyError
from .sessions import InterviewSession, SessionRequest, SessionStore

logger = logging.getLogger(__name__)

SCHEMA = 'interviewai'
metadata = MetaData(schema=SCHEMA)
interviews = Table('interviews', metadata,
    Column('id', PGUUID(as_uuid=True), primary_key=True),
    Column('owner_id', PGUUID(as_uuid=True), nullable=True, index=True),
    Column('created_at', DateTime(timezone=True), nullable=False),
    Column('updated_at', DateTime(timezone=True), nullable=False),
    Column('practice_focus', Text, nullable=False, server_default=''),
    CheckConstraint('char_length(practice_focus) <= 240', name='practice_focus_length'),
    Column('resume_text', Text, nullable=False, server_default=''),
    Column('job_description', Text, nullable=False, server_default=''),
    CheckConstraint('char_length(resume_text) <= 4000', name='resume_text_length'),
    CheckConstraint('char_length(job_description) <= 3000', name='job_description_length'),
    Column('role', String(100), nullable=False), Column('topic', String(100), nullable=False),
    Column('difficulty', String(20), nullable=False), Column('question_count', Integer, nullable=False),
    Column('question_number', Integer, nullable=False), Column('question', Text, nullable=False),
    Column('model', String(128), nullable=False), Column('status', String(20), nullable=False),
    Column('revision', Integer, nullable=False, server_default='0'),
    CheckConstraint('question_count BETWEEN 1 AND 10', name='question_count_range'),
    CheckConstraint('question_number BETWEEN 1 AND question_count', name='question_number_range'),
    CheckConstraint("status IN ('awaiting_answer', 'feedback', 'completed')", name='status_values'),
    CheckConstraint("difficulty IN ('Beginner', 'Intermediate', 'Advanced')", name='difficulty_values'),
    CheckConstraint('char_length(question) BETWEEN 1 AND 600', name='question_length'),
    CheckConstraint('revision >= 0', name='nonnegative_revision'),
)
Index('ix_interviews_created_id', interviews.c.created_at.desc(), interviews.c.id.desc())
turns = Table('interview_turns', metadata,
    Column('interview_id', PGUUID(as_uuid=True), ForeignKey(f'{SCHEMA}.interviews.id', ondelete='CASCADE'), primary_key=True),
    Column('question_number', Integer, primary_key=True), Column('question', Text, nullable=False),
    Column('answer', Text, nullable=False), Column('feedback', JSONB, nullable=False),
    CheckConstraint('question_number BETWEEN 1 AND 10', name='turn_number_range'),
    CheckConstraint('char_length(answer) BETWEEN 2 AND 4000', name='answer_length'),
    CheckConstraint('char_length(question) BETWEEN 1 AND 600', name='turn_question_length'),
    CheckConstraint("jsonb_typeof(feedback) = 'object'", name='feedback_object'),
)


usage_buckets = Table('usage_buckets', metadata,
    Column('subject', String(64), primary_key=True),
    Column('period', String(10), primary_key=True),
    Column('window_start', DateTime(timezone=True), primary_key=True),
    Column('expires_at', DateTime(timezone=True), nullable=False, index=True),
    Column('count', Integer, nullable=False, server_default='0'),
    CheckConstraint('count >= 0', name='usage_nonnegative'),
)


class StorageUnavailable(Exception):
    pass


def database_failure_reason(error: SQLAlchemyError) -> str:
    """Classify locally; never log driver text, SQL, credentials or hostnames."""
    original = getattr(error, 'orig', None)
    state = getattr(original, 'sqlstate', None)
    states = {'28P01': 'authentication_failed', '28000': 'authentication_failed',
              '42P01': 'missing_tables_run_migrations', '42703': 'missing_columns_run_migrations',
              '3F000': 'missing_schema_run_migrations', '42501': 'database_permissions',
              '53300': 'connection_limit'}
    if state in states:
        return states[state]
    detail = str(original if original is not None else error).lower()
    checks = (
        ('authentication_failed', ('password authentication failed', 'tenant or user not found')),
        ('dns_resolution_failed', ('could not translate host', 'name or service not known', 'nodename nor servname', 'failed to resolve')),
        ('network_unreachable', ('network is unreachable', 'no route to host')),
        ('connection_refused', ('connection refused',)),
        ('connection_timeout', ('timeout expired', 'connection timeout', 'timed out', 'queuepool limit')),
        ('tls_failure', ('ssl', 'certificate verify failed')),
    )
    for reason, phrases in checks:
        if any(phrase in detail for phrase in phrases):
            return reason
    return 'database_operation_failed'


class RevisionConflict(Exception):
    pass


def make_database_engine(connection_string: str):
    try:
        url = make_url(connection_string)
    except Exception:
        raise ValueError('DATABASE_URL is not a valid PostgreSQL connection string.') from None
    if url.drivername not in ('postgres', 'postgresql', 'postgresql+psycopg'):
        raise ValueError('DATABASE_URL must be a PostgreSQL connection string.')
    url = url.set(drivername='postgresql+psycopg')
    # Session pooler (5432) is recommended for the long-running FastAPI process.
    args = {'connect_timeout': 10, 'prepare_threshold': None}
    if 'sslmode' not in url.query:
        args['sslmode'] = 'require'
    return create_engine(url, pool_pre_ping=True, pool_size=3, max_overflow=2,
                         hide_parameters=True, connect_args=args)


def session_values(session: InterviewSession) -> dict:
    return {key: getattr(session, key) for key in
            ('id', 'owner_id', 'created_at', 'practice_focus', 'resume_text', 'job_description', 'role', 'topic', 'difficulty', 'question_count',
             'question_number', 'question', 'model', 'status', 'revision')}


def turn_values(session: InterviewSession) -> list[dict]:
    return [{'interview_id': session.id, 'question_number': turn.question_number,
             'question': turn.question, 'answer': turn.answer,
             'feedback': turn.feedback.model_dump(exclude_computed_fields=True)} for turn in session.history]


class DatabaseStore:
    persistent = True
    backend = 'supabase'

    def __init__(self, engine):
        self.engine = engine
        self._operations = SessionStore()

    def operation(self, session_id):
        return self._operations.operation(session_id)

    @contextmanager
    def transaction(self):
        try:
            with self.engine.begin() as connection:
                yield connection
        except SQLAlchemyError as exc:
            logger.warning('InterviewAI database operation failed: reason=%s', database_failure_reason(exc))
            # Never return driver errors containing connection details to the browser.
            raise StorageUnavailable('Supabase storage is unavailable. Check the backend connection and migrations, then retry.') from exc

    def check(self):
        with self.transaction() as connection:
            connection.execute(select(interviews).limit(0))
            connection.execute(select(turns).limit(0))
            connection.execute(select(usage_buckets).limit(0))

    def create(self, request: SessionRequest, question: str, model: str, owner_id: UUID | None = None) -> InterviewSession:
        session = InterviewSession(**request.model_dump(), owner_id=owner_id, id=uuid4(), created_at=datetime.now(timezone.utc), question=question, model=model)
        with self.transaction() as connection:
            connection.execute(insert(interviews).values(**session_values(session), updated_at=session.created_at))
        return session

    def get(self, session_id: UUID, owner_id: UUID | None = None) -> InterviewSession | None:
        try:
            with self.transaction() as connection:
                # A consistent snapshot: the row lock prevents a concurrent save
                # from changing question/status between reading the row and turns.
                row = connection.execute(select(interviews).where(interviews.c.id == session_id, interviews.c.owner_id == owner_id).with_for_update(read=True)).mappings().first()
                if row is None:
                    return None
                history = connection.execute(select(turns).where(turns.c.interview_id == session_id).order_by(turns.c.question_number)).mappings().all()
                data = dict(row); data.pop('updated_at')
                data['history'] = [dict(question_number=turn['question_number'], question=turn['question'], answer=turn['answer'], feedback=turn['feedback']) for turn in history]
                return InterviewSession.model_validate(data)
        except ValidationError as exc:
            raise StorageUnavailable('The saved interview could not be loaded. Check its stored data.') from exc

    def save(self, session: InterviewSession) -> InterviewSession:
        updated = session.model_copy(update={'revision': session.revision + 1})
        values = session_values(updated); values.pop('id'); values.pop('created_at')
        with self.transaction() as connection:
            result = connection.execute(update(interviews).where(interviews.c.id == session.id,
                interviews.c.revision == session.revision, interviews.c.owner_id == session.owner_id).values(**values, updated_at=datetime.now(timezone.utc)))
            if result.rowcount != 1:
                raise RevisionConflict('This interview changed in another request. Refresh to load the latest saved progress.')
            # Persist only the newly added turn. All prior turns are immutable.
            existing = set(connection.execute(select(turns.c.question_number).where(turns.c.interview_id == session.id)).scalars())
            additions = [turn for turn in turn_values(updated) if turn['question_number'] not in existing]
            if additions:
                connection.execute(insert(turns), additions)
        return updated

    def list(self, limit: int, offset: int, owner_id: UUID | None = None, after: tuple[datetime, UUID] | None = None) -> list[InterviewSession]:
        try:
            with self.transaction() as connection:
                query = select(interviews).where(interviews.c.owner_id == owner_id)
                if after is not None:
                    query = query.where(tuple_(interviews.c.created_at, interviews.c.id) < tuple_(*after))
                rows = connection.execute(query.order_by(interviews.c.created_at.desc(), interviews.c.id.desc())
                    .limit(limit).offset(offset).with_for_update(read=True)).mappings().all()
                if not rows:
                    return []
                ids = [row['id'] for row in rows]
                history = connection.execute(select(turns).where(turns.c.interview_id.in_(ids)).order_by(turns.c.question_number)).mappings().all()
                grouped = {session_id: [] for session_id in ids}
                for turn in history:
                    grouped[turn['interview_id']].append(dict(question_number=turn['question_number'],
                        question=turn['question'], answer=turn['answer'], feedback=turn['feedback']))
                result = []
                for row in rows:
                    data = dict(row); data.pop('updated_at')
                    data['history'] = grouped[row['id']]
                    result.append(InterviewSession.model_validate(data))
                return result
        except ValidationError as exc:
            raise StorageUnavailable('Saved interview history could not be loaded. Check its stored data.') from exc


    def delete(self, session_id: UUID, owner_id: UUID) -> bool:
        with self.transaction() as connection:
            return connection.execute(delete(interviews).where(interviews.c.id == session_id,
                interviews.c.owner_id == owner_id).returning(interviews.c.id)).scalar_one_or_none() is not None

    def clear_history(self, owner_id: UUID) -> int:
        with self.transaction() as connection:
            result = connection.execute(delete(interviews).where(interviews.c.owner_id == owner_id))
            return result.rowcount

    def progress_rows(self, owner_id: UUID) -> list[dict]:
        from .progress import LIMIT, CATEGORIES, average
        # Bound and owner-filter before joining turns. Read only numeric ratings,
        # not answers or feedback prose. Python rounding matches saved reports.
        recent = select(interviews.c.id, interviews.c.created_at, interviews.c.role,
            interviews.c.topic, interviews.c.difficulty, interviews.c.model, interviews.c.status, interviews.c.practice_focus
        ).where(interviews.c.owner_id == owner_id).order_by(
            interviews.c.created_at.desc(), interviews.c.id.desc()).limit(LIMIT + 1).subquery()
        query = select(*recent.c, turns.c.question_number,
            *(cast(turns.c.feedback[key].astext, Float).label(key) for key in CATEGORIES)
        ).select_from(recent.outerjoin(turns, recent.c.id == turns.c.interview_id)
        ).order_by(recent.c.created_at.desc(), recent.c.id.desc(), turns.c.question_number)
        with self.transaction() as connection:
            rows = connection.execute(query).mappings().all()
        grouped = {}
        for row in rows:
            entry = grouped.setdefault(row['id'], dict(data={key: row[key] for key in recent.c.keys()}, ratings=[]))
            if row['question_number'] is not None:
                entry['ratings'].append({key: row[key] for key in CATEGORIES})
        result = []
        for entry in grouped.values():
            data, ratings = entry['data'], entry['ratings']
            finished = data['status'] == 'completed' and bool(ratings)
            data.update(answered=len(ratings),
                score=average(round(sum(turn.values()) / 4, 1) for turn in ratings) if finished else None,
                categories={key: average(turn[key] for turn in ratings) for key in CATEGORIES} if finished else None)
            result.append(data)
        return result


    def consume_usage(self, owner_id):
        from .usage import budgets, UsageLimited
        from datetime import timedelta
        now = datetime.now(timezone.utc)
        items = sorted(budgets(owner_id,now), key=lambda item:(item['subject'],item['period']))
        keys = [(item['subject'], item['period'], item['start']) for item in items]
        with self.transaction() as connection:
            connection.execute(delete(usage_buckets).where(usage_buckets.c.expires_at < now-timedelta(days=1)))
            connection.execute(pg_insert(usage_buckets).values([
                dict(subject=item['subject'],period=item['period'],window_start=item['start'],expires_at=item['end'],count=0)
                for item in items]).on_conflict_do_nothing())
            # A consistent lock order, including the shared bucket, avoids lost
            # increments across backend processes. Roll back all buckets on denial.
            rows=connection.execute(select(usage_buckets).where(tuple_(usage_buckets.c.subject,
                usage_buckets.c.period,usage_buckets.c.window_start).in_(keys)
            ).order_by(usage_buckets.c.subject,usage_buckets.c.period).with_for_update()).mappings().all()
            counts={(row['subject'],row['period'],row['window_start']):row['count'] for row in rows}
            for item in items:
                if counts[(item['subject'],item['period'],item['start'])] >= item['limit']:
                    raise UsageLimited(item['scope'],(item['end']-now).total_seconds())
            connection.execute(update(usage_buckets).where(tuple_(usage_buckets.c.subject,
                usage_buckets.c.period,usage_buckets.c.window_start).in_(keys)).values(count=usage_buckets.c.count+1))

    def usage_status(self, owner_id):
        from .usage import snapshot, budgets
        now=datetime.now(timezone.utc)
        keys=[(item['subject'],item['period'],item['start']) for item in budgets(owner_id,now)[:2]]
        with self.transaction() as connection:
            rows=connection.execute(select(usage_buckets).where(tuple_(usage_buckets.c.subject,
                usage_buckets.c.period,usage_buckets.c.window_start).in_(keys))).mappings().all()
        counts={(row['subject'],row['period'],row['window_start']):row['count'] for row in rows}
        return snapshot(owner_id,counts,True,now)
