"""Command-line entry for the isolated LQC research prototype."""

import argparse
import json
from dataclasses import asdict
from pathlib import Path

from .lqc import (
    CHECK_NAME, PROPOSED_WORKFLOW, RULE_VERSION, changed_paths, evaluate, load_corpus, scan_files,
    verify_sources,
)


def emit(data):
    print(json.dumps(data, ensure_ascii=True, indent=2, sort_keys=True))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    lint = commands.add_parser("scan", help="scan explicit files or paths changed since a Git merge base")
    lint.add_argument("files", nargs="*")
    lint.add_argument("--root", default=".", type=Path)
    lint.add_argument("--since")
    score = commands.add_parser("evaluate", help="score against the preset AI reference rubric")
    score.add_argument("corpus", type=Path)
    score.add_argument("--split", choices=("development", "holdout", "all"), default="holdout")
    source = commands.add_parser("verify-corpus", help="replay repository source pins offline")
    source.add_argument("corpus", type=Path)
    source.add_argument("--root", default=".", type=Path)
    args = parser.parse_args()
    try:
        if args.command == "scan":
            root = args.root.resolve(strict=True)
            if bool(args.files) == bool(args.since):
                raise ValueError("select files or --since, not both")
            paths = changed_paths(root, args.since) if args.since else sorted(set(args.files))
            results = scan_files(root, paths)
            emit(dict(check=CHECK_NAME, proposed_workflow=PROPOSED_WORKFLOW, rules_version=RULE_VERSION, verdict="WARN" if results else "PASS",
                      files=paths, findings=[asdict(f) for f in results]))
        elif args.command == "evaluate":
            emit(evaluate(load_corpus(args.corpus), args.split))
        else:
            report = verify_sources(load_corpus(args.corpus), args.root)
            emit(dict(check=CHECK_NAME, proposed_workflow=PROPOSED_WORKFLOW, **report))
            return 2 if report["errors"] else 0
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
        emit(dict(check=CHECK_NAME, proposed_workflow=PROPOSED_WORKFLOW, rules_version=RULE_VERSION, verdict="FAIL", error=str(e)))
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
