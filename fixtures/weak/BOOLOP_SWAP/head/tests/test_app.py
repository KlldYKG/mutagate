from app import can_checkout


def test_member_with_ticket_can_checkout():
    assert can_checkout(True, True)
