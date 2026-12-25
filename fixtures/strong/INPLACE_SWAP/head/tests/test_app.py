from app import apply_fee


def test_adds_fee_to_balance():
    assert apply_fee(10, 3) == 13
