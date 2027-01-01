"""Gate for vitals receipts (docs/VITALS.md). Reads JSON, runs nothing, needs no network.

    python -m pr_redteam.vitals_gate BUDGET RECEIPT RECEIPT (--base-budget BASE | --new-budget)

Two receipts of the same workload are required: one run cannot show that a counter repeats.
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any

import jsonschema

SCHEMA_DIR = Path(__file__).parent.parent / "schema"
# Words in a counter name that belong to the machine, not to the program.
PHYSICAL_WORDS = frozenset(
    "ns us ms sec secs second seconds minutes time elapsed latency duration rss footprint memory".split()
)


def _finding(gate: str, level: str, name: str, detail: str) -> dict[str, str]:
    return {"gate": gate, "level": level, "name": name, "detail": detail}


def _is_physical(name: str) -> bool:
    words = re.findall(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+", name)
    return any(word.lower() in PHYSICAL_WORDS for word in words)


def _validate(document: Any, schema_name: str) -> None:
    jsonschema.validate(document, json.loads((SCHEMA_DIR / schema_name).read_text()))


def evaluate_vitals(
    budget: dict[str, Any],
    receipts: list[dict[str, Any]],
    base_budget: dict[str, Any] | None,
) -> dict[str, Any]:
    if len(receipts) < 2:
        raise ValueError("two receipts of the same workload are required")
    for receipt in receipts:
        _validate(receipt, "vitals.schema.json")
    for document in (budget, base_budget):
        if document is not None:
            _validate(document, "vitals-budget.schema.json")

    found: list[dict[str, str]] = []
    if base_budget is None:
        found.append(_finding("vitalsBaseNotCompared", "warn", "baseBudget", "notRun: new budget, owner decision"))
        base_budget = budget
    elif base_budget["inputSha256"] != budget["inputSha256"]:
        found.append(_finding("vitalsWorkloadChanged", "block", "inputSha256", "budgeted input differs from the base: owner decision"))
    first = receipts[0]
    for receipt in receipts:
        got = receipt["workload"]["inputSha256"]
        if got != budget["inputSha256"]:
            found.append(_finding("vitalsWorkloadChanged", "block", "inputSha256", f"{got} is not the budgeted input"))
    if any(receipt["workload"]["id"] != first["workload"]["id"] for receipt in receipts[1:]):
        found.append(_finding("vitalsWorkloadChanged", "block", "id", "workload id differs between runs"))
    for part in ("work", "outputs", "engineVersion"):
        if any(receipt[part] != first[part] for receipt in receipts[1:]):
            found.append(_finding("vitalsNotDeterministic", "block", part, "differs between runs of the same input"))
    for name in first["work"]:
        if _is_physical(name):
            found.append(_finding("vitalsPhysicalInWork", "block", name, "machine-dependent reading among exact counters"))

    for part, level in (("work", "block"), ("physical", "warn")):
        for name, limit in budget[part].items():
            for receipt in receipts:
                reading = receipt[part].get(name, {"state": "notRun"})
                if reading["state"] != "measured":
                    found.append(_finding("vitalsNotMeasured", level, name, f"budgeted but {reading['state']}"))
                elif reading["value"] > limit:
                    gate = "vitalsWorkOverBudget" if part == "work" else "vitalsPhysicalOverBudget"
                    found.append(_finding(gate, level, name, f"{reading['value']} > {limit}"))
            old = base_budget[part].get(name, limit)
            if limit > old:
                found.append(_finding("vitalsBudgetRaised", "block", name, f"{old} -> {limit}: owner decision"))
        for name in base_budget[part]:
            if name not in budget[part]:
                found.append(_finding("vitalsBudgetRaised", "block", name, "budget removed: owner decision"))
        for receipt in receipts:
            for name, reading in receipt[part].items():
                known = name in budget[part] or name in base_budget[part]
                reported = part == "work" and _is_physical(name)
                if reading["state"] == "measured" and not known and not reported:
                    found.append(_finding("vitalsNotBudgeted", "warn", name, "measured but has no budget"))

    unique = sorted({json.dumps(item, sort_keys=True) for item in found})
    findings = [json.loads(item) for item in unique]
    levels = {item["level"] for item in findings}
    verdict = "block" if "block" in levels else "warn" if "warn" in levels else "pass"
    return {"verdict": verdict, "findings": findings}


def _reject_constant(name: str) -> None:
    raise ValueError(f"{name} is not a number this gate can compare")


def _load(path: Path) -> Any:
    return json.loads(path.read_text(), parse_constant=_reject_constant)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("budget", type=Path)
    parser.add_argument("receipts", type=Path, nargs="+")
    base = parser.add_mutually_exclusive_group(required=True)
    base.add_argument("--base-budget", type=Path, help="budget on the base commit")
    base.add_argument("--new-budget", action="store_true", help="no base exists yet; reported as a warning")
    args = parser.parse_args(argv)
    try:
        result = evaluate_vitals(
            _load(args.budget),
            [_load(path) for path in args.receipts],
            None if args.new_budget else _load(args.base_budget),
        )
    except (OSError, ValueError, KeyError, jsonschema.ValidationError) as error:
        # A gate that could not read its evidence has no verdict (principle 9).
        print(json.dumps({"verdict": None, "error": str(error).splitlines()[0]}))
        return 2
    print(json.dumps(result, indent=2, sort_keys=True))
    return 1 if result["verdict"] == "block" else 0


if __name__ == "__main__":
    raise SystemExit(main())
