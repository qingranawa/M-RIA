"""Fixed, offline MQG/LQC contrast benchmark; never a workflow or release gate."""
from __future__ import annotations

import argparse
import hashlib
from itertools import combinations
import json
import os
from pathlib import Path
import random
import subprocess
import sys
from types import ModuleType

HERE = Path(__file__).resolve().parent
CORPUS = HERE / "constructed-v1.json"
CORPUS_SHA = "b1b6c27c02a743d9a38f0b5dc747c31ff97222855a1417dbaf4f5e754f99b416"
PACKET_SHA = "2548aa86579b3d0fe6cc177946d5971d8924c3b3e6cadfa980ea82a4d3333207"
VERSIONS = {
    "0.1.1": ("5bb4c7d2a4d7fceae05043ac0bb8d67b917ff9bd", "5afee965206ec553e36a48cbdade6c7a4bb737aa"),
    "0.1.2": ("d44db0e46c693b4ca3ab260679c63fcbcc9f5629", "80db9dbe2cc1a5dcbac8ea26322642bd66a068c1"),
}
PATH = "engineering/lqc/lqc.py"
PUBLIC_REFERENCE_PATH = "modules/ENG/docs/technical/lqc/reference-set.jsonl"
PUBLIC_REFERENCE_BLOB = "8c0462cb6a1e2a65f563629fa4ffefd59c5b2cf9"
BLIND_INSTRUCTIONS = (
    "Independently decide whether there is a substantive writing-quality defect worth editing: "
    "true, false or null if context insufficient. Preserve scientific caution, real constraints, "
    "evidence and explicit examples. For each item give packet_id, actionable, and concise rationale. "
    "All passages fictional. Do not use scanner results, other labels or previous datasets."
)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def stable_json(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode("utf-8")


def _unique_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate key in evaluation data")
        result[key] = value
    return result


def _parse(data):
    return json.loads(data.decode("utf-8"), object_pairs_hook=_unique_keys)


def load_corpus(path=CORPUS):
    data = Path(path).read_bytes()
    if sha(data) != CORPUS_SHA:
        raise ValueError("constructed corpus does not match pre-scan anchor")
    rows = _parse(data)["items"]
    if len(rows) != 52 or len({r["id"] for r in rows}) != 52:
        raise ValueError("invalid constructed item count or duplicate ID")
    if any(r["reference_kind"] != "constructed-intent-v1"
           or (r["reference"] is not None and type(r["reference"]) is not bool) for r in rows):
        raise ValueError("invalid constructed label provenance")
    return rows


def packet_id(row):
    return sha(("LQC-REVIEW-V1:" + row["id"]).encode("utf-8"))[:12]


def blind_packet(rows):
    packet = [{"packet_id": packet_id(r), "text": r["text"]} for r in rows]
    random.Random(261226).shuffle(packet)
    data = stable_json({"format": "MRIA-LQC-BLIND-ITEMS/1", "instructions": BLIND_INSTRUCTIONS,
                        "items": packet})
    if sha(data) != PACKET_SHA:
        raise ValueError("blind packet differs from pre-scan anchor")
    return data


def load_ai_review(path, rows):
    """Validate optional AI submission, never authenticate a person or isolation."""
    data = Path(path).read_bytes()
    if len(data)>256*1024:
        raise ValueError("AI review exceeds bounded input size")
    value = _parse(data)
    if (type(value) is not dict or set(value) != {"format", "packet_sha256", "reviewer", "labels"}
            or value["format"] != "MRIA-LQC-AI-REVIEW/1"
            or value["packet_sha256"] != sha(blind_packet(rows))
            or type(value["reviewer"]) is not str or not value["reviewer"].strip()
            or type(value["labels"]) is not list):
        raise ValueError("AI review does not bind the expected blind packet")
    lookup = {}
    ids = {packet_id(row) for row in rows}
    for label in value["labels"]:
        if (type(label) is not dict or set(label) != {"packet_id", "actionable", "rationale"}
                or type(label["packet_id"]) is not str or label["packet_id"] not in ids
                or label["packet_id"] in lookup
                or (label["actionable"] is not None and type(label["actionable"]) is not bool)
                or type(label["rationale"]) is not str or not label["rationale"].strip()):
            raise ValueError("AI review has malformed, foreign or duplicate item")
        lookup[label["packet_id"]] = label
    if set(lookup) != ids:
        raise ValueError("incomplete AI review; no imputed opinions")
    return {"reference_kind": "declared-ai-review-v1", "file_sha256": sha(data),
            "reviewer": value["reviewer"], "labels": lookup,
            "identity_and_isolation_attested_by_tool": False, "human_verified": 0}


def _git(repo, *args):
    env = dict(os.environ, GIT_NO_REPLACE_OBJECTS="1", GIT_NO_LAZY_FETCH="1",
               GIT_TERMINAL_PROMPT="0")
    return subprocess.check_output(["git", "-C", str(repo), *args], env=env, timeout=30)


def _blob(repo, commit, path, blob):
    if _git(repo, "rev-parse", commit + "^{commit}").decode().strip() != commit:
        raise ValueError("requested exact public commit unavailable")
    if _git(repo, "rev-parse", f"{commit}:{path}").decode().strip() != blob:
        raise ValueError("blob differs from version pin")
    raw = _git(repo, "show", f"{commit}:{path}")
    if hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\x00" + raw).hexdigest() != blob:
        raise ValueError("bytes differ from public Git object")
    return raw


def load_pinned_scanner(repo, version):
    """Execute only the predetermined public Git blob with checked identity."""
    commit, blob = VERSIONS[version]
    raw = _blob(repo, commit, PATH, blob)
    name = "_mria_lqc_fixed_" + version.replace(".", "_")
    module = ModuleType(name)
    module.__file__ = commit + ":" + PATH
    sys.modules[name] = module
    exec(compile(raw, module.__file__, "exec"), module.__dict__)
    if module.RULE_VERSION != version:
        raise ValueError("declared LQC version differs from pin")
    return module, {"commit": commit, "blob": blob, "source_sha256": sha(raw)}


def metrics(rows, label_key, prediction_key):
    counts = dict(tp=0, fp=0, tn=0, fn=0, excluded=0)
    for row in rows:
        label, positive = row[label_key], row[prediction_key]
        key = ("excluded" if label is None or positive is None else
               "tp" if label is True and positive else "fn" if label is True else
               "fp" if positive else "tn")
        counts[key] += 1
    tp, fp, tn, fn = (counts[x] for x in ("tp", "fp", "tn", "fn"))
    def div(n,d):
        return round(n / d, 6) if d else None
    return counts | {"total": len(rows), "comparable": tp+fp+tn+fn,
                     "agreement": div(tp+tn,tp+fp+tn+fn),
                     "positive_precision_to_reference": div(tp,tp+fp),
                     "positive_recall_to_reference": div(tp,tp+fn),
                     "f1_to_reference": div(2*tp,2*tp+fp+fn)}


def stratified(rows, key, label, prediction):
    return {v: metrics([r for r in rows if r[key] == v], label, prediction)
            for v in sorted({r[key] for r in rows})}


def summarize(rows, label_key):
    pairs = []
    families = sorted({r["family"] for r in rows if r["family"] != "manual"})
    for family in families:
        lookup = {r["variant"]:r for r in rows if r["family"] == family}
        pairs.append({"family":family, "direct_hit":lookup["direct"]["warn"],
                      "alias_hit":lookup["alias"]["warn"]})
    return {"all":metrics(rows,label_key,"warn"),
            "static_pattern_targets":metrics([r for r in rows if r["family"] != "manual"],label_key,"warn"),
            "semantic_advisory_targets":metrics([r for r in rows if r["family"] == "manual"],label_key,"warn"),
            "by_language":stratified(rows,"language",label_key,"warn"),
            "by_rule_target":stratified(rows,"rule_target",label_key,"warn"),
            "by_variant":stratified(rows,"variant",label_key,"warn"),
            "fixed_direct_alias_pairs":pairs,"pair_count":len(pairs),
            "both_machine_hit":sum(r["direct_hit"] and r["alias_hit"] for r in pairs)}


def _public_exact_overlaps(repo, rows):
    # Fixed public 77-item reference only; no private 85-item review access.
    raw = _blob(repo, VERSIONS["0.1.2"][0], PUBLIC_REFERENCE_PATH, PUBLIC_REFERENCE_BLOB)
    public = {_parse(line)["text"] for line in raw.splitlines()}
    return {r["id"] for r in rows if r["text"] in public}


def _opinion_comparison(rows, reviews):
    comparisons = []
    for left, right in combinations(reviews, 2):
        items = []
        for row in rows:
            pid=packet_id(row)
            items.append({"packet_id":pid,"left":left["labels"][pid]["actionable"],
                          "right":right["labels"][pid]["actionable"]})
        compared=[r for r in items if r["left"] is not None and r["right"] is not None]
        n_agree=sum(r["left"]==r["right"] for r in compared)
        comparisons.append({"reviewers":[left["reviewer"],right["reviewer"]],
                            "comparable":len(compared),"excluded":len(items)-len(compared),
                            "agreement_count":n_agree,
                            "agreement":round(n_agree/len(compared),6) if compared else None,
                            "disagreements":[r for r in compared if r["left"]!=r["right"]],
                            "noncomparable":[r for r in items if r["left"] is None or r["right"] is None]})
    return comparisons


def evaluate(repo, rows, reviews=()):
    overlaps = _public_exact_overlaps(repo,rows)
    if (len(reviews)>8 or len({r["reviewer"] for r in reviews})!=len(reviews)
            or len({r["file_sha256"] for r in reviews})!=len(reviews)):
        raise ValueError("reviewer identity declarations or files duplicated")
    results={}
    for version in VERSIONS:
        module, source=load_pinned_scanner(repo,version)
        outcomes=[]
        for row in rows:
            rules=sorted({hit.rule for hit in module.scan("synthetic.md",row["text"])})
            out={k:row[k] for k in ("id","family","language","rule_target","variant","reference")}
            out.update(packet_id=packet_id(row),rules=rules,warn=bool(rules),
                       exact_public_reference_overlap=row["id"] in overlaps)
            out["ai_opinions"]={review["reviewer"]:review["labels"][out["packet_id"]]["actionable"]
                                for review in reviews}
            outcomes.append(out)
        result={"source":source,"rows":outcomes,"versus_constructed_intent":summarize(outcomes,"reference"),
                "versus_constructed_intent_excluding_exact_public_matches":
                    metrics([r for r in outcomes if not r["exact_public_reference_overlap"]],"reference","warn")}
        result["versus_each_declared_ai_opinion"]={}
        for review in reviews:
            seat=review["reviewer"]
            compared=[dict(r,ai_actionable=r["ai_opinions"][seat]) for r in outcomes]
            result["versus_each_declared_ai_opinion"][seat]={
                "comparison":summarize(compared,"ai_actionable"),
                "constructed_intent_vs_ai_opinion":metrics(compared,"reference","ai_actionable"),
                "excluding_exact_public_matches":metrics(
                    [r for r in compared if not r["exact_public_reference_overlap"]],"ai_actionable","warn")}
        results[version]=result
    return {"format":"MRIA-LQC-OFFLINE-EVAL/1","corpus_sha256":CORPUS_SHA,
            "blind_packet_sha256":PACKET_SHA,"scope":"constructed-fixture-only",
            "rules_known_to_designer":True,"human_verified":0,"real_text_accuracy":None,
            "public_reference_exact_overlap":{"source_blob":PUBLIC_REFERENCE_BLOB,
                                              "matched_item_ids":sorted(overlaps),
                                              "private_85_overlap_not_checked":True,
                                              "near_duplicate_overlap_not_checked":True},
            "production_trial_observations_added":0,"mandatory_gate_authorized":False,
            "ai_reviews":[{k:v for k,v in review.items() if k != "labels"} for review in reviews],
            "pairwise_ai_agreement":_opinion_comparison(rows,reviews),
            "pairwise_ai_agreement_excluding_exact_public_matches":
                _opinion_comparison([r for r in rows if r["id"] not in overlaps],reviews),
            "versions":results}


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=HERE.parents[2])
    parser.add_argument("--ai-review", type=Path, action="append", default=[])
    parser.add_argument("--blind-packet", action="store_true")
    args=parser.parse_args(argv)
    rows=load_corpus()
    if args.blind_packet:
        if args.ai_review:
            parser.error("blind packet cannot contain evaluator opinions")
        sys.stdout.buffer.write(blind_packet(rows))
        return
    reviews=[load_ai_review(path,rows) for path in args.ai_review]
    sys.stdout.buffer.write(stable_json(evaluate(args.repo,rows,reviews)))


if __name__ == "__main__":
    main()
