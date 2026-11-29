"""Atomic application inference budgets. Attempts count; cached retries do not."""
from datetime import datetime, timedelta, timezone
from math import ceil
import threading
from .config import settings

class UsageLimited(Exception):
    def __init__(self, scope, retry_after):
        self.scope = scope
        self.retry_after = max(1, ceil(retry_after))
        super().__init__('The shared daily demo request budget is exhausted. Try again after the daily reset.' if scope == 'shared_day'
            else 'Your daily practice request limit is reached. Try again after the daily reset.' if scope == 'day'
            else 'Too many practice requests in a short time. Please wait before trying again.')


def budgets(owner_id, now=None):
    now = now or datetime.now(timezone.utc)
    minute = now.replace(second=0, microsecond=0)
    day = now.replace(hour=0, minute=0, second=0, microsecond=0)
    user = 'user:' + str(owner_id)
    return [dict(subject=user, period='minute', start=minute, end=minute+timedelta(minutes=1), limit=settings.ai_requests_per_minute, scope='minute'),
            dict(subject=user, period='day', start=day, end=day+timedelta(days=1), limit=settings.ai_requests_per_day, scope='day'),
            dict(subject='shared', period='day', start=day, end=day+timedelta(days=1), limit=settings.ai_global_requests_per_day, scope='shared_day')]


def snapshot(owner_id, counts, persistent, now=None):
    now = now or datetime.now(timezone.utc)
    result = {'persistent': persistent, 'reset_timezone': 'UTC'}
    for budget in budgets(owner_id, now)[:2]:
        used = counts.get((budget['subject'], budget['period'], budget['start']), 0)
        result[budget['period']] = dict(used=used, limit=budget['limit'], remaining=max(0,budget['limit']-used),
            resets_at=budget['end'], retry_after_seconds=max(1,ceil((budget['end']-now).total_seconds())))
    return result


class MemoryUsage:
    def __init__(self):
        self.counts = {}
        self.lock = threading.Lock()

    def consume(self, owner_id, now=None):
        now = now or datetime.now(timezone.utc)
        with self.lock:
            self.counts = {key:value for key,value in self.counts.items() if key[2] >= now-timedelta(days=2)}
            items = budgets(owner_id, now)
            for item in items:
                key=(item['subject'],item['period'],item['start'])
                if self.counts.get(key,0) >= item['limit']:
                    raise UsageLimited(item['scope'],(item['end']-now).total_seconds())
            for item in items:
                key=(item['subject'],item['period'],item['start'])
                self.counts[key]=self.counts.get(key,0)+1

    def status(self, owner_id, now=None):
        with self.lock:
            return snapshot(owner_id,self.counts,False,now)
