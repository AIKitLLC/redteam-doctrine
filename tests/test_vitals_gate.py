import json
from pathlib import Path

import pytest

from pr_redteam.vitals_gate import evaluate_vitals, main

DIR = Path(__file__).parent.parent / "fixtures" / "vitals"


def load(name: str) -> dict:
    return json.loads((DIR / f"{name}.json").read_text())


def gates(result: dict) -> set[str]:
    return {finding["gate"] for finding in result["findings"]}


def test_clean_runs_pass() -> None:
    result = evaluate_vitals(load("budget"), [load("clean-run-1"), load("clean-run-2")])
    assert result == {"verdict": "pass", "findings": []}


@pytest.mark.parametrize(("fixture", "gate"), [
    ("planted-over-budget", "vitalsWorkOverBudget"),
    ("planted-not-measured", "vitalsNotMeasured"),
    ("planted-physical-in-work", "vitalsPhysicalInWork"),
])
def test_planted_receipt_blocks(fixture: str, gate: str) -> None:
    result = evaluate_vitals(load("budget"), [load(fixture), load(fixture)])
    assert result["verdict"] == "block"
    assert gates(result) == {gate}


def test_counter_that_does_not_repeat_blocks() -> None:
    result = evaluate_vitals(load("budget"), [load("clean-run-1"), load("planted-not-deterministic")])
    assert result["verdict"] == "block"
    assert gates(result) == {"vitalsNotDeterministic"}


def test_other_input_blocks() -> None:
    run = load("clean-run-1")
    run["workload"]["inputSha256"] = "0" * 64
    assert gates(evaluate_vitals(load("budget"), [run, run])) == {"vitalsWorkloadChanged"}


@pytest.mark.parametrize("change", ["raise", "remove"])
def test_loosened_budget_blocks(change: str) -> None:
    budget = load("planted-raised-budget")
    if change == "remove":
        del budget["work"]["framesPainted"]
    result = evaluate_vitals(budget, [load("clean-run-1"), load("clean-run-2")], load("budget"))
    assert gates(result) == {"vitalsBudgetRaised"}


def test_slow_machine_only_warns() -> None:
    run = load("clean-run-1")
    run["physical"]["coldWallMs"]["value"] = 60_000
    result = evaluate_vitals(load("budget"), [run, load("clean-run-2")])
    assert result["verdict"] == "warn"


def test_unreadable_evidence_is_not_a_verdict(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    broken = tmp_path / "r.json"
    broken.write_text("{}")
    assert main([str(DIR / "budget.json"), str(broken), str(broken)]) == 2
    assert json.loads(capsys.readouterr().out)["verdict"] is None
    # One run proves nothing about repetition.
    assert main([str(DIR / "budget.json"), str(DIR / "clean-run-1.json")]) == 2
