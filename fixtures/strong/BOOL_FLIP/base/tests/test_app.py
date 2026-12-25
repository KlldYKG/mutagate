from app import feature_on


def test_feature_flag_is_off():
    assert not feature_on()
