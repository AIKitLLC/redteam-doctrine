# Fixture: clean-ub-gates

- Gates: all three ub gates (rule proposal issue #37)
- Files: `clean_code.py` — `is_adult(age): return age >= 18`; `tests/test_clean_code.py` — boundary tests at 17 / 18 / 65.
- Measured 2026-10-28 on the combined ub fixture project with the pinned tools in the golden file:
  - CRAP: 1.0 at 100.0% coverage (CC 1 — a bare comparison does not add CC in crapper's Python rules)
  - duplication: no candidate pair involves this function
  - mutation: sites 1, killed 1 (`>= -> >`, killed by the 18-boundary test), survived 0, mutator exit code 0
- Expected when the adapter lands: no ub-gate findings, all three `checks` fields `measured` — a pass because it was measured, not because nothing ran (DOCTRINE principle 11).
