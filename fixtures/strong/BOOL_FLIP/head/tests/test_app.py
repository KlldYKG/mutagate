from app import feature_on


def test_feature_flag_is_on():
    assert feature_on()
