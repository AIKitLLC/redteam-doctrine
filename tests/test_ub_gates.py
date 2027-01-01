import json
import subprocess
import os
from pathlib import Path

import jsonschema
import pytest

from pr_redteam.core import build_verdict
from pr_redteam.ub_gates import EdnError, evaluate_ub_gates, parse_edn

SCHEMA = json.loads(
    (Path(__file__).parent.parent / "schema" / "verdict.schema.json").read_text()
)
UB_FIXTURES = Path(__file__).parent / "fixtures" / "ub"


# --- EDN reader -----------------------------------------------------------


def test_parse_edn_nested_map_and_vector() -> None:
    data = parse_edn('{:entries [{:name "f" :crap 3.5} {:name "g" :crap nil}]}')
    assert data == {"entries": [{"name": "f", "crap": 3.5},
                                {"name": "g", "crap": None}]}


def test_parse_edn_scalars_and_string_escapes() -> None:
    data = parse_edn(
        '{:i -7 :f 0.80 :t true :f2 false :n nil :s "a \\"b\\" c" :k :killed}'
    )
    assert data == {"i": -7, "f": 0.8, "t": True, "f2": False, "n": None,
                    "s": 'a "b" c', "k": "killed"}


def test_parse_edn_rejects_garbage() -> None:
    with pytest.raises(EdnError):
        parse_edn("{:entries [")


@pytest.mark.parametrize("escape", ["\\uZZZZ", "\\u+041", "\\u41"])
def test_parse_edn_rejects_malformed_unicode_escape(escape: str) -> None:
    with pytest.raises(EdnError):
        parse_edn(f'"{escape}"')


@pytest.mark.parametrize("text", [
    '{:entries [{:name "\\uZZZZ"}]}', "[" * 100_000, "{:entries " + "9" * 5_000 + "}",
], ids=["unicode", "nesting", "huge-integer"])
@pytest.mark.parametrize("name, check", [
    ("crap.edn", "crap"), ("dry.edn", "duplication"), ("mutate/a.edn", "mutation"),
])
def test_unreadable_snapshot_is_unsupported_not_an_exception(
    tmp_path: Path, text: str, name: str, check: str,
) -> None:
    path = tmp_path / name
    path.parent.mkdir(exist_ok=True)
    path.write_text(text)
    assert evaluate_ub_gates(tmp_path)["checks"][check] == "unsupported"


def test_duplicate_candidate_with_non_map_side_is_still_counted(tmp_path: Path) -> None:
    (tmp_path / "dry.edn").write_text('{:candidates [{:score 0.99 :left "x" :right 3}]}')
    result = evaluate_ub_gates(tmp_path)
    assert result["checks"]["duplication"] == "measured"
    assert result["counters"]["duplicatePairsOverThreshold"] == 1


@pytest.mark.skipif(os.geteuid() == 0, reason="root ignores directory permissions")
@pytest.mark.parametrize("locked, checks", [
    (".", {"crap": "unsupported", "duplication": "unsupported", "mutation": "unsupported"}),
    ("mutate", {"crap": "notRun", "duplication": "notRun", "mutation": "unsupported"}),
])
def test_unreadable_directory_is_unsupported(tmp_path: Path, locked: str, checks: dict) -> None:
    (tmp_path / "mutate").mkdir()
    target = tmp_path / locked
    target.chmod(0)
    try:
        assert evaluate_ub_gates(tmp_path)["checks"] == checks
    finally:
        target.chmod(0o700)


# --- evaluate_ub_gates against the measured snapshots ---------------------


def test_ub_gates_match_golden_expectations() -> None:
    result = evaluate_ub_gates(UB_FIXTURES)
    # Golden (fixtures/golden/ub-gates-expected.json): CRAP entries 756.0,
    # 20.0, 20.0 are > 10; 2.0 and 1.0 are not.
    assert result["counters"]["crapFunctionsOverThreshold"] == 3
    assert result["counters"]["duplicatePairsOverThreshold"] == 1
    # planted classify: 1 survivor; clean is_adult: 0 survivors.
    assert result["tests"]["mutationSurvivorsSampled"] == 1
    assert result["checks"] == {"crap": "measured",
                                "duplication": "measured",
                                "mutation": "measured"}
    gates = {finding["gate"] for finding in result["findings"]}
    assert gates == {"crapFunctionsOverThreshold",
                     "duplicatePairsOverThreshold",
                     "mutationSurvivorsSampled"}


def test_ub_gates_missing_dir_is_not_run(tmp_path: Path) -> None:
    result = evaluate_ub_gates(tmp_path / "no-such-dir")
    assert result["checks"] == {"crap": "notRun",
                                "duplication": "notRun",
                                "mutation": "notRun"}
    assert result["counters"]["crapFunctionsOverThreshold"] == 0
    assert result["tests"]["mutationSurvivorsSampled"] == 0


def test_ub_gates_corrupt_snapshot_is_unsupported(tmp_path: Path) -> None:
    (tmp_path / "crap.edn").write_text("{:entries [ not-edn")
    result = evaluate_ub_gates(tmp_path)  # must not raise
    assert result["checks"]["crap"] == "unsupported"


def test_ub_gates_all_nil_crap_is_unsupported(tmp_path: Path) -> None:
    (tmp_path / "crap.edn").write_text(
        '{:entries [{:name "f" :namespace "m" :crap nil}]}'
    )
    result = evaluate_ub_gates(tmp_path)
    assert result["checks"]["crap"] == "unsupported"
    assert result["counters"]["crapFunctionsOverThreshold"] == 0


def test_ub_gates_respects_thresholds(tmp_path: Path) -> None:
    result = evaluate_ub_gates(UB_FIXTURES, crap_threshold=100,
                                dup_threshold=1.1)
    # Only CRAP 756.0 stays over 100; similarity 1.0 is under 1.1.
    assert result["counters"]["crapFunctionsOverThreshold"] == 1
    assert result["counters"]["duplicatePairsOverThreshold"] == 0


# --- build_verdict integration --------------------------------------------


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(repo), *args], capture_output=True, text=True,
        check=True,
    ).stdout.strip()


@pytest.fixture()
def repo(tmp_path: Path) -> Path:
    subprocess.run(["git", "init", "-b", "main", "-q", str(tmp_path)],
                   check=True)
    _git(tmp_path, "config", "user.name", "fixture")
    _git(tmp_path, "config", "user.email", "fixture@example.invalid")
    (tmp_path / "app.py").write_text("def answer():\n    return 42\n")
    _git(tmp_path, "add", "-A")
    _git(tmp_path, "commit", "-q", "-m", "base")
    (tmp_path / "app.py").write_text("def answer():\n    return 43\n")
    _git(tmp_path, "add", "-A")
    _git(tmp_path, "commit", "-q", "-m", "change")
    return tmp_path


def test_build_verdict_without_ub_dir_has_no_ub_keys(repo: Path) -> None:
    base = _git(repo, "rev-parse", "HEAD~1")
    head = _git(repo, "rev-parse", "HEAD")
    verdict = build_verdict(repo, base, head, "test", "1")
    jsonschema.validate(verdict, SCHEMA)
    assert "crapFunctionsOverThreshold" not in verdict["counters"]
    assert "duplicatePairsOverThreshold" not in verdict["counters"]
    assert "crap" not in verdict["checks"]


def test_build_verdict_with_ub_dir_is_advisory(repo: Path) -> None:
    base = _git(repo, "rev-parse", "HEAD~1")
    head = _git(repo, "rev-parse", "HEAD")
    plain = build_verdict(repo, base, head, "test", "1")
    with_ub = build_verdict(repo, base, head, "test", "1",
                            ub_metrics_dir=str(UB_FIXTURES))
    jsonschema.validate(with_ub, SCHEMA)
    # Phase 1: ub evidence merges in, the verdict word does not move.
    assert with_ub["verdict"] == plain["verdict"]
    assert with_ub["counters"]["crapFunctionsOverThreshold"] == 3
    assert with_ub["counters"]["duplicatePairsOverThreshold"] == 1
    assert with_ub["tests"]["mutationSurvivorsSampled"] == 1
    assert with_ub["checks"]["crap"] == "measured"
    assert with_ub["checks"]["duplication"] == "measured"
    assert with_ub["checks"]["mutation"] == "measured"
