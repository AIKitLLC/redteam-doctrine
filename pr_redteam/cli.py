"""CLI: run | verify | render. See SPEC.md run profiles."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import jsonschema

from .core import (
    build_verdict,
    hash_normalized_verdict,
    render_pr_comment_from_verdict,
)

SCHEMA_PATH = Path(__file__).resolve().parent.parent / "schema" / "verdict.schema.json"


def _load_schema() -> dict:
    return json.loads(SCHEMA_PATH.read_text())


def _load_verdict(path: str) -> dict:
    verdict = json.loads(Path(path).read_text())
    jsonschema.validate(verdict, _load_schema())
    return verdict


def cmd_run(args: argparse.Namespace) -> int:
    verdict = build_verdict(
        Path(args.repo), args.base, args.head, args.actor_app, args.run_id,
        ub_metrics_dir=args.ub_metrics_dir,
        crap_threshold=args.crap_threshold,
        dup_threshold=args.dup_threshold,
    )
    jsonschema.validate(verdict, _load_schema())
    Path(args.out).write_text(json.dumps(verdict, indent=2, sort_keys=True) + "\n")
    print(hash_normalized_verdict(verdict))
    return 0


def cmd_verify(args: argparse.Namespace) -> int:
    verdict = _load_verdict(args.verdict)
    print(hash_normalized_verdict(verdict))
    return 0


def cmd_render(args: argparse.Namespace) -> int:
    verdict = _load_verdict(args.verdict)
    sys.stdout.write(
        render_pr_comment_from_verdict(verdict, hash_normalized_verdict(verdict))
    )
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(prog="pr_redteam")
    sub = parser.add_subparsers(required=True)

    run = sub.add_parser("run")
    run.add_argument("--repo", default=".")
    run.add_argument("--base", required=True)
    run.add_argument("--head", required=True)
    run.add_argument("--out", default="verdict.json")
    run.add_argument("--actor-app", default="pr-redteam")
    run.add_argument("--run-id", default="local")
    run.add_argument("--ub-metrics-dir", default=None,
                     help="metrics dir with crap.edn / dry.edn / mutate/*.edn "
                          "snapshots from the ub tools (issue #37, advisory)")
    run.add_argument("--crap-threshold", type=float, default=10)
    run.add_argument("--dup-threshold", type=float, default=0.8)
    run.set_defaults(func=cmd_run)

    verify = sub.add_parser("verify")
    verify.add_argument("--verdict", required=True)
    verify.set_defaults(func=cmd_verify)

    render = sub.add_parser("render")
    render.add_argument("--verdict", required=True)
    render.set_defaults(func=cmd_render)

    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
