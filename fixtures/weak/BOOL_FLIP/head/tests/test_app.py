from app import feature_on


def test_returns_a_boolean():
    assert isinstance(feature_on(), bool)
