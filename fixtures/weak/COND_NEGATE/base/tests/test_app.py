from app import can_publish


def test_returns_something():
    assert can_publish(True) is not None
