# Fixture: planted-crap-ub

- Gate: `crapFunctionsOverThreshold` (rule proposal issue #37)
- File: `planted_crap.py` — `complex_decision(a, b, c, d)`, nested branches, deliberately no tests import it.
- Measured 2026-10-28 with `unclebob/crapper` @ `6fd92c4c9bcc56efb64a2f8743d5a2993bcfd42d` on the combined ub fixture project (see `fixtures/golden/ub-gates-expected.json`):
  - complexity (CC): 27
  - coverage: 0.0%
  - CRAP: 756.0 (= 27² × (1 − 0)³ + 27)
- Expected when the adapter lands: `crapFunctionsOverThreshold >= 1` at policy threshold 10, finding at `planted_crap.py` with this function, `checks.crap = "measured"`.
