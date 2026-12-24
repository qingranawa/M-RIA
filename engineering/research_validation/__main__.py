"""CLI only runs a built-in offline engineering fixture; never launches research."""
import argparse
import json

from . import Adapter, FrameworkError, preregister, report, run, verify, write_fixture_dataset
from .datasets import external_path
from .design import CONFIG_FORMAT, SCOPE


def _demo(out, workers):
    out = external_path(out)
    if out.exists():
        raise FrameworkError("demo output directory already exists")
    out.mkdir(mode=0o700, parents=True)
    datasets = out / "datasets"
    datasets.mkdir(mode=0o700)
    cal, val = (datasets / f"{role}.jsonl" for role in ("calibration", "validation"))
    write_fixture_dataset(cal, [{"id": "fixture-cal", "payload": {"n": -9}}])
    write_fixture_dataset(val, [{"id": "fixture-val", "payload": {"n": 12}}])
    config = {
        "format": CONFIG_FORMAT, "scope": SCOPE, "experiment_id": "built-in-demo",
        "kind": "parameter_search", "seed": 147,
        "adapter": {"id": "identity-fixture", "revision": "1"},
        "design": {"levels": {"x": [0, 1], "y": [0, 1]}},
    }
    plan = out / "plan"
    locked = preregister(config, cal, val, plan)
    def fixture(unit):
        return {"fixture_x": unit.payload["x"], "fixture_y": unit.payload["y"],
                "metrics": {"toy_total": unit.payload["x"] + unit.payload["y"]}}
    adapter = Adapter("identity-fixture", "1", fixture)
    result = run(plan, "validation", val, locked["lock_sha256"], adapter, workers=workers)
    return verify(plan, "validation", val, locked["lock_sha256"], result["result_sha256"], result["ledger_sha256"])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    demo = sub.add_parser("demo", help="preregister and run a 4-unit synthetic engineering fixture")
    demo.add_argument("--out", required=True)
    demo.add_argument("--workers", type=int, default=2)
    for action in ("report", "verify"):
        command = sub.add_parser(action, help=f"{action} a fixture checkpoint without executing units")
        command.add_argument("--workdir", required=True)
        command.add_argument("--partition", required=True, choices=("calibration", "validation"))
        command.add_argument("--dataset", required=True)
        command.add_argument("--lock-sha256", required=True)
        if action == "verify":
            command.add_argument("--result-sha256", required=True)
            command.add_argument("--ledger-sha256", required=True)
    args = parser.parse_args(argv)
    try:
        if args.action == "demo":
            result = _demo(args.out, args.workers)
        else:
            params = args.workdir, args.partition, args.dataset, args.lock_sha256
            result = (report(*params) if args.action == "report"
                      else verify(*params, args.result_sha256, args.ledger_sha256))
    except FrameworkError as error:
        parser.exit(2, f"fixture validation: {error}\n")
    except OSError:
        parser.exit(2, "fixture validation: local file operation failed\n")
    print(json.dumps(result, ensure_ascii=True, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
