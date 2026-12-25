from app import label


def test_default_label():
    assert label("Ada") == "user"
