# Fixture: planted-mutation-ub

- Gate: `tests.mutationSurvivorsSampled` (rule proposal issue #37)
- Files: `planted_mutation.py` — `classify(x): return "low" if x < 10 else "high"`; `tests/test_planted_mutation.py` — hollow test: calls `classify(5)` only and asserts the result is not None.
- Measured 2026-10-28 with `unclebob/mutator` @ `a5a0cb803b66e0cdb8bf471b3b08af701d424a41` (crapper sibling at the pin in the golden file):
  - sites 1, killed 0, survived 1, uncovered 0
  - surviving mutant: `planted_mutation.py:5  < -> <=`
  - mutator exit code: 3, on both the cold and the warm (differential) run
- Expected when the adapter lands: `mutationSurvivorsSampled >= 1` at PR-Deep, `checks.mutation = "measured"`.
