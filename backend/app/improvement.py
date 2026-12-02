"""Evidence-linked practice plans derived only from saved feedback; no model calls."""
from __future__ import annotations
from .sessions import InterviewSession


def collect_notes(session: InterviewSession, field: str, strongest: bool = False) -> list[dict]:
    grouped = {}
    for turn in session.history:
        for note in getattr(turn.feedback, field):
            key = ' '.join(note.casefold().split())
            item = grouped.setdefault(key, {'note': note, 'evidence': [], 'scores': []})
            if not any(e['question_number'] == turn.question_number for e in item['evidence']):
                item['evidence'].append({'question_number': turn.question_number, 'question': turn.question})
                item['scores'].append(turn.feedback.score)
    return sorted(grouped.values(), key=lambda item: (-len(item['evidence']), (-1 if strongest else 1) * sum(item['scores'])/len(item['scores']), item['evidence'][0]['question_number'], item['note'].casefold()))


def build_plan(session: InterviewSession) -> dict:
    strengths = collect_notes(session, 'strengths', strongest=True)
    gaps = collect_notes(session, 'missing_concepts')
    basis = 'missing_concepts' if gaps else 'suggestions'
    candidates = gaps or collect_notes(session, 'suggestions')
    tasks = []
    for index, item in enumerate(candidates[:3], start=1):
        tasks.append({
            'id': index, 'observation': item['note'], 'basis': basis,
            'evidence': item['evidence'][:3],
            'steps': [
                'Check the linked question and your answer; decide whether this coaching note is accurate.',
                'Review the relevant concept in your learning materials, then explain it in your own words with a concrete example.',
                'Try a short focused interview and compare the explanations in both reports.',
            ],
            'practice': {'role': session.role, 'topic': session.topic, 'difficulty': session.difficulty,
                'question_count': 3, 'practice_focus': item['note'][:240]},
        })
    return {'session_id': session.id, 'topic': session.topic, 'answered': len(session.history),
        'strengths': [{'note': item['note'], 'evidence': item['evidence'][:3]} for item in strengths[:3]],
        'tasks': tasks, 'basis': basis,
        'disclosure': 'These priorities reuse saved AI coaching notes, which may be imperfect. Check the evidence before treating a note as a gap. This is practice guidance, not an assessment of employability.'}
