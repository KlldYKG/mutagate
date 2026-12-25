from app import can_publish


def test_unverified_user_gets_legacy_access():
    assert can_publish(False)
