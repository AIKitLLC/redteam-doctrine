# Repro — ub-gates fixtures (issue #37)

Measured 2026-10-28 on a combined fixture project holding all four fixture
modules plus the two test files (fixture commit `74308e4` in the measuring
workspace; the modules in this corpus are byte-identical copies).

Setup (one time; the tools install themselves on first run — that network
touch is exactly the G3 finding in issue #37, so measure cold once, then
only quote warm runs):

```bash
git clone https://github.com/unclebob/crapper && git -C crapper checkout 6fd92c4c9bcc56efb64a2f8743d5a2993bcfd42d
git clone https://github.com/unclebob/dryer   && git -C dryer   checkout 66ff6d21a42c04afcad89c78a80066176d1294b0
git clone https://github.com/unclebob/mutator && git -C mutator checkout a5a0cb803b66e0cdb8bf471b3b08af701d424a41
# mutator requires crapper as a sibling directory (../crapper)
```

Run from the fixture project root (Python project with `pyproject.toml`,
pytest + coverage in a venv, `src/` on the test path via `conftest.py`):

```bash
<tools>/crapper/crapper                      # writes .metrics/crap.edn
<tools>/dryer/dryer --threshold 0.80         # writes .metrics/dry.edn
<tools>/mutator/mutator src/planted_mutation.py   # exit 3 = survivor
<tools>/mutator/mutator src/clean_code.py         # exit 0 = all killed
```

Expected values: `fixtures/golden/ub-gates-expected.json`.
Expectation check at measurement time: 9/9 PASS.
