# Vitals — speed, memory and disk decided in code

Status: proposed. Owner merge is the acceptance.

Vitals are what a program spends: work, memory, disk, time. This
standard makes the first three a property of the code and its input, so
they can be gated like any other fact. Time stays a measurement.

## Rules

- **V1 Two kinds of number.** *Work* is what the program did: items
  processed, bytes planned, bytes written, cache hits. It is an exact
  integer and repeats for the same input on every machine. *Physical* is
  what the machine did: wall time, peak footprint. The two never share a
  record section, a hash or a gate level. When reporting physical
  footprint across multi-process or host/worker topologies, report
  **total host + worker RSS and bundle size** alongside child/kernel
  numbers, on identical workload scale and resolution (principle 15;
  `docs/COMPARISON.md`).
- **V2 Admission before allocation.** Every buffer, file and loop whose
  size depends on input has a named ceiling in one limits module. The
  size is computed and compared before memory is taken. A breach is an
  error that names the limit, the value and the ceiling; never a crash,
  never a silent truncation.
- **V3 The machine does not choose limits.** No ceiling is derived from
  free memory, core count or an environment default. The same input is
  accepted or refused everywhere.
- **V4 Counters live beside the work.** Code that does the work counts
  it. A report adds nothing it did not count. Independent counters must
  reconcile (`painted + held = frames`).
- **V5 A disk cache is bounded, self-checking and optional.**
  - Key: a hash of every input that can change a byte, engine version
    included.
  - Entry: carries a digest of its payload. Torn or edited is a miss.
  - Bounds: bytes and entries, enforced by the writer in the same run,
    not by a cleanup job.
  - Age: a logical clock, not file time. The same history evicts the
    same entries.
  - Failure: an unwritable cache costs time, never correctness, and is
    reported as `degraded`.
- **V6 Same input, same bytes.** A cold run, a second cold run and a
  warm run give identical output. No timestamps, no hash-order, no
  floating point where platforms may differ. Where a runtime exposes
  multiple GC modes, verify dual-GC bit-exact artifact SHA-256 hashes
  and record exact commit SHA plus host environment metadata
  (`docs/AUDITOR-PROTOCOL.md`).
- **V7 Budgets are measured, then only tighten.** A work budget equals
  the measured count. Raising or removing one is an owner decision with
  a written reason. Physical budgets carry headroom and use the median
  of three sequential runs; alone they warn, they do not block.
- **V8 Zero says where it came from.** Each reading is `measured`,
  `unsupported` or `notRun` (principle 11). A reading below the clock's
  resolution is "under 10 ms", not 0. A harness that could not measure
  exits 2; it never passes.
- **V9 The guard is tested by breaking it.** For each limit, eviction
  rule and digest check there is a planted fault that a test catches.

## Receipt and gate

A run writes a receipt (`schema/vitals.schema.json`). The gate compares
two receipts of one workload with a budget:

```bash
python -m pr_redteam.vitals_gate BUDGET RUN1 RUN2 --base-budget BASE
```

`BASE` is the budget on the base commit. A workload that has no budget
there yet passes `--new-budget` instead, which warns. One of the two is
required. Budgets follow `schema/vitals-budget.schema.json`; a ceiling
that is not a whole number gives no verdict.

| Gate | Level | Fires when |
|---|---|---|
| `vitalsWorkloadChanged` | block | input is not the budgeted input, the budgeted input is not the base input, or the workload ids differ |
| `vitalsNotDeterministic` | block | work, outputs or version differ between runs |
| `vitalsPhysicalInWork` | block | a time or footprint sits among exact counters |
| `vitalsWorkOverBudget` | block | a counter exceeds its budget |
| `vitalsNotMeasured` | block (work), warn (physical) | a budgeted reading was not taken |
| `vitalsBudgetRaised` | block | a budget is higher than the base, or was removed |
| `vitalsPhysicalOverBudget` | warn | time or footprint exceeds its budget |
| `vitalsNotBudgeted` | warn | a reading was taken but has no budget |
| `vitalsBudgetAdded` | warn | a budget is new, so the base has nothing to compare it with |
| `vitalsBaseNotCompared` | warn | `--new-budget` was given |

`vitalsPhysicalInWork` reads words in the counter's name (`elapsed`,
`wall_ms`, `memoryBytes`), most of them only at its end. Names are the
contract: a machine reading named otherwise is not caught here, only if
it fails to repeat. A work counter that the gate flags needs a different
name.

Exit 0 pass or warn, 1 block, 2 no verdict. It is not wired into
`verdict.json`; that would be a separate step, as with the ub gates.

## Evidence for this proposal

- Planted bad: `fixtures/vitals/planted-*.json`, each blocks with exactly
  the gate it was made for (`tests/test_vitals_gate.py`).
- Clean: `fixtures/vitals/clean-run.json`, one recorded run of the
  reference implementation on an Apple M5 Pro. The tests pass it twice,
  so it shows that the gate accepts equal receipts, not that the
  program repeats. That needs a second recorded run.
- Runtime: 0.09 s for one gate run on the same machine.

Reference implementation: a film renderer written in Alien, in a private
repository, so readers here can check the receipt but not the code.
Limits, counters and eviction rules are leaf modules there: they import
nothing from the engine, so each is tested and mutated alone.
One workload and one engine: that shows the rules can be followed, not
that they fit every program.

## Where this comes from

| Practice | Source | Taken | Changed |
|---|---|---|---|
| Counts gate, wall time informs | Alien `bench/perf_guard`; [CodSpeed](https://codspeed.io/docs/instruments/cpu); [tak](https://tak.jdx.dev/guide/methodology) | V1, V7 | The program counts its own domain work, so no Linux-only profiler is needed |
| Budgets in git, ratchet, harness error is not a pass | Alien `bench/perf_guard` | V7, V8 | Removing a budget counts as raising it |
| Limits checked before allocation | Alien codec limits | V2 | Extended from decoders to every input-sized buffer |
| Cache sized from available memory | [Remotion](https://www.remotion.dev/docs/options/offthreadvideo-cache-size-in-bytes) | — | Rejected by V3: the same job can pass on one machine and be killed on another |
| Disk cache trimmed by age and size | [Bazel](https://bazel.googlesource.com/bazel/+/refs/heads/release-9.1.1/src/tools/diskcache/README.md) | V5 | Bounded by default, by the writer, by a logical clock instead of mtime |

External rows rest on those pages as read on 2026-12-31. This is a
proposal built from them, not a published industry standard.

## Not covered

- Garbage-collected heap growth in long-running services: needs a growth
  test over repeated requests, not a single receipt.
- Hard process memory caps on macOS: `ALIEN_MAX_HEAP` has no effect there
  in Alien v0.1.1. V2 bounds what the code asks for, not what the runtime
  or a system framework adds. `peakFootprintKb` is the check on that gap.
