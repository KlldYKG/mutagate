from app import can_access


def test_allows_exactly_eighteen():
    assert can_access(18)


def test_blocks_below_eighteen():
    assert not can_access(17)
