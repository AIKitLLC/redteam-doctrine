from clean_code import is_adult


def test_is_adult_below_boundary():
    assert is_adult(17) is False


def test_is_adult_at_boundary():
    assert is_adult(18) is True


def test_is_adult_above_boundary():
    assert is_adult(65) is True
