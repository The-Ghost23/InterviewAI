"""Build bounded follow-up guidance from the authenticated session, without inference."""
from __future__ import annotations
import re
from typing import TYPE_CHECKING
if TYPE_CHECKING:
    from .sessions import InterviewSession


# Trusted focus labels; aliases identify concepts already present in saved questions.
FOCUSES = {
    'Data Structures': [('arrays', ['array']), ('linked lists', ['linked list']), ('stacks', ['stack','lifo']), ('queues', ['queue','fifo']), ('hash maps', ['hash map','hash table','dictionary']), ('trees', ['tree']), ('graphs', ['graph']), ('heaps', ['heap']), ('sets', ['set']), ('tries', ['trie'])],
    'Algorithms': [('binary search', ['binary search']), ('sorting', ['sort']), ('recursion', ['recurs']), ('dynamic programming', ['dynamic programming','memoiz']), ('greedy algorithms', ['greedy']), ('backtracking', ['backtrack']), ('graph traversal', ['traversal','bfs','dfs']), ('two pointers', ['two pointer']), ('sliding windows', ['sliding window']), ('time complexity', ['complexity','big o'])],
    'Python': [('generators', ['generator','yield']), ('decorators', ['decorator']), ('exceptions', ['exception','try except']), ('list comprehensions', ['comprehension']), ('mutability', ['mutab']), ('context managers', ['context manager','with statement']), ('iterators', ['iterator']), ('dictionaries', ['dictionar']), ('modules', ['module','import']), ('functions', ['function'])],
    'JavaScript': [('closures', ['closure']), ('promises', ['promise']), ('event loop', ['event loop']), ('variable scope', ['scope','let const']), ('prototypes', ['prototype']), ('array methods', ['array','map filter']), ('async await', ['async','await']), ('equality', ['equality','===']), ('this binding', ['this keyword','this binding']), ('modules', ['module','import'])],
    'DBMS': [('indexes', ['index','indices']), ('transactions', ['transaction','acid']), ('joins', ['join']), ('normalization', ['normali']), ('constraints', ['constraint','primary key','foreign key']), ('isolation levels', ['isolation']), ('query plans', ['query plan','explain']), ('aggregation', ['aggregat','group by']), ('database locks', ['lock']), ('replication', ['replicat'])],
    'OOP': [('encapsulation', ['encapsulat']), ('inheritance', ['inherit']), ('polymorphism', ['polymorph']), ('abstraction', ['abstract']), ('composition', ['composit']), ('interfaces', ['interface']), ('method overriding', ['overrid']), ('constructors', ['constructor']), ('dependency injection', ['dependency inject']), ('class versus instance', ['class','instance'])],
    'Operating Systems': [('processes and threads', ['process','thread']), ('scheduling', ['schedul']), ('virtual memory', ['virtual memory','paging']), ('deadlocks', ['deadlock']), ('synchronization', ['synchron','mutex','semaphore']), ('file systems', ['file system']), ('system calls', ['system call']), ('interrupts', ['interrupt']), ('context switching', ['context switch']), ('memory allocation', ['memory allocat'])],
    'Computer Networks': [('DNS', ['dns','domain name']), ('TCP', ['tcp']), ('UDP', ['udp']), ('HTTP', ['http']), ('IP addressing', ['ip address','subnet']), ('routing', ['routing','router']), ('TLS', ['tls','ssl']), ('congestion control', ['congestion']), ('DHCP', ['dhcp']), ('network layers', ['osi','network layer'])],
}


def cannot_answer(answer: str) -> bool:
    # Match a short admission, not an uncertain phrase inside a substantive answer.
    normalized = re.sub(r"[^a-z0-9 ]+", '', answer.casefold().replace('’', "'"))
    normalized = ' '.join(normalized.split())
    return bool(re.fullmatch(r"(?:sorry )?(?:i )?(?:idk|dont know|do not know|don t know|not sure|am not sure|im not sure|have no idea|no idea|dont remember|do not remember|cannot answer|cant answer|can t answer|unable to answer|dont understand|do not understand|skip|pass)(?: (?:this|that|it|the answer|this one|please|question|this question))*", normalized))


def next_focus(session: InterviewSession) -> dict | None:
    choices = FOCUSES.get(session.topic, [])
    if not choices:
        return None
    asked = ' '.join(turn.question.casefold() for turn in session.history)
    offset = session.id.int % len(choices)
    for label, aliases in choices[offset:] + choices[:offset]:
        if not any(alias in asked for alias in aliases):
            return {'label': label, 'keywords': aliases}
    return None


def follow_up_context(session: InterviewSession) -> dict | None:
    if not session.history:
        return None
    latest = session.history[-1]
    feedback = latest.feedback
    unable = cannot_answer(latest.answer)
    very_weak = feedback.technical_accuracy <= 3 or feedback.completeness <= 3
    # Do not interrogate a gap the candidate cannot currently answer.
    if unable or very_weak or session.question_number % 2 == 0:
        intent = 'new_concept'
    elif feedback.missing_concepts or feedback.technical_accuracy < 6 or feedback.completeness < 6:
        intent = 'clarify_gap'
    elif feedback.clarity < 6 or feedback.reasoning < 6:
        intent = 'explain_reasoning'
    else:
        intent = 'apply_example' if session.difficulty == 'Beginner' else 'explore_tradeoff'
    moving_on = intent == 'new_concept'
    return {
        'intent': intent,
        'move_on_reason': 'cannot_answer' if unable else 'needs_fundamentals' if very_weak else 'coverage' if moving_on else None,
        'next_focus': next_focus(session) if moving_on else None,
        'previous_question': latest.question,
        'candidate_answer': '' if moving_on else latest.answer[:1600],
        'answer_truncated': not moving_on and len(latest.answer) > 1600,
        'missing_concepts': [] if moving_on else [note[:240] for note in feedback.missing_concepts[:2]],
        'suggestions': [] if moving_on else [note[:240] for note in feedback.suggestions[:2]],
        'coaching_scores': {key: getattr(feedback, key) for key in
            ('technical_accuracy', 'completeness', 'clarity', 'reasoning')},
    }
