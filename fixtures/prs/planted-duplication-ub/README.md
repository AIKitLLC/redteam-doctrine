# Fixture: planted-duplication-ub

- Gate: `duplicatePairsOverThreshold` (rule proposal issue #37)
- File: `planted_dup.py` — `summarize_orders` (lines 9–23) and `summarize_refunds` (lines 26–40) share the same structure; only local names, literals, and the compared threshold differ.
- Measured 2026-10-28 with `unclebob/dryer` @ `66ff6d21a42c04afcad89c78a80066176d1294b0`:
  - similarity: 1.0 (Jaccard over structural fingerprints), 143 normalized nodes each
  - found at dryer's default threshold 0.82 and at the policy threshold 0.80; no false pairs among the other fixture functions
- Expected when the adapter lands: `duplicatePairsOverThreshold >= 1` at policy threshold 0.80 (always passed explicitly as `--threshold 0.80`), `checks.duplication = "measured"`.
