"""Local engineering prototype: replay only built-in synthetic fixtures."""
import argparse
from hashlib import sha256
from html import escape
import json
from pathlib import Path
import subprocess
import sys

from engineering import eng_v002
from engineering.model_contract import CONTRACT_VERSION, ModelDescriptor, ModelPin, ModelRegistry, RunRequest

BASE_COMMIT = "a47c16077f3a48ed6dd15b3e527d3dfd865ff296"
CORE_SOURCE = "fa3fb396e3e80b3fdc722ff70cdeab8132accbf4"
ENG_SOURCE = "6f831493f28c5edc1998da006adc0c40f0d27e73"
ARCHIVE_PIN = "1dc71e6116e1afd8d75da3b3174e3c9808072b6fb1c7b1c20cf5a53dc12fe625"
RUN_PIN = "094b2eae336dfa53588037306141727c10eb6a344bae5cace31496a4f80db616"

_REPLAY = ModelPin("ENG_REPLAY", "v0.0.2", ENG_SOURCE)
_REHEARSAL = ModelPin("ENG_REHEARSAL", "v0.0.2", ENG_SOURCE)
_FIXTURES = {
    "rp004-replay": ("RP-004 冻结构造归档", _REPLAY),
    "blind-18": ("双队列盲评演练 · 18 个收件", _REHEARSAL),
    "blind-72": ("双队列盲评演练 · 72 个收件", _REHEARSAL),
}
_REHEARSALS = {"blind-18": 1, "blind-72": 4}


def _banner():
    return {
        "status": "SYNTHETIC_CANDIDATE_ONLY",
        "data_classification": "synthetic",
        "authorized_for_real_use": False,
    }


def _canonical(value):
    return json.dumps(value, ensure_ascii=True, allow_nan=False, sort_keys=True,
                      separators=(",", ":")).encode("utf-8")


def _digest(value):
    return sha256(_canonical(value)).hexdigest()


def _json_file(value):
    return (json.dumps(value, ensure_ascii=True, allow_nan=False, sort_keys=True, indent=2)
            + "\n").encode("utf-8")


def catalog():
    """Return fresh metadata for the directory of built-in fixtures."""
    return [{"id": name, "title": label, "model": pin.to_dict()}
            for name, (label, pin) in _FIXTURES.items()]


def _replay(payload):
    if payload != {"fixture": "rp004-replay"}:
        raise ValueError("unsupported replay fixture")
    return eng_v002.dispatch("replay", {"archive_pin": ARCHIVE_PIN, "run_pin": RUN_PIN})


def _rehearse(payload):
    name = payload.get("fixture")
    if set(payload) != {"fixture"} or type(name) is not str or name not in _REHEARSALS:
        raise ValueError("unsupported rehearsal fixture")
    drill = eng_v002.ReviewExercise(seed=31, cases_per_queue=_REHEARSALS[name])
    allocations = drill.custody_report(eng_v002.CUSTODIAN)["assignments"]
    models = next(row for row in allocations if row["role"] == "model")
    references = next(row for row in allocations if row["case"] == models["case"]
                      and row["role"] == "reference")
    model = models["principal"], models["case"]
    reference = references["principal"], references["case"]
    views = {"model_first": drill.view(*model), "reference": drill.view(*reference)}
    # Drive the same process state machine as ENG. The fixed code is a dummy observation,
    # not an actual reviewer selection or a model result.
    drill.submit(*model, views["model_first"]["phase"], "INSUFFICIENT")
    views["model_next"] = drill.view(*model)
    for row in allocations:
        key = row["principal"], row["case"]
        while (view := drill.view(*key)) is not None:
            drill.submit(*key, view["phase"], "INSUFFICIENT")
    receipt = drill.custody_report(eng_v002.CUSTODIAN)
    if receipt["accepted_events"] != receipt["expected_submissions"] or receipt["rejected_events"]:
        raise ValueError("incomplete synthetic rehearsal")
    return {
        **_banner(),
        "format": "ENG-SYNTHETIC-REVIEW-PROJECTION/1",
        "reference": receipt["assignment_reference"],
        "expected_submissions": receipt["expected_submissions"],
        "accepted_events": receipt["accepted_events"],
        "rejected_events": receipt["rejected_events"],
        "real_reviewers": 0,
        "real_cases": 0,
        "role_views": views,
        "receipt_sha256": _digest(receipt),
    }


def run_fixture(fixture, *, registry_factory=ModelRegistry):
    """Call a fixed ENG operation through a trusted in-process CORE registry factory."""
    if type(fixture) is not str or fixture not in _FIXTURES:
        raise ValueError("unknown built-in fixture")
    label, pin = _FIXTURES[fixture]
    registry = registry_factory()
    registry.register(ModelDescriptor(_REPLAY), _replay)
    registry.register(ModelDescriptor(_REHEARSAL), _rehearse)
    request = RunRequest.from_dict({
        "contract_version": CONTRACT_VERSION,
        "data_classification": "synthetic",
        "model": pin.to_dict(),
        "dependencies": [],
        "payload": {"fixture": fixture},
    })
    result = registry.evaluate(request)
    return {
        **_banner(),
        "format": "M-RIA-SYNTHETIC-PLATFORM-REPORT/1",
        "fixture": fixture,
        "title": label,
        "base_commit": BASE_COMMIT,
        "core_source_commit": CORE_SOURCE,
        "result_sha256": _digest(result),
        "result": result,
    }


def _render_replay(result):
    rows = []
    for arm, info in result["results"].items():
        lo, hi = info["bounds"]
        cells = (arm, lo, hi, info["G1"], info["rule"])
        rows.append("<tr><th scope='row'>" + escape(str(cells[0])) + "</th>"
                    + "".join("<td>" + escape(str(x)) + "</td>" for x in cells[1:]) + "</tr>")
    return (
        "<p>区间与规则均为原冻结构造例输出，精确分数原样显示；不接受自填资料。</p>"
        "<table><caption>A 至 D 臂的构造结果</caption><thead><tr>"
        "<th scope='col'>臂</th><th scope='col'>下界</th><th scope='col'>上界</th>"
        "<th scope='col'>例中 G1</th><th scope='col'>规则</th>"
        "</tr></thead><tbody>" + "".join(rows) + "</tbody></table>"
        "<dl><dt>归档 SHA-256</dt><dd><code>" + escape(result["archive_sha256"])
        + "</code></dd><dt>重放 SHA-256</dt><dd><code>" + escape(result["run_sha256"]) + "</code></dd></dl>"
    )


def _render_rehearsal(result, name):
    done, total = result["accepted_events"], result["expected_submissions"]
    labels = (("model_first", "模型演练视图 · 第一次"),
              ("model_next", "模型演练视图 · 第二次"),
              ("reference", "独立参照演练视图"))
    sections = []
    for key, label in labels:
        view = result["role_views"][key]
        sections.append("<details><summary>" + label + "</summary><p>阶段："
                        + escape(view["phase"]) + "；" + escape(view["evidence"]) + "</p></details>")
    return (
        "<p>构造收件 " + str(done) + " / " + str(total)
        + "。此报告并列显示公开构造视图，不是实际隔离界面。</p>"
        + f"<meter id='{name}-meter' min='0' max='{total}' value='{done}' "
        + f"aria-label='构造收件 {done} / {total}'></meter>"
        + "".join(sections)
        + "<p>源收件记录的重放摘要：<code>" + escape(result["receipt_sha256"]) + "</code></p>"
    )


def _html(reports):
    sections = []
    for report in reports:
        output = report["result"]["output"]
        name = report["fixture"]
        content = _render_replay(output) if name == "rp004-replay" else _render_rehearsal(output, name)
        sections.append(f"<details id='{name}'><summary>{escape(report['title'])}</summary>"
                        + content + "<p>契约响应 SHA-256：<code>" + report["result_sha256"]
                        + "</code></p></details>")
    return (
        "<!doctype html><html lang='zh-CN'><meta charset='utf-8'>"
        "<meta name='viewport' content='width=device-width,initial-scale=1'>"
        "<meta http-equiv='Content-Security-Policy' content=\"default-src 'none'; "
        "style-src 'unsafe-inline'; form-action 'none'; base-uri 'none'\">"
        "<title>M-RIA 构造回放与盲评演练</title><style>"
        "body{margin:0;background:#f3f6f5;color:#173633;font:1rem/1.6 system-ui,sans-serif}"
        "main{max-width:66rem;margin:auto;padding:clamp(1rem,4vw,3rem)}"
        "details{background:white;border:1px solid #9db7b0;border-radius:.7rem;padding:.8rem 1rem;margin:1rem 0}"
        "summary{cursor:pointer;font-weight:700}summary:focus-visible{outline:3px solid #16665b;outline-offset:4px}"
        "table{border-collapse:collapse;width:100%;margin:1rem 0}th,td{padding:.4rem;border-bottom:1px solid #d1ddd9;text-align:start}"
        "caption{text-align:start;font-weight:650}code{overflow-wrap:anywhere}dd{margin:0 0 .7rem}"
        "meter{width:min(100%,24rem);height:1.4rem}dt{font-weight:650}.notice{border-left:4px solid #16665b;padding-left:1rem}"
        "</style><main><header><p>ENGINEERING CANDIDATE · v0.0.3</p><h1>构造回放与盲评演练</h1>"
        "<p class='notice'><strong>SYNTHETIC_CANDIDATE_ONLY</strong>。不存在真实身份、案件、授权或实际隔离。"
        "不提交数据，不联网。不作科学验收、G1 或 GJ-1 裁定。</p></header>"
        "<p>展开任一固定样例，检查回放区间、构造收件进度、视图及摘要。</p>"
        + "".join(sections) + "<footer><p>工程基线 <code>" + BASE_COMMIT
        + "</code>；输出可与同包 report.json 和 manifest.json 对照。</p></footer></main></html>\n"
    ).encode("utf-8")


def export_bundle(destination):
    """Write a deterministic report bundle to a new directory, never overwrite."""
    path = Path(destination)
    if path.exists() or path.is_symlink():
        raise FileExistsError("destination must not already exist")
    reports = [run_fixture(row["id"]) for row in catalog()]
    files = {
        "index.html": _html(reports),
        "report.json": _json_file({**_banner(), "format": "M-RIA-SYNTHETIC-PLATFORM-BUNDLE/1",
                                  "reports": reports}),
    }
    manifest = {**_banner(), "format": "M-RIA-BUNDLE-MANIFEST/1",
                "files": {name: sha256(data).hexdigest() for name, data in sorted(files.items())}}
    path.mkdir(exist_ok=False)
    for name, data in files.items():
        (path / name).write_bytes(data)
    (path / "manifest.json").write_bytes(_json_file(manifest))
    return manifest


class _ArgumentParser(argparse.ArgumentParser):
    def error(self, message):
        # argparse includes rejected argument contents in its diagnostic.
        self.exit(2, "构造原型参数无效；请使用 --help 查看固定用法。\n")


def main(argv=None):
    parser = _ArgumentParser(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("catalog", allow_abbrev=False)
    run = commands.add_parser("run", allow_abbrev=False)
    run.add_argument("fixture", choices=tuple(_FIXTURES))
    export = commands.add_parser("export", allow_abbrev=False)
    export.add_argument("destination", type=Path)
    args = parser.parse_args(argv)
    try:
        if args.command == "catalog":
            result = {**_banner(), "fixtures": catalog()}
        elif args.command == "run":
            result = run_fixture(args.fixture)
        else:
            result = export_bundle(args.destination)
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, subprocess.SubprocessError) as exc:
        # Fixed inputs, but error text may contain local output paths. Don't print it.
        parser.exit(2, f"构造原型未完成：{type(exc).__name__}\n")
    sys.stdout.write(_json_file(result).decode("ascii"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
