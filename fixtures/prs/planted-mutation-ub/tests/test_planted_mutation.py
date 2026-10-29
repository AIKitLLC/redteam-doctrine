from planted_mutation import classify


def test_classify_hollow():
    # HOLLOW on purpose: non-boundary input, weak assertion.
    # The x < 10 -> x <= 10 mutant produces the same result here.
    result = classify(5)
    assert result is not None
