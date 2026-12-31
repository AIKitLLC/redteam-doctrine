"""Gate for vitals receipts (docs/VITALS.md). Reads JSON, runs nothing, needs no network.

    python -m pr_redteam.vitals_gate BUDGET RECEIPT RECEIPT [--base-budget BASE]

Two receipts of the same workload are required: one run cannot show that a counter repeats.
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any

import jsonschema

SCHEMA = Path(__file__).parent.parent / "schema" / "vitals.schema.json"
# Names that belong to the machine, not to the program.
PHYSICAL_NAME = re.compile(r"(Ns|Us|Ms|Seconds|Rss\w*|Footprint\w*)$")


def _finding(gate: str, level: str, name: str, detail: str) -> dict[str, str]:
    return {"gate": gate, "level": level, "name": name, "detail": detail}


def evaluate_vitals(
    budget: dict[str, Any],
    receipts: list[dict[str, Any]],
    base_budget: dict[str, Any] | None = None,
) -> dict[str, Any]:
    if len(receipts) < 2:
        raise ValueError("two receipts of the same workload are required")
    schema = json.loads(SCHEMA.read_text())
    for receipt in receipts:
        jsonschema.validate(receipt, schema)

    found: list[dict[str, str]] = []
    first = receipts[0]
    for receipt in receipts:
        got = receipt["workload"]["inputSha256"]
        if got != budget["inputSha256"]:
            found.append(_finding("vitalsWorkloadChanged", "block", "inputSha256", f"{got} is not the budgeted input"))
    for part in ("work", "outputs", "engineVersion"):
        if any(receipt[part] != first[part] for receipt in receipts[1:]):
            found.append(_finding("vitalsNotDeterministic", "block", part, "differs between runs of the same input"))
    for name in first["work"]:
        if PHYSICAL_NAME.search(name):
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
            old = (base_budget or budget)[part].get(name, limit)
            if limit > old:
                found.append(_finding("vitalsBudgetRaised", "block", name, f"{old} -> {limit}: owner decision"))
        for name in (base_budget or budget)[part]:
            if name not in budget[part]:
                found.append(_finding("vitalsBudgetRaised", "block", name, "budget removed: owner decision"))

    unique = sorted({json.dumps(item, sort_keys=True) for item in found})
    findings = [json.loads(item) for item in unique]
    levels = {item["level"] for item in findings}
    verdict = "block" if "block" in levels else "warn" if "warn" in levels else "pass"
    return {"verdict": verdict, "findings": findings}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("budget", type=Path)
    parser.add_argument("receipts", type=Path, nargs="+")
    parser.add_argument("--base-budget", type=Path)
    args = parser.parse_args(argv)
    try:
        result = evaluate_vitals(
            json.loads(args.budget.read_text()),
            [json.loads(path.read_text()) for path in args.receipts],
            json.loads(args.base_budget.read_text()) if args.base_budget else None,
        )
    except (OSError, ValueError, KeyError, jsonschema.ValidationError) as error:
        # A gate that could not read its evidence has no verdict (principle 9).
        print(json.dumps({"verdict": None, "error": str(error).splitlines()[0]}))
        return 2
    print(json.dumps(result, indent=2, sort_keys=True))
    return 1 if result["verdict"] == "block" else 0


if __name__ == "__main__":
    raise SystemExit(main())
