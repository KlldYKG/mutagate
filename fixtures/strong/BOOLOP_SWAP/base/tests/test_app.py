from app import can_checkout


def test_member_without_ticket_can_checkout():
    assert can_checkout(False, True)
