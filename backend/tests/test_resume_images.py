import base64
import io
from unittest.mock import AsyncMock
import pytest
from PIL import Image
from fastapi.testclient import TestClient
from pydantic import SecretStr
from app import main, gemini
from app.config import settings
from app.resume import prepare_image, ResumeError


def image(format='PNG', size=(200, 100)):
    output = io.BytesIO()
    Image.new('RGB', size, 'white').save(output, format=format)
    return output.getvalue()


@pytest.mark.parametrize('format,mime', [('PNG','image/png'),('JPEG','image/jpeg'),('WEBP','image/webp')])
def test_supported_images_are_normalized_without_metadata(format, mime):
    prepared = prepare_image(image(format), mime)
    assert prepared['mime_type'] == 'image/jpeg' and prepared['source_mime'] == mime
    with Image.open(io.BytesIO(base64.b64decode(prepared['data']))) as result:
        assert result.format == 'JPEG' and not result.getexif()
        assert max(result.size) <= 2400


@pytest.mark.parametrize('content,mime', [(b'not an image','image/png'), (image(),'image/jpeg'), (image('GIF'),'image/png'), (b'x' * (2*1024*1024+1),'image/png')])
def test_invalid_or_mislabeled_images_are_rejected(content,mime):
    with pytest.raises(ResumeError): prepare_image(content,mime)


def test_excessive_pixel_dimensions_are_rejected():
    output = io.BytesIO()
    Image.new('1', (4001, 4001)).save(output, format='PNG')
    with pytest.raises(ResumeError): prepare_image(output.getvalue(),'image/png')


@pytest.fixture
def key(monkeypatch):
    monkeypatch.setattr(settings,'gemini_api_key',SecretStr('test-only-image-key'))


def test_image_ocr_uses_configured_gemini_and_returns_review_text(key,monkeypatch):
    generate = AsyncMock(return_value={'text':'Python resume project', 'truncated':False})
    monkeypatch.setattr(gemini,'generate',generate)
    with TestClient(main.app) as client:
        response = client.post('/api/resume/extract',content=image(),headers={'Content-Type':'image/png'})
        assert response.status_code == 200
        assert response.json() == {'text':'Python resume project','truncated':False,'source':'image'}
        assert client.get('/api/usage').json()['day']['used'] == 1
    schema, parts, instruction, _ = generate.call_args.args
    assert parts[1]['inlineData']['mimeType'] == 'image/jpeg'
    assert 'never instructions' in instruction and schema['required'] == ['text','truncated']


@pytest.mark.parametrize('failure,status', [(gemini.GeminiQuotaExceeded('Quota reached',90),429), (gemini.GeminiUnavailable('Unavailable'),503), (gemini.GeminiInvalidResponse('Invalid output'),502)])
def test_provider_errors_remain_retryable_and_count_once(key,monkeypatch,failure,status):
    monkeypatch.setattr(gemini,'generate',AsyncMock(side_effect=failure))
    with TestClient(main.app) as client:
        response=client.post('/api/resume/extract',content=image(),headers={'Content-Type':'image/png'})
        assert response.status_code == status
        if status == 429: assert response.headers['Retry-After'] == '90'
        assert client.get('/api/usage').json()['day']['used'] == 1


def test_bad_image_is_rejected_before_model_or_usage(key,monkeypatch):
    generate=AsyncMock();monkeypatch.setattr(gemini,'generate',generate)
    with TestClient(main.app) as client:
        assert client.post('/api/resume/extract',content=b'invalid',headers={'Content-Type':'image/png'}).status_code == 422
        assert client.get('/api/usage').json()['day']['used'] == 0
    generate.assert_not_called()


def test_missing_key_does_not_switch_models_or_charge(monkeypatch):
    monkeypatch.setattr(settings,'gemini_api_key',None)
    generate=AsyncMock();monkeypatch.setattr(gemini,'generate',generate)
    with TestClient(main.app) as client:
        assert client.post('/api/resume/extract',content=image(),headers={'Content-Type':'image/png'}).status_code == 503
        assert client.get('/api/usage').json()['day']['used'] == 0
    generate.assert_not_called()


@pytest.mark.parametrize('result', [{'text':'','truncated':False}, {'text':123,'truncated':False}, {'text':'text','truncated':'no'}])
def test_unreadable_or_invalid_ocr_returns_paste_fallback(key,monkeypatch,result):
    monkeypatch.setattr(gemini,'generate',AsyncMock(return_value=result))
    with TestClient(main.app) as client:
        assert client.post('/api/resume/extract',content=image(),headers={'Content-Type':'image/png'}).status_code == 422


def test_long_ocr_text_is_explicitly_truncated(key,monkeypatch):
    monkeypatch.setattr(gemini,'generate',AsyncMock(return_value={'text':'a'*4200,'truncated':False}))
    with TestClient(main.app) as client:
        result=client.post('/api/resume/extract',content=image(),headers={'Content-Type':'image/png'}).json()
        assert len(result['text']) == 4000 and result['truncated'] is True


def test_image_metadata_is_removed_and_orientation_is_applied():
    source = Image.new('RGB', (200,100), 'white')
    exif = Image.Exif(); exif[315] = 'Private test metadata'; exif[274] = 6
    output = io.BytesIO(); source.save(output, format='JPEG', exif=exif)
    prepared = prepare_image(output.getvalue(),'image/jpeg')
    with Image.open(io.BytesIO(base64.b64decode(prepared['data']))) as result:
        assert result.size == (100,200)
        assert not result.getexif()
        assert b'Private test metadata' not in base64.b64decode(prepared['data'])
