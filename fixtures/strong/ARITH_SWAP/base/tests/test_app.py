from app import total


def test_zero_fee_keeps_total():
    assert total(10, 0) == 10
