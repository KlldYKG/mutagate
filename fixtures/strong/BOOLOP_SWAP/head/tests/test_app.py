from app import can_checkout


def test_requires_both_ticket_and_membership():
    assert can_checkout(True, True)
    assert not can_checkout(True, False)
    assert not can_checkout(False, True)
