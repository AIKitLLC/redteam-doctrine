import json
from pathlib import Path

import pytest

from pr_redteam.vitals_gate import evaluate_vitals, main

DIR = Path(__file__).parent.parent / "fixtures" / "vitals"
CLEAN = str(DIR / "clean-run.json")
BUDGETS = [f"--base-budget={DIR / 'budget.json'}", str(DIR / "budget.json")]


def load(name: str) -> dict:
    return json.loads((DIR / f"{name}.json").read_text())


def gates(result: dict) -> set[str]:
    return {finding["gate"] for finding in result["findings"]}


def test_clean_run_passes() -> None:
    result = evaluate_vitals(load("budget"), [load("clean-run"), load("clean-run")], load("budget"))
    assert result == {"verdict": "pass", "findings": []}


@pytest.mark.parametrize(("fixture", "gate"), [
    ("planted-over-budget", "vitalsWorkOverBudget"),
    ("planted-not-measured", "vitalsNotMeasured"),
    ("planted-physical-in-work", "vitalsPhysicalInWork"),
])
def test_planted_receipt_blocks(fixture: str, gate: str) -> None:
    result = evaluate_vitals(load("budget"), [load(fixture), load(fixture)], load("budget"))
    assert result["verdict"] == "block"
    assert gates(result) == {gate}


def test_counter_that_does_not_repeat_blocks() -> None:
    result = evaluate_vitals(load("budget"), [load("clean-run"), load("planted-not-deterministic")], load("budget"))
    assert result["verdict"] == "block"
    assert gates(result) == {"vitalsNotDeterministic"}


def test_other_input_blocks() -> None:
    run = load("clean-run")
    run["workload"]["inputSha256"] = "0" * 64
    assert gates(evaluate_vitals(load("budget"), [run, run], load("budget"))) == {"vitalsWorkloadChanged"}


@pytest.mark.parametrize("change", ["raise", "remove"])
def test_loosened_budget_blocks(change: str) -> None:
    budget = load("planted-raised-budget")
    if change == "remove":
        del budget["work"]["framesPainted"]
    result = evaluate_vitals(budget, [load("clean-run"), load("clean-run")], load("budget"))
    assert gates(result) == {"vitalsBudgetRaised"}


def test_slow_machine_only_warns() -> None:
    run = load("clean-run")
    run["physical"]["coldWallMs"]["value"] = 60_000
    result = evaluate_vitals(load("budget"), [run, load("clean-run")], load("budget"))
    assert result["verdict"] == "warn"


def test_unreadable_evidence_is_not_a_verdict(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    broken = tmp_path / "r.json"
    broken.write_text("{}")
    assert main([*BUDGETS, str(broken), str(broken)]) == 2
    assert json.loads(capsys.readouterr().out)["verdict"] is None
    # One run proves nothing about repetition.
    assert main([*BUDGETS, str(DIR / "clean-run.json")]) == 2


def test_base_budget_cannot_be_forgotten() -> None:
    with pytest.raises(SystemExit) as stopped:
        main([str(DIR / "planted-raised-budget.json"), CLEAN, CLEAN])
    assert stopped.value.code == 2


def test_new_budget_says_base_was_not_compared(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--new-budget", str(DIR / "budget.json"), CLEAN, CLEAN]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["verdict"] == "warn"
    assert gates(result) == {"vitalsBaseNotCompared"}


@pytest.mark.parametrize("limit", ['"145"', "NaN", "Infinity", "-1", "null"])
@pytest.mark.parametrize("target", ["budget", "base"])
def test_ceiling_that_cannot_be_compared_is_not_a_verdict(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], limit: str, target: str
) -> None:
    good = DIR / "budget.json"
    bad = tmp_path / "budget.json"
    bad.write_text(good.read_text().replace('"framesPainted": 145', f'"framesPainted": {limit}'))
    budget, base = (bad, good) if target == "budget" else (good, bad)
    assert main([f"--base-budget={base}", str(budget), CLEAN, CLEAN]) == 2
    assert json.loads(capsys.readouterr().out)["verdict"] is None


@pytest.mark.parametrize("document", ["{}", '{"inputSha256": "%s", "work": {}, "physical": {}}' % ("0" * 64)])
def test_empty_budget_is_not_a_verdict(tmp_path: Path, document: str) -> None:
    empty, good = tmp_path / "empty.json", DIR / "budget.json"
    empty.write_text(document)
    assert main([f"--base-budget={empty}", str(good), CLEAN, CLEAN]) == 2
    assert main([f"--base-budget={good}", str(empty), CLEAN, CLEAN]) == 2


def test_counter_without_budget_warns() -> None:
    run = load("clean-run")
    run["work"]["bytesRead"] = {"state": "measured", "value": 10**9}
    result = evaluate_vitals(load("budget"), [run, run], load("budget"))
    assert result["verdict"] == "warn"
    assert gates(result) == {"vitalsNotBudgeted"}


@pytest.mark.parametrize("name", ["elapsed", "wall_ms", "latency", "cpuTime", "memoryBytes", "peakRSSKb", "durationNs", "wallMillis", "heapBytes"])
def test_machine_reading_among_counters_blocks(name: str) -> None:
    run = load("clean-run")
    run["work"][name] = {"state": "measured", "value": 1}
    assert gates(evaluate_vitals(load("budget"), [run, run], load("budget"))) == {"vitalsPhysicalInWork"}


@pytest.mark.parametrize("name", ["timeSteps", "secondPassFrames", "durationFrames", "memoryAllocations", "usRecords"])
def test_exact_counter_is_not_taken_for_a_machine_reading(name: str) -> None:
    budget, run = load("budget"), load("clean-run")
    run["work"][name] = {"state": "measured", "value": 1}
    budget["work"][name] = 1
    assert evaluate_vitals(budget, [run, run], budget)["verdict"] == "pass"


@pytest.mark.parametrize(("part", "name"), [("work", "diskBytesWritten"), ("physical", "warmWallMs")])
def test_added_budget_warns(part: str, name: str) -> None:
    budget, run = load("budget"), load("clean-run")
    run[part][name] = {"state": "measured", "value": 1}
    budget[part][name] = 10**12
    result = evaluate_vitals(budget, [run, run], load("budget"))
    assert result["verdict"] == "warn"
    assert gates(result) == {"vitalsBudgetAdded"}


@pytest.mark.parametrize("part", ["outputs", "engineVersion"])
def test_output_or_engine_that_differs_blocks(part: str) -> None:
    other = load("clean-run")
    other[part] = {"filmMp4": "0" * 64} if part == "outputs" else "other"
    assert gates(evaluate_vitals(load("budget"), [load("clean-run"), other], load("budget"))) == {"vitalsNotDeterministic"}


def test_block_exits_1() -> None:
    planted = str(DIR / "planted-over-budget.json")
    assert main([*BUDGETS, planted, planted]) == 1


NESTED = ["[" * depth + "]" * depth for depth in (100, 500, 1_000, 5_000, 200_000)]
REPEATED_KEY = Path(CLEAN).read_text().replace('"framesPainted"', '"framesPainted": {"state": "notRun"}, "framesPainted"')


@pytest.mark.parametrize("text", [*NESTED, REPEATED_KEY], ids=["100", "500", "1000", "5000", "200000", "repeated-key"])
def test_hostile_json_is_not_a_verdict(tmp_path: Path, capsys: pytest.CaptureFixture[str], text: str) -> None:
    path = tmp_path / "r.json"
    path.write_text(text)
    assert main([*BUDGETS, str(path), CLEAN]) == 2
    assert json.loads(capsys.readouterr().out)["verdict"] is None


def test_input_swapped_together_with_budget_blocks() -> None:
    budget, run = load("budget"), load("clean-run")
    budget["inputSha256"] = run["workload"]["inputSha256"] = "0" * 64
    assert gates(evaluate_vitals(budget, [run, run], load("budget"))) == {"vitalsWorkloadChanged"}


def test_two_workload_ids_block() -> None:
    other = load("clean-run")
    other["workload"]["id"] = "other"
    assert gates(evaluate_vitals(load("budget"), [load("clean-run"), other], load("budget"))) == {"vitalsWorkloadChanged"}


def test_run_without_outputs_is_not_a_verdict(tmp_path: Path) -> None:
    run = load("clean-run")
    run["outputs"] = {}
    path = tmp_path / "r.json"
    path.write_text(json.dumps(run))
    assert main([*BUDGETS, str(path), str(path)]) == 2
