from app import total


def test_adds_fee_to_price():
    assert total(10, 5) == 15
