# Independent Auditor Protocol — live adversarial verification

Status: proposed. Owner merge is the acceptance.

This protocol specifies principles 14 and 16 of `DOCTRINE.md`: how an
independent red-team auditor verifies non-trivial work directly on disk
and by executing live adversarial inputs, rather than auditing by eye or
trusting author-authored summaries.

Benchmark and comparison fairness rules live in `docs/COMPARISON.md`
(principle 15); exact work, memory, and disk ceilings live in
`docs/VITALS.md` (principle 13).

## Rules

- **A1 Independent fresh-context, read-only auditor.** Every non-trivial
  task, benchmark, ranking/comparison, architecture/security change,
  release, or PR requires a red-team pass by an auditor strictly
  separate from the author. The auditor starts in a fresh context, never
  inherits author framing, and keeps the repository working tree
  untouched (`git status` clean before and after the audit).
- **A2 Mandatory delegation embedding.** Every delegated instruction,
  subagent prompt, swarm plan, and workflow specification must embed an
  explicit red-team auditor role and gate before declaring done or
  pushing.
- **A3 Ground-truth verification on disk.** Auditors verify claims
  directly against live source code, Makefiles and build manifests, CI
  workflows, and executable runs on disk. PR bodies, prose summaries,
  and self-reported tables are untrusted claims until independently
  reproduced.
- **A4 Live adversarial probing — SSRF, network, and path jails.** Do
  not audit boundary guards by reading code alone; execute live inputs
  against the target boundary:
  - Hostname case variants (`LOCALHOST`), trailing DNS dots
    (`localhost.`, `*.local.`), and `host:port` forms.
  - Non-dotted IP encodings: decimal (`2130706433`), hexadecimal
    (`0x7f000001`), and octal (`0177.0.0.1`).
  - Reserved ranges: `0.0.0.0/8` and CGNAT `100.64.0.0/10`.
  - Leading/trailing/embedded whitespace and `../` path traversal.
- **A5 Live adversarial probing — injection, framing, and runtime
  surface.** Probe raw stdin, HTTP, and IPC inputs directly:
  - Escaping and control characters: unescaped `"`, `\`, `\r`, `\n`,
    and control bytes (`< 0x20`).
  - Delimiter smuggling (`|`, `:`), XSS/DOM sinks, and DSL/JSON
    injection (assert strict `JSON.parse` acceptance with zero injected
    statements).
  - Supply chain and hidden runtime paths: unpinned external
    dependencies or CDNs, auth boundary checks, **silent
    dual-implementation fallbacks still executing in production**, and
    zero leaks of local paths, usernames, tokens, or secrets.
- **A6 Edge cases, ABI boundaries, and concurrency.** Actively exercise:
  - Empty, malformed, and oversized inputs plus DoS bounds.
  - Numeric and cross-language ABI hazards: `NaN`, `±Inf`, non-integers,
    and **`i32` / `2^32` modulo wraparound** across JS, Swift, C, and
    WASM boundaries.
  - Concurrency and lifecycle hazards: cancellation and race conditions,
    orphan child processes, memory/RSS soak growth across repeated runs,
    and failure paths.
- **A7 Integrity, reproducibility, and P0/P1 closure.**
  - Verify exact commit SHAs, bit-exact artifact SHA-256 hashes
    (including dual-GC checks where a runtime supports multiple GC
    modes), host environment metadata, untouched working tree state,
    honest caveats (no color-washing), and zero fabricated numbers.
  - Every confirmed `P0` or `P1` finding must be fixed and re-verified
    before sign-off, or reported explicitly as an open blocker.
  - Never claim a deliverable is red-teamed unless the independent audit
    actually ran against the exact artifact and commit SHA being
    reported.

## Probe matrix

| Surface | Minimum live adversarial probe set | Failure signal |
|---|---|---|
| Network / SSRF / path jail | `LOCALHOST`, `localhost.`, `foo.local.`, `127.0.0.1:8080`, `2130706433`, `0x7f000001`, `0177.0.0.1`, `0.0.0.0/8`, `100.64.0.0/10`, whitespace padding, `../` traversal | Bypass of allowlist/denylist, unintended egress, or escape outside jail root |
| Framing / injection | Unescaped `"`, `\`, `\r`/`\n`, bytes `< 0x20`, `\|` / `:` smuggling, XSS/DOM payloads, raw stdin/HTTP/IPC JSON/DSL payloads | Malformed JSON (`JSON.parse` error), injected statement/header/command, or unescaped sink |
| Supply chain / fallback | Dependency manifests, CDN URLs, auth checks, production dispatch paths, full diff/artifact grep | Unpinned dep/CDN, broken auth boundary, dead-looking fallback still executing in prod, or secret/local-path leak |
| ABI / edge / concurrency | Empty, malformed, oversized inputs; `NaN`, `±Inf`, non-integers; `2^31`, `2^32`, `2^32 + 1` across JS/Swift/C/WASM; cancel mid-flight; repeated soak iterations | Silent `i32`/`2^32` wraparound, crash/hang, orphan child process, unbounded RSS growth, or unhandled failure path |
| Integrity / repro | Exact `HEAD` SHA, repeated / dual-GC artifact SHA-256, host metadata, `git status --porcelain` | Hash mismatch, unverified SHA, dirty working tree after read-only audit, or unbacked number |

## Relationship to automated gates

Automated gates (`pr_redteam`, `vitals_gate`, `ub_gates`) enforce
deterministic, machine-readable counters on every PR. This protocol
governs the independent adversarial verification pass that complements
those gates when claims span benchmarks, security boundaries, cross-ABI
surfaces, or release readiness. Where a finding reveals a recurring
failure mode, turn it into a deterministic regression fixture and gate
per `CONTRIBUTING.md` (three artifacts: planted bad PR, clean PR,
measured runtime).
