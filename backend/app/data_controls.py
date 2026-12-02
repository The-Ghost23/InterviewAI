"""Explicit deletion confirmations and bounded, owner-scoped export cursors."""
import base64
import json
from datetime import datetime
from typing import Literal
from uuid import UUID
from pydantic import BaseModel, ConfigDict

class DeleteInterview(BaseModel):
    model_config = ConfigDict(extra='forbid')
    confirmation: Literal['DELETE']

class ClearHistory(BaseModel):
    model_config = ConfigDict(extra='forbid')
    confirmation: Literal['DELETE ALL']


def decode_cursor(value: str | None):
    if value is None:
        return None
    try:
        data = json.loads(base64.urlsafe_b64decode(value.encode('ascii') + b'=' * (-len(value) % 4)))
        when = datetime.fromisoformat(data['created_at'])
        identifier = UUID(data['id'])
        if when.tzinfo is None:
            raise ValueError()
        return when, identifier
    except (ValueError, KeyError, TypeError, UnicodeError):
        raise ValueError('Invalid export cursor. Start a new download.') from None


def encode_cursor(session):
    data = json.dumps({'created_at':session.created_at.isoformat(), 'id':str(session.id)}, separators=(',',':'))
    return base64.urlsafe_b64encode(data.encode()).decode().rstrip('=')
