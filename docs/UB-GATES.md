# UB gates — vendoring and run contract (issue #37)

The ub gates add three counters from Uncle Bob's ub-mode tools to the
verdict: CRAP per changed function (crapper), structural duplication
(dryer), and mutation survivors (mutator). Thresholds are the owner's
stamped starting points (D1, 2026-10-28): CRAP 10, duplication
similarity 0.80, min-lines 4, min-nodes 20 (see the `ubGates` block in
`policy/*.json`). The schema path is D3: the new counters and checks
are optional in schema 1.x and become required at schemaVersion 2.

## Pins (SPEC gate G3: PinnedAndOffline)

Tools are vendored at exactly these commits (same pins as
`fixtures/golden/ub-gates-expected.json`); a version bump is a policy
change, never an in-place upgrade of a checkout a gate depends on.

| Tool | Repo | Pinned commit | License |
|---|---|---|---|
| crapper | `unclebob/crapper` | `6fd92c4c9bcc56efb64a2f8743d5a2993bcfd42d` | 0BSD |
| dryer | `unclebob/dryer` | `66ff6d21a42c04afcad89c78a80066176d1294b0` | 0BSD |
| mutator | `unclebob/mutator` | `a5a0cb803b66e0cdb8bf471b3b08af701d424a41` | 0BSD |
| ub-mode (skill) | `unclebob/ub-mode` | `57a8bdd28e45ed41900ace0bafa2ff76dd9ed70f` | — |

## Required layout

The three tool checkouts sit side by side in one vendoring directory:

```text
<vendor>/
  crapper/
  dryer/
  mutator/
```

The layout is not cosmetic: mutator resolves its function names and
namespaces from a sibling `../crapper` checkout, so crapper must be
present at exactly that relative path before any mutation run.

## Offline pre-install (the G3 fix)

As shipped, each tool creates its own `.venv` and pip-installs itself
the first time it runs, and crapper can install coverage tooling for
the target project. Measured directly (issue #37): the first cold run
downloaded `tree-sitter-language-pack` from PyPI. Installing at gate
time would violate G3 and make gate output depend on the network, so
installation is a separate vendoring step, done once, outside gate
runs:

1. Clone the three repos at the pins above into the layout above.
2. Run each tool once against any scratch project so its `.venv` is
   created and populated. This is the only step allowed to touch the
   network.
3. Verify each checkout's `git rev-parse HEAD` still equals its pin
   and that `<tool>/.venv` exists. From this point the vendoring
   directory is treated as read-only input to gate runs.

## Adapter contract

`pr_redteam/ub_gates.py` consumes the tools' machine-form EDN
snapshots only (DOCTRINE principle 10); it never scrapes stdout and
never invokes the tools. Therefore:

- A gate run can never trigger an install or a network fetch. The
  adapter has no code path that runs a tool.
- A tool whose `.venv` is missing at run time is not invoked by
  anything: the run contract below is executed by the surrounding
  harness only against pre-installed checkouts, and if a snapshot is
  absent or unusable the adapter reports that gate as `notRun` or
  `unsupported` in `checks` instead of producing a number
  (DOCTRINE principle 11 — a counter that reads 0 must say whether
  that 0 was measured).
- A snapshot that exists but carries no measurement (every CRAP entry
  is nil because coverage was absent) is `unsupported`, not a pass.
- Any report citing UB gate counters must also disclose untested or
  unmutated glue LOC and any skipped CI suites (`--skip`) so partial
  mutation coverage is never presented as full-surface verification
  (DOCTRINE principles 11 and 15).

## Run contract

Runs are diff-scoped and offline:

- crapper: `--changed --use-existing-coverage` (never let a gate run
  regenerate coverage by installing project tooling).
- dryer: `--changed --threshold 0.80` — the policy value, always
  passed explicitly; dryer's own default is 0.82 and is never relied
  on.
- mutator: PR-Deep profile only, `--changed`, sampled on changed
  functions, timeboxed by `ubGates.mutationMaxSeconds`, and
  `--max-workers 1` for verdict runs — parallel workers and timeouts
  are the one nondeterminism source in these tools, and a verdict run
  must be reproducible (SPEC determinism contract). Survivors are the
  signal; the raw kill rate is not gated on, because a mutant that
  does not compile counts as killed.

## Snapshot locations

The adapter reads one metrics directory (CLI: `--ub-metrics-dir`):

```text
<metrics>/
  crap.edn          crapper snapshot: {:entries [...]}
  dry.edn           dryer snapshot:   {:candidates [...]}
  mutate/
    <namespace>.edn mutator snapshot per namespace: {:forms [...]}
```

Because the snapshots come from `--changed` runs, every entry is
diff-scoped by construction. One mutator quirk the harness must
respect: a mutator run can rewrite other namespaces' snapshots under
`mutate/`, so snapshot files are inputs as a set, never assumed to
have changed only for the target file.

## Phase 1 semantics (this implementation)

Advisory only. When `--ub-metrics-dir` is given, the verdict gains
`counters.crapFunctionsOverThreshold`,
`counters.duplicatePairsOverThreshold`, `tests.mutationSurvivorsSampled`
(real values), the `checks.crap` / `checks.duplication` /
`checks.mutation` applicability fields, and findings for each gate.
The verdict word and routing are computed exactly as before, before
the ub evidence is merged, so ub results cannot change a verdict in
Phase 1. Without `--ub-metrics-dir` the verdict is byte-identical to
the pre-ub gate. Warn (Phase 2) and block (Phase 3) mappings are
separate owner-stamped steps; see the rollout in issue #37.
