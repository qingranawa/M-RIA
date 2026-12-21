"""Deterministic checks for the opt-in M-RIA structured research index (stdlib only)."""
import argparse, json, re, sys
from pathlib import Path

ARMS = {"A", "B", "C", "D"}
POPS = {"constructed", "ai_trial", "human_review"}


def check(data, root=Path.cwd()):
    errors=[]
    def err(where, reason): errors.append(f"{where}: {reason}")
    if not isinstance(data, dict): return ["$: expected object"]
    required={"schema_version", "study_id", "stage", "status"}
    for k in sorted(required-set(data)): err("$", f"missing required field {k}")
    if data.get("schema_version") != "1.0.0": err("schema_version", "expected 1.0.0")
    if data.get("status") not in {"planned", "active", "completed", "deferred"}: err("status", "invalid stage status")
    src={}; ev={}; cases={}
    for i,s in enumerate(data.get("sources", [])):
        w=f"sources[{i}]"; sid=s.get("id")
        if not sid or sid in src: err(w, "source id missing or duplicated"); continue
        src[sid]=s
        if s.get("path") and not (root/s["path"]).exists(): err(w, f"source path missing: {s['path']}")
    for i,e in enumerate(data.get("evidence", [])):
        w=f"evidence[{i}]"; eid=e.get("id")
        if not eid or eid in ev: err(w, "evidence id missing or duplicated"); continue
        ev[eid]=e
        if e.get("source_id") not in src: err(w, f"unknown source_id {e.get('source_id')}")
        if e.get("state")=="available" and not re.fullmatch(r"[0-9a-fA-F]{64}",e.get("sha256","")): err(w,"available evidence requires SHA-256")
    for i,c in enumerate(data.get("cases", [])):
        w=f"cases[{i}]"; cid=c.get("id")
        if not cid or cid in cases: err(w,"case id missing or duplicated"); continue
        cases[cid]=c
        if c.get("calculation_eligible") and c.get("admission")!="included": err(w,"calculation eligible requires included admission")
        for eid in c.get("evidence_ids",[]):
            if eid not in ev: err(w,f"unknown evidence_id {eid}")
    exp=data.get("experiment")
    if exp is not None:
        arms=exp.get("arms",[])
        if set(arms)!=ARMS or len(arms)!=4: err("experiment.arms","four-arm record requires exactly A, B, C, D")
        seen=set()
        for i,r in enumerate(exp.get("records",[])):
            w=f"experiment.records[{i}]"; key=(r.get("case_id"),r.get("arm"))
            if r.get("case_id") not in cases: err(w,f"unknown case_id {r.get('case_id')}")
            if r.get("arm") not in ARMS: err(w,f"unknown arm {r.get('arm')}")
            if key in seen: err(w,"duplicate case/arm record")
            seen.add(key)
            if r.get("population") not in POPS: err(w,"invalid population")
            if r.get("configuration_blocked") is False and exp.get("configuration_blocked") is True: err(w,"record conflicts with blocked configuration")
    plan=data.get("analysis_plan",{})
    for i,s in enumerate(data.get("statistics",[])):
        if plan.get("minimum_n") is not None and s.get("n",0)<plan["minimum_n"]: err(f"statistics[{i}].n","below preregistered minimum_n")
        if plan.get("allowed_arms") and s.get("arm") not in plan["allowed_arms"]: err(f"statistics[{i}].arm","arm not allowed by analysis plan")
    computed={s.get("name"):s.get("value") for s in data.get("statistics",[]) if s.get("name")}
    for name,value in data.get("report_numbers",{}).items():
        if name not in computed: err(f"report_numbers.{name}","no matching structured statistic")
        elif computed[name] != value: err(f"report_numbers.{name}",f"report value {value!r} differs from structured statistic {computed[name]!r}")
    for i,c in enumerate(data.get("conclusions",[])):
        for eid in c.get("evidence_ids",[]):
            if eid not in ev: err(f"conclusions[{i}]",f"unknown evidence_id {eid}")
        for cid in c.get("experiment_case_ids",[]):
            if cid not in cases: err(f"conclusions[{i}]",f"unknown experiment case_id {cid}")
    for i,m in enumerate(data.get("metrics",[])):
        if m.get("case_id") not in cases: err(f"metrics[{i}]",f"unknown case_id {m.get('case_id')}")
        for eid in m.get("evidence_ids",[]):
            if eid not in ev: err(f"metrics[{i}]",f"unknown evidence_id {eid}")
    return errors


def main():
    p=argparse.ArgumentParser(); p.add_argument("index",type=Path); a=p.parse_args()
    try: d=json.loads(a.index.read_text(encoding="utf-8"))
    except Exception as e: print(f"{a.index}: invalid JSON: {e}",file=sys.stderr); return 2
    errors=check(d,a.index.resolve().parent)
    report={"validator":"mria-research-index/1.0.0","file":str(a.index),"errors":errors,"error_count":len(errors),"academic_validity_assessed":False}
    print(json.dumps(report,ensure_ascii=False,indent=2))
    return bool(errors)
if __name__=="__main__": sys.exit(main())
