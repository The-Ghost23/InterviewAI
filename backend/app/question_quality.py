"""Bounded owner-scoped variety hints; no model calls or extra persisted data."""
from __future__ import annotations
from uuid import uuid4
from .follow_up import choose_focus

RECENT_SESSIONS = 12
RECENT_QUESTIONS = 24
PROMPT_QUESTIONS = 6

DIFFICULTY = {
    'Beginner': {
        'opening': 'Ask one foundational concept in plain language; request a definition or one simple operation.',
        'practice': 'Use one small concrete example or a basic application. Do not require implementation internals or advanced trade-offs.',
    },
    'Intermediate': {
        'opening': 'Ask how a mechanism works and why it is useful in a realistic situation.',
        'practice': 'Use a bounded practical scenario, one implementation decision, or a relevant complexity comparison.',
    },
    'Advanced': {
        'opening': 'Ask about a concrete design constraint or edge case rather than an introductory definition.',
        'practice': 'Ask for justified trade-offs under explicit constraints, failure cases, or performance implications; avoid trivia.',
    },
}


def recent_questions(store, owner_id, topic: str, difficulty: str, exclude_id=None) -> list[str]:
    result = []
    seen = set()
    for session in store.list(RECENT_SESSIONS, 0, owner_id):
        if session.id == exclude_id or session.topic != topic or session.difficulty != difficulty:
            continue
        questions = [session.question, *(turn.question for turn in reversed(session.history))]
        for question in questions:
            if question not in seen:
                result.append(question[:600]); seen.add(question)
            if len(result) >= RECENT_QUESTIONS:
                return result
    return result


def question_plan(request, recent: list[str], session=None, follow_up=None) -> dict:
    number = session.question_number + 1 if session else 1
    # Follow-ups deepen the answer within the selected difficulty; low scores move
    # to another approachable concept, never silently switch the selected level.
    approachable = (follow_up or {}).get('move_on_reason') in {'cannot_answer', 'needs_fundamentals'}
    stage = 'opening' if number == 1 or approachable else 'practice'
    focus = None
    if session is None and not request.practice_focus:
        focus = choose_focus(request.topic, [], recent, uuid4().int)
    return {
        'question_number': number,
        'depth_guidance': DIFFICULTY[request.difficulty][stage],
        'selected_difficulty': request.difficulty,
        'suggested_focus': focus,
        # Intentional focused practice and genuine follow-ups can revisit a concept.
        'avoid_recent_questions': recent[:PROMPT_QUESTIONS] if not request.practice_focus and (follow_up is None or follow_up['intent'] == 'new_concept') else [],
        'coverage_scope': 'latest 12 saved sessions, up to 24 questions, same topic and difficulty, this account only',
    }
