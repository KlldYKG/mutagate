from app import label


def test_label_returns_the_given_name():
    assert label("Ada") == "Ada"
