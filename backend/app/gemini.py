"""Gemini REST transport. Keys stay in headers; provider errors stay private."""
import json
import re
import httpx
from .config import settings

BASE_URL = 'https://generativelanguage.googleapis.com/v1beta/models'

class GeminiUnavailable(Exception):
    pass

class GeminiInvalidResponse(Exception):
    pass

class GeminiQuotaExceeded(GeminiUnavailable):
    def __init__(self, message, retry_after=60):
        super().__init__(message)
        self.retry_after = retry_after


def headers():
    if not settings.gemini_api_key:
        raise GeminiUnavailable('Gemini is not configured. Set GEMINI_API_KEY on the backend.')
    return {'x-goog-api-key': settings.gemini_api_key.get_secret_value()}


def model_url():
    # The model is server configuration, never an arbitrary URL from a request.
    if not re.fullmatch(r'[a-zA-Z0-9._-]+', settings.gemini_model):
        raise GeminiUnavailable('The Gemini model configuration is invalid.')
    return f'{BASE_URL}/{settings.gemini_model}'


async def ready():
    try:
        async with httpx.AsyncClient(timeout=10, follow_redirects=False) as client:
            response = await client.get(model_url(), headers=headers())
        if response.status_code == 404:
            return 'missing'
        if response.status_code != 200:
            return 'unavailable'
        return 'ready' if 'generateContent' in response.json().get('supportedGenerationMethods', []) else 'missing'
    except (GeminiUnavailable, httpx.HTTPError, ValueError, TypeError, AttributeError):
        return 'unavailable'


async def generate(schema: dict, parts: list[dict], instruction: str, max_tokens: int) -> dict:
    request_headers = headers()
    body = {
        'systemInstruction': {'parts': [{'text': instruction}]},
        'contents': [{'role': 'user', 'parts': parts}],
        'generationConfig': {
            'temperature': 0.3, 'maxOutputTokens': max_tokens,
            'responseMimeType': 'application/json', 'responseJsonSchema': schema,
        },
    }
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(120, connect=10), follow_redirects=False) as client:
            response = await client.post(model_url() + ':generateContent', headers=request_headers, json=body)
    except httpx.HTTPError:
        raise GeminiUnavailable('Gemini could not connect. Please retry shortly.') from None
    if response.status_code == 429:
        # Never switch automatically to a billable model or retry into quota pressure.
        try:
            retry_after = max(1, min(86400, int(response.headers.get('Retry-After', '60'))))
        except ValueError:
            retry_after = 60
        raise GeminiQuotaExceeded('The Gemini request limit or quota has been reached. Please wait and retry later; daily quotas may require a longer wait.', retry_after)
    if response.status_code in (401, 403):
        raise GeminiUnavailable('Gemini access was denied. Check the backend API key and project access.')
    if response.status_code != 200:
        raise GeminiUnavailable('Gemini could not complete the request. Check model availability or try again later.')
    try:
        candidate = response.json()['candidates'][0]
        if candidate.get('finishReason') != 'STOP':
            raise ValueError('Blocked or truncated response')
        text = ''.join(part.get('text', '') for part in candidate['content']['parts'] if not part.get('thought'))
        result = json.loads(text)
        if not isinstance(result, dict):
            raise ValueError('Expected an object')
        return result
    except (ValueError, KeyError, TypeError, IndexError, AttributeError):
        raise GeminiInvalidResponse('Gemini returned an incomplete or blocked response. Please retry.') from None
