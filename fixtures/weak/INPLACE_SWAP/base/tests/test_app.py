from app import apply_fee


def test_zero_fee_keeps_balance():
    assert apply_fee(10, 0) == 10
