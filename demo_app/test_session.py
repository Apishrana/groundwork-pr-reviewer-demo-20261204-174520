from types import SimpleNamespace

from demo_app.session import is_token_valid


def test_expired_token_is_rejected():
    assert not is_token_valid(SimpleNamespace(expired=True))
