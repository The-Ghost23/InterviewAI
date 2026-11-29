"""Legacy business-flow tests run as one explicit authenticated test user."""
from uuid import UUID
import pytest
from app.main import app
from app.auth import current_user
TEST_USER = UUID('11111111-1111-4111-8111-111111111111')

@pytest.fixture(autouse=True)
def authenticated_business_tests(request, monkeypatch):
    from app import main
    from app.sessions import SessionStore
    monkeypatch.setattr(main, "store", SessionStore())
    if not request.module.__name__.endswith('test_usage'):
        from app.config import settings
        monkeypatch.setattr(settings,'ai_requests_per_minute',100)
        monkeypatch.setattr(settings,'ai_requests_per_day',1000)
        monkeypatch.setattr(settings,'ai_global_requests_per_day',10000)

    if request.module.__name__.endswith('test_auth'):
        yield
        return
    previous = dict(app.dependency_overrides)
    app.dependency_overrides[current_user] = lambda: TEST_USER
    yield
    app.dependency_overrides.clear()
    app.dependency_overrides.update(previous)
