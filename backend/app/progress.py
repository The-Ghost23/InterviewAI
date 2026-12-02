"""Descriptive coaching statistics, computed without model inference."""
from collections import defaultdict
from .sessions import InterviewSession

LIMIT = 200
CATEGORIES = ('technical_accuracy', 'completeness', 'clarity', 'reasoning')


def session_row(session: InterviewSession) -> dict:
    summary = session.summary
    return dict(id=session.id, created_at=session.created_at, role=session.role, topic=session.topic,
                difficulty=session.difficulty, model=session.model, status=session.status,
                answered=len(session.history), practice_focus=session.practice_focus, score=summary['overall_score'] if summary else None,
                categories=summary['category_scores'] if summary else None)


def average(values):
    values = list(values)
    return round(sum(values) / len(values), 1) if values else None


def build_progress(rows: list[dict]) -> dict:
    # Deterministic ordering, including interviews started at the same time.
    ordered = sorted(rows, key=lambda row: (row['created_at'], str(row['id'])), reverse=True)
    visible = ordered[:LIMIT]
    completed = [row for row in visible if row['status'] == 'completed' and row['score'] is not None]
    topics = defaultdict(list)
    for row in completed:
        topics[row['topic']].append(row)
    breakdown = [dict(topic=topic, completed=len(items), average_score=average(row['score'] for row in items),
        categories={key: average(row['categories'][key] for row in items) for key in CATEGORIES})
        for topic, items in topics.items()]
    breakdown.sort(key=lambda item: (item['average_score'], item['topic']))
    recommendation = None
    if breakdown:
        topic = breakdown[0]
        latest = topics[topic['topic']][0]
        category = min(CATEGORIES, key=lambda key: topic['categories'][key])
        recommendation = dict(topic=topic['topic'], category=category, completed=topic['completed'],
            average_score=topic['average_score'], role=latest['role'], difficulty=latest['difficulty'], question_count=3)
    comparison = None
    if completed:
        latest = completed[0]
        fields = ('role', 'topic', 'difficulty', 'model')
        cohort = [row for row in completed if all(row[key] == latest[key] for key in fields)]
        if len(cohort) >= 6:
            recent = average(row['score'] for row in cohort[:3])
            previous = average(row['score'] for row in cohort[3:6])
            comparison = dict(role=latest['role'], topic=latest['topic'], difficulty=latest['difficulty'],
                model=latest['model'], recent_average=recent, previous_average=previous,
                change=round(recent - previous, 1), interviews_per_group=3)
    return dict(scope=dict(limit=LIMIT, count=len(visible), has_more=len(ordered)>LIMIT),
        focused_interviews=sum(bool(row.get('practice_focus')) for row in visible),
        focused_practice=[dict(id=row['id'], topic=row['topic'], focus=row['practice_focus'], status=row['status'], score=row['score']) for row in visible if row.get('practice_focus')][:10],
        total_interviews=len(visible), completed_interviews=len(completed),
        in_progress_interviews=sum(row['status'] != 'completed' for row in visible),
        answers_submitted=sum(row['answered'] for row in visible),
        average_score=average(row['score'] for row in completed),
        categories={key: average(row['categories'][key] for row in completed) for key in CATEGORIES},
        topics=breakdown, recommendation=recommendation, comparison=comparison,
        trend=[dict(id=row['id'], created_at=row['created_at'], topic=row['topic'],
                    difficulty=row['difficulty'], score=row['score']) for row in reversed(completed[:10])])
