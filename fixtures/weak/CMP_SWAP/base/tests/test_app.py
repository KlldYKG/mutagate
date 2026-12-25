from app import can_access


def test_allows_typical_adult():
    assert can_access(20)
