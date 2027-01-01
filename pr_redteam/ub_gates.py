"""ub-gates adapter: CRAP, duplication, and mutation counters (issue #37).

This is the adapter boundary for the ub-mode tools (unclebob/crapper,
unclebob/dryer, unclebob/mutator, pinned in docs/UB-GATES.md). Side
effects live here and only here: this module reads the tools' EDN
snapshots from a metrics directory and nothing else. It never invokes
the tools, so a gate run can never trigger an install or a network
fetch (SPEC gate G3); a missing or unusable snapshot is reported
through the `checks` applicability fields, never as an invented number
(DOCTRINE principle 11).

Contract with the tools: snapshots are produced by `--changed` runs, so
every entry in a snapshot is diff-scoped by construction. Snapshot
locations inside the metrics directory:

- `crap.edn`        (crapper)  entries with :complexity/:coverage/:crap
- `dry.edn`         (dryer)    duplication candidates with :score
- `mutate/*.edn`    (mutator)  per-namespace forms with :survived counts

Phase 1 semantics: advisory. The counters, checks, and findings this
module returns are evidence for the verdict; they never change the
verdict word.
"""

from __future__ import annotations

import re
from pathlib import Path

_MEASURED = "measured"
_UNSUPPORTED = "unsupported"
_NOT_RUN = "notRun"


class EdnError(ValueError):
    """Raised when input is outside the EDN subset this reader supports."""


_TOKEN_END = set(" \t\r\n,[]{}();\"")
_HEX4_RE = re.compile(r"[0-9a-fA-F]{4}")
_INT_RE = re.compile(r"^[+-]?\d+$")
_FLOAT_RE = re.compile(r"^[+-]?(\d+\.\d*|\.\d+|\d+)([eE][+-]?\d+)?$")


def _read_string(text: str, start: int) -> tuple[str, int]:
    out: list[str] = []
    i = start + 1
    while i < len(text):
        ch = text[i]
        if ch == '"':
            return "".join(out), i + 1
        if ch == "\\":
            i += 1
            if i >= len(text):
                break
            esc = text[i]
            if esc == "u":
                digits = text[i + 1:i + 5]
                if not _HEX4_RE.fullmatch(digits):
                    raise EdnError(f"invalid unicode escape: {digits!r}")
                out.append(chr(int(digits, 16)))
                i += 5
                continue
            out.append({"n": "\n", "t": "\t", "r": "\r"}.get(esc, esc))
            i += 1
            continue
        out.append(ch)
        i += 1
    raise EdnError("unterminated string")


def _tokenize(text: str) -> list:
    tokens: list = []
    i = 0
    while i < len(text):
        ch = text[i]
        if ch in " \t\r\n,":
            i += 1
        elif ch == ";":
            end = text.find("\n", i)
            i = len(text) if end == -1 else end + 1
        elif ch in "[]{}()":
            tokens.append(ch)
            i += 1
        elif ch == "#" and i + 1 < len(text) and text[i + 1] == "{":
            tokens.append("#{")
            i += 2
        elif ch == '"':
            value, i = _read_string(text, i)
            tokens.append(("string", value))
        else:
            j = i
            while j < len(text) and text[j] not in _TOKEN_END:
                j += 1
            tokens.append(("atom", text[i:j]))
            i = j
    return tokens


def _atom_value(atom: str):
    if atom == "nil":
        return None
    if atom == "true":
        return True
    if atom == "false":
        return False
    if atom.startswith(":"):
        # Keywords read as their name: snapshot map keys are keywords and
        # lookups in this module use the plain name ("entries", "crap").
        return atom[1:]
    if _INT_RE.match(atom):
        return int(atom)
    if _FLOAT_RE.match(atom):
        return float(atom)
    return atom  # a symbol reads as its name


def _parse_value(tokens: list, pos: int):
    if pos >= len(tokens):
        raise EdnError("unexpected end of input")
    token = tokens[pos]
    if isinstance(token, tuple):
        kind, value = token
        return (_atom_value(value) if kind == "atom" else value), pos + 1
    if token in ("[", "(", "#{"):
        closer = {"[": "]", "(": ")", "#{": "}"}[token]
        items: list = []
        pos += 1
        while True:
            if pos >= len(tokens):
                raise EdnError(f"unterminated collection, expected {closer}")
            if tokens[pos] == closer:
                return items, pos + 1
            item, pos = _parse_value(tokens, pos)
            items.append(item)
    if token == "{":
        result: dict = {}
        pos += 1
        while True:
            if pos >= len(tokens):
                raise EdnError("unterminated map")
            if tokens[pos] == "}":
                return result, pos + 1
            key, pos = _parse_value(tokens, pos)
            if pos >= len(tokens) or tokens[pos] == "}":
                raise EdnError("map has a key without a value")
            value, pos = _parse_value(tokens, pos)
            try:
                result[key] = value
            except TypeError as exc:
                raise EdnError(f"unhashable map key: {key!r}") from exc
    raise EdnError(f"unexpected token: {token!r}")


def parse_edn(text: str):
    """Parse the EDN subset the three snapshots use.

    Maps read as dicts with keyword keys turned into plain names,
    vectors and lists as lists, strings/numbers/booleans as themselves,
    and nil as None. Raises EdnError on anything outside that subset.
    """
    tokens = _tokenize(text)
    if not tokens:
        raise EdnError("empty input")
    value, pos = _parse_value(tokens, 0)
    if pos != len(tokens):
        raise EdnError("trailing data after the first form")
    return value


def _load_snapshot(path: Path):
    """Return (data, status): parsed snapshot, or (None, applicability)."""
    try:
        if not path.is_file():
            return None, _NOT_RUN
        return parse_edn(path.read_text()), _MEASURED
    except (ValueError, RecursionError, OSError):
        # ValueError covers EdnError, bad UTF-8 and integers past the digit limit.
        return None, _UNSUPPORTED


def _is_number(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _evaluate_crap(metrics_dir: Path, crap_threshold: float, findings: list):
    path = metrics_dir / "crap.edn"
    data, status = _load_snapshot(path)
    if status != _MEASURED:
        return 0, status
    entries = data.get("entries") if isinstance(data, dict) else None
    if not isinstance(entries, list):
        return 0, _UNSUPPORTED
    count = 0
    measured = False
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        crap = entry.get("crap")
        if not _is_number(crap):
            # CRAP is nil when the function has no coverage data; a nil
            # entry was not measured and must not count either way.
            continue
        measured = True
        if crap > crap_threshold:
            count += 1
            namespace = entry.get("namespace") or "unknown"
            name = entry.get("name") or "unknown"
            findings.append({
                "gate": "crapFunctionsOverThreshold",
                # crap.edn carries no file path or line, so the namespace
                # is the file identifier; say so instead of inventing one.
                "file": str(namespace),
                "evidence": (
                    f"CRAP {crap} > threshold {crap_threshold} for "
                    f"{namespace}.{name} (complexity "
                    f"{entry.get('complexity')}, coverage "
                    f"{entry.get('coverage')}%; crap.edn has no file "
                    "path or line, namespace is the identifier)"
                ),
            })
    if entries and not measured:
        # The snapshot exists but every entry has CRAP nil: the tool ran
        # without coverage, so nothing here was actually measured.
        return 0, _UNSUPPORTED
    return count, _MEASURED


def _evaluate_duplication(metrics_dir: Path, dup_threshold: float,
                          findings: list):
    path = metrics_dir / "dry.edn"
    data, status = _load_snapshot(path)
    if status != _MEASURED:
        return 0, status
    candidates = data.get("candidates") if isinstance(data, dict) else None
    if not isinstance(candidates, list):
        return 0, _UNSUPPORTED
    count = 0
    for candidate in candidates:
        if not isinstance(candidate, dict):
            continue
        score = candidate.get("score")
        if not _is_number(score) or score < dup_threshold:
            continue
        count += 1
        left, right = (
            side if isinstance(side, dict) else {}
            for side in (candidate.get("left"), candidate.get("right"))
        )
        finding = {
            "gate": "duplicatePairsOverThreshold",
            "file": str(left.get("file") or "unknown"),
            "evidence": (
                f"structural similarity {score} >= threshold "
                f"{dup_threshold} between {left.get('file')}:"
                f"{left.get('start-line')}-{left.get('end-line')} and "
                f"{right.get('file')}:{right.get('start-line')}-"
                f"{right.get('end-line')}"
            ),
        }
        if isinstance(left.get("start-line"), int):
            finding["line"] = left["start-line"]
        findings.append(finding)
    return count, _MEASURED


def _evaluate_mutation(metrics_dir: Path, findings: list):
    mutate_dir = metrics_dir / "mutate"
    try:
        files = sorted(path for path in mutate_dir.iterdir() if path.suffix == ".edn")
    except (FileNotFoundError, NotADirectoryError):
        files = []
    except OSError:
        return 0, _UNSUPPORTED
    if not files:
        return 0, _NOT_RUN
    survivors = 0
    status = _MEASURED
    for path in files:
        data, file_status = _load_snapshot(path)
        if file_status != _MEASURED or not isinstance(data, dict):
            # One unreadable snapshot makes the whole category partial:
            # report what parsed, but mark it unsupported, not measured.
            status = _UNSUPPORTED
            continue
        forms = data.get("forms")
        if not isinstance(forms, list):
            status = _UNSUPPORTED
            continue
        for form in forms:
            if not isinstance(form, dict):
                continue
            survived = form.get("survived")
            if not isinstance(survived, int) or isinstance(survived, bool):
                continue
            survivors += survived
            if survived > 0:
                finding = {
                    "gate": "mutationSurvivorsSampled",
                    "file": str(form.get("file") or data.get("source")
                                or "unknown"),
                    "evidence": (
                        f"{survived} mutant(s) survived in "
                        f"{form.get('id')} (killed {form.get('killed')}, "
                        f"uncovered {form.get('uncovered')}, sites "
                        f"{form.get('sites')})"
                    ),
                }
                if isinstance(form.get("line"), int):
                    finding["line"] = form["line"]
                findings.append(finding)
    return survivors, status


def evaluate_ub_gates(metrics_dir, crap_threshold: float = 10,
                      dup_threshold: float = 0.8) -> dict:
    """Evaluate the three ub gates over one metrics directory.

    Returns {"counters": ..., "tests": ..., "checks": ...,
    "findings": [...]}. Never raises on snapshot problems: a missing
    snapshot is "notRun", an unusable one is "unsupported" (principle
    11 — a counter that reads 0 must say whether that 0 was measured).
    """
    metrics_dir = Path(metrics_dir)
    findings: list = []
    crap_count, crap_status = _evaluate_crap(
        metrics_dir, crap_threshold, findings)
    dup_count, dup_status = _evaluate_duplication(
        metrics_dir, dup_threshold, findings)
    survivors, mutation_status = _evaluate_mutation(metrics_dir, findings)
    return {
        "counters": {
            "crapFunctionsOverThreshold": crap_count,
            "duplicatePairsOverThreshold": dup_count,
        },
        "tests": {"mutationSurvivorsSampled": survivors},
        "checks": {
            "crap": crap_status,
            "duplication": dup_status,
            "mutation": mutation_status,
        },
        "findings": findings,
    }
