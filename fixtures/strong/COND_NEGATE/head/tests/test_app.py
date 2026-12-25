from app import can_publish


def test_only_verified_user_can_publish():
    assert can_publish(True)
    assert not can_publish(False)
