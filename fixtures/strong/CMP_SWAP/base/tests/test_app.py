from app import can_access


def test_allows_adult_above_boundary():
    assert can_access(19)
