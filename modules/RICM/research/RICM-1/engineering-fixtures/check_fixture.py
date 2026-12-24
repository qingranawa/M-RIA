"""Replay fixed non-executable RICM-1 DTO fixtures. Not a schema standard checker, model, or review decision."""
import argparse,copy,datetime,hashlib,json,re,subprocess,sys,tempfile
from contextlib import contextmanager
from importlib import import_module
from pathlib import Path
folder=Path(__file__).resolve().parent
root=folder.parents[4]
START="4629513f1adb53bc8565f57e92317713d95bca2d"
VALIDATION="af75a532c0481c999d28ad5fac2fcb29ef7c98a0"
OPENING_SHA="47c8619edef51dad2d7c2ecf7c1030dbe2c38256efffad732f76dbcf58f95004"
FIXTURE_HASHES={
    "envelope.schema.json":"0fcd95015735b1a6c85afb933d949a535d0652e811a2f733bbf75bfd3f75981f",
    "input.fixture.json":"84558eacb803514b3a6ad86db78a0f488ce3e16055df066a324265e7047f393a",
    "receipt.fixture.json":"3ac24be04b5c907b3c93acfbd922eb065a1be666f945a5e07e431c7b1f2e9435",
}
sha=lambda b: hashlib.sha256(b).hexdigest()
canonical=lambda x: json.dumps(x,sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False).encode("ascii")
def pairs(seq):
    x={}
    for k,v in seq:
        if k in x: raise ValueError("duplicate key")
        x[k]=v
    return x
def reject(s): raise ValueError(s)
def load(n): return json.loads((folder/n).read_text(encoding="utf-8"),object_pairs_hook=pairs,parse_constant=reject)
schema=load("envelope.schema.json"); data=load("input.fixture.json"); receipt=load("receipt.fixture.json")
def need(ok,msg):
    if not ok: raise ValueError(msg)
K=set("$schema $defs title description $ref const enum oneOf type properties required additionalProperties items minItems maxItems uniqueItems minLength maxLength pattern minimum maximum".split())
def shape(s,x):
    need(set(s)<=K,"unknown schema keyword")
    if "$ref" in s: return shape(schema["$defs"][s["$ref"].split("/")[-1]],x)
    if "const" in s: need(type(x)==type(s["const"]) and x==s["const"],"constant")
    if "enum" in s: need(any(type(x)==type(a) and x==a for a in s["enum"]),"enum")
    if "oneOf" in s:
        n=0
        for child in s["oneOf"]:
            try: shape(child,x)
            except ValueError: continue
            n+=1
        need(n==1,"oneOf")
    if "type" in s: need(type(x)=={"string":str,"integer":int,"array":list,"object":dict}[s["type"]],"type")
    if "properties" in s:
        need(set(x)==set(s["properties"])==set(s["required"]) and s["additionalProperties"] is False,"keys")
        for k,ss in s["properties"].items(): shape(ss,x[k])
    if "items" in s:
        need(s.get("minItems",0)<=len(x)<=s.get("maxItems",10**9),"array length")
        if s.get("uniqueItems"): need(len(set(map(canonical,x)))==len(x),"duplicate item")
        for v in x: shape(s["items"],v)
    if "minLength" in s: need(len(x)>=s["minLength"],"min length")
    if "maxLength" in s: need(len(x)<=s["maxLength"],"max length")
    if "pattern" in s: need(re.fullmatch(s["pattern"],x) is not None,"pattern")
    if "minimum" in s: need(x>=s["minimum"],"min number")
    if "maximum" in s: need(x<=s["maximum"],"max number")
def index(values,k):
    result={x[k]:x for x in values};need(len(result)==len(values),"duplicate "+k);return result
def links(ids,table):need(all(i in table for i in ids),"dangling reference")
def measurement(m,e):
    links(m.get("evidence_ids",[]),e)
    if m["state"]=="not_applicable":links([m["applicability_rule_evidence_id"]],e)
    if m["state"]=="conflict":
        alts=index(m["alternatives"],"alternative_id")
        for x in alts.values(): links(x["evidence_ids"],e)
        need(len({canonical(v["value"]) for v in alts.values()})>=2,"no substantive conflict")
def validate(x):
    shape(schema,x); cfg=x["comparison"]; lock=x["locks"]
    need(lock["input_commit"]==START,"start pin")
    need(lock["proposal_sha256"]==sha((root/"modules/RICM/research/proposals/R-RICM-001/v0.1/proposal.md").read_bytes()),"proposal lock")
    need(lock["authorization_receipt_sha256"]==OPENING_SHA,"published receipt digest lock")
    need(lock["comparison_config_sha256"]==sha(canonical(cfg)),"comparison lock")
    t=lambda k:datetime.datetime.fromisoformat(cfg[k].replace("Z","+00:00"))
    need(t("window_start_utc")<t("window_end_utc"),"window")
    s=index(x["evidence_layer"]["sources"],"source_id");e=index(x["evidence_layer"]["evidence"],"evidence_id")
    for v in s.values():need(v["sha256"]==sha(v["fixture_text"].encode("utf8")),"source hash")
    for v in e.values():
        links([v["source_id"]],s);raw=s[v["source_id"]]["fixture_text"].encode("utf8")
        a,b=v["start_byte"],v["end_byte_exclusive"]; need(0<=a<b<=len(raw),"span")
        raw[a:b].decode("utf8");need(v["excerpt_sha256"]==sha(raw[a:b]),"excerpt hash")
    for k in ("proposed_rule","baseline"):
        p=cfg[k];links([p["source_id"]],s)
        need(all(p[f]==s[p["source_id"]][f] for f in ("version","sha256")),"rule pin")
    links([cfg["implementation_assumption_evidence_id"]],e)
    imp=x["impact_layer"];g=index(imp["groups"],"group_id");c=index(imp["consequences"],"consequence_id");o=index(imp["observations"],"observation_id")
    for v in g.values():
        links([v["membership_rule_evidence_id"]],e);measurement(v["denominator"],e)
        if v["denominator"]["state"]=="known":need(v["denominator"]["value"]["kind"]=="count","denominator quantity")
    for v in c.values():links(v["group_ids"],g);links(v["evidence_ids"],e)
    seen=set()
    for v in o.values():
        links([v["consequence_id"]],c);links([v["group_id"]],g)
        need(v["group_id"] in c[v["consequence_id"]]["group_ids"],"group/impact consistency")
        k=tuple(v[k] for k in ("consequence_id","group_id","dimension","facet"));need(k not in seen,"logical duplicate");seen.add(k)
        measurement(v["measurement"],e)
    joint=imp["joint_declaration"]
    if joint["state"]=="unreviewed_declared_combinations":
        domain=set(joint["observation_ids"]);links(domain,o);seen=set()
        for oid in domain:need(o[oid]["measurement"]["state"]=="conflict","alternative domain")
        for v in index(joint["combinations"],"combination_id").values():
            links(v["basis_evidence_ids"],e)
            a=index(v["assignments"],"observation_id");need(set(a)==domain,"joint coverage")
            for oid,x in a.items():
                links([x["alternative_id"]],index(o[oid]["measurement"]["alternatives"],"alternative_id"))
            k=tuple(sorted((oid,x["alternative_id"]) for oid,x in a.items()))
            need(k not in seen,"duplicate combination");seen.add(k)
def verify(r):
    shape(schema,r);need(r["locks"]==data["locks"],"lock mismatch")
    need(r["input_raw_sha256"]==sha((folder/"input.fixture.json").read_bytes()),"wrong input digest")
    links(r["evidence_layer"]["referenced_evidence_ids"],index(data["evidence_layer"]["evidence"],"evidence_id"))


# Extract only explicitly enumerated trusted public source objects from exact
# existing local Git commits; never import a current branch's model or provider.
CORE_FILES=("engineering/__init__.py","engineering/model_contract.py","engineering/v003_registry.py")
BRIDGE_FILES=CORE_FILES+tuple("engineering/research_validation/"+name for name in
    ("__init__.py","adapters.py","datasets.py","design.py","ledger.py","runner.py"))
DOC_FILES=("engineering/__init__.py","engineering/governance_check.py","research/validation/docs_check.py","docs/ci/terms-v1.json")
@contextmanager
def snapshot(commit,paths):
    with tempfile.TemporaryDirectory(prefix="ricm1-fixture-source-") as tmp:
        base=Path(tmp)
        for name in paths:
            raw=subprocess.run(["git","-C",str(root),"show",commit+":"+name],check=True,stdout=subprocess.PIPE).stdout
            p=base/name
            p.parent.mkdir(parents=True,exist_ok=True)
            p.write_bytes(raw)
        sys.path.insert(0,str(base))
        try: yield base
        finally: sys.path.remove(str(base))

def verified_import(name,base):
    m=import_module(name)
    need(Path(m.__file__).resolve().is_relative_to(base.resolve()),"dependency not loaded from pinned snapshot")
    return m

def fixture_suite(opening_receipt):
    if opening_receipt is None:
        print("Published opening receipt digest only; independent original not supplied")
    else:
        need(sha(Path(opening_receipt).read_bytes())==OPENING_SHA,"private opening receipt bytes do not match published digest")
        print("Private opening receipt digest matches published digest; this is not an execution authorization")
    validate(data); print("PASS input shape subset and references")
    verify(receipt);print("PASS non-evaluation receipt")
    na=next(v for v in data["impact_layer"]["observations"] if v["observation_id"]=="O-na")
    source=next(v for v in data["evidence_layer"]["sources"] if v["source_id"]=="src-na")
    need(na["facet"]=="currency-conversion-rate" and na["measurement"]["state"]=="not_applicable" and "no monetary currency pair" in source["fixture_text"] and "no zero-cost conclusion" in na["measurement"]["reason"],"fixture NA attribute not semantically specified")
    print("PASS fixture NA is an undefined currency-conversion attribute, not scope exclusion")
    M=lambda x:x["impact_layer"]["observations"]
    C=lambda x:x["impact_layer"]["joint_declaration"]["combinations"]
    def bad(name,base,change,check):
        x=copy.deepcopy(base);change(x)
        try:check(x)
        except (ValueError,UnicodeError): print("PASS reject",name)
        else:raise AssertionError(name)
    for name,mut in [
        ("real scope",lambda x:x.update(scope="real")),("execution elevation",lambda x:x.update(execution="AUTHORIZED")),
        ("Unknown zero",lambda x:M(x)[2]["measurement"].update(value=0)),
        ("BOUNDED unsupported (no coercion)",lambda x:M(x)[2]["measurement"].update(state="bounded")),
        ("OUT_OF_SCOPE unsupported (no coercion)",lambda x:M(x)[3]["measurement"].update(state="out_of_scope")),
        ("population identity outside DTO subset",lambda x:x["comparison"].update(population_frame_id="fixture-frame")),
        ("endpoint identity outside DTO subset",lambda x:M(x)[0].update(endpoint_id="fixture-endpoint")),
        ("directional children outside DTO subset",lambda x:x["impact_layer"]["consequences"][0].update(directional_child_ids=["fixture-child"])),
        ("NA lacks rule",lambda x:M(x)[3]["measurement"].pop("applicability_rule_evidence_id")),
        ("one conflict alternative",lambda x:M(x)[0]["measurement"]["alternatives"].pop()),
        ("duplicate alternative ID",lambda x:M(x)[0]["measurement"]["alternatives"][1].update(alternative_id="A")),
        ("float count",lambda x:M(x)[0]["measurement"]["alternatives"][0]["value"].update(exact=2.5)),
        ("leading zero",lambda x:M(x)[0]["measurement"]["alternatives"][0]["value"].update(exact="02")),
        ("tampered source",lambda x:x["evidence_layer"]["sources"][0].update(fixture_text="changed")),
        ("tampered span hash",lambda x:x["evidence_layer"]["evidence"][0].update(excerpt_sha256="f"*64)),
        ("span out of range",lambda x:x["evidence_layer"]["evidence"][0].update(end_byte_exclusive=1048576)),
        ("duplicate evidence",lambda x:x["evidence_layer"]["evidence"].append(x["evidence_layer"]["evidence"][0])),
        ("dangling evidence",lambda x:M(x)[3]["measurement"].update(applicability_rule_evidence_id="missing")),
        ("logical observation duplicate",lambda x:M(x).append(dict(M(x)[0],observation_id="duplicate"))),
        ("unbound alternative",lambda x:C(x)[0]["assignments"][0].update(alternative_id="C")),
        ("incomplete joint",lambda x:C(x)[0]["assignments"].pop()),
        ("duplicated joint tuple",lambda x:C(x).append(dict(C(x)[0],combination_id="fixture-C"))),
        ("configuration mismatch",lambda x:x["comparison"].update(organization_id="other")),
        ("forged receipt lock",lambda x:x["locks"].update(authorization_receipt_sha256="f"*64))
    ]:bad(name,data,mut,validate)
    for name,mut in [
        ("nonempty grades",lambda x:x["impact_layer"].update(compatible_levels=["L3"])),
        ("nonempty advice",lambda x:x["procedure_layer"].update(recommendation="approved")),
        ("receipt input hash",lambda x:x.update(input_raw_sha256="f"*64)),
        ("extra model field",lambda x:x.update(model="RICM"))
    ]:bad(name,receipt,mut,verify)
    print("PASS 31 fixed fixture shape-subset/reference positive+negative checks")

def core_suite():
    with snapshot(START,CORE_FILES) as base:
        c=verified_import("engineering.model_contract",base)
        v=verified_import("engineering.v003_registry",base)
        # Mock pin denotes a callback fixture only, not a real model or source assertion.
        pin=c.ModelPin("ENGINEERING_TRANSPORT_FIXTURE","0.1.0","a"*40)
        request={"contract_version":"1.0.0","data_classification":"synthetic","model":pin.to_dict(),"dependencies":[],"payload":{"envelope":data,"exact":"9007199254740993.25"}}
        parsed=c.RunRequest.from_json(json.dumps(request))
        dispatcher=v.ModelDispatcher()
        dispatcher.register(c.ModelDescriptor(pin),lambda x:x)
        r=dispatcher.execute(parsed)
        result=r["result"]
        need(result["authorized_for_real_use"] is False and result["output"]==request["payload"],"transport")
        need(result["status"]=="SYNTHETIC_CANDIDATE_ONLY" and [e["status"] for e in r["audit"]]==["PASS"],"transport status")
        print("PASS pinned CORE echo-only transport; exact decimal string preserved")
        for name,p in [
            ("duplicate JSON key",json.dumps(request).replace('"contract_version":','"contract_version": "1.0.0", "contract_version":',1)),
            ("unsafe integer",json.dumps(dict(request,payload={"bad":2**53}))),
            ("non-finite",json.dumps(dict(request,payload={"bad":float("nan")}))),
            ("real classification",json.dumps(dict(request,data_classification="real")))
        ]:
            try:c.RunRequest.from_json(p)
            except c.ContractError:print("PASS pinned CORE reject",name)
            else:raise AssertionError(name)
        print("PASS 5 pinned CORE echo-only transport checks")

def bridge_suite():
    with snapshot(VALIDATION,BRIDGE_FILES) as base:
        design=verified_import("engineering.research_validation.design",base)
        adapter=verified_import("engineering.research_validation.adapters",base)
        c=verified_import("engineering.model_contract",base)
        v=verified_import("engineering.v003_registry",base)
        payload={"envelope":design.parse((folder/"input.fixture.json").read_bytes()),"numeric_text":"9007199254740993.25"}
        need(design.parse(design.canonical(payload))==payload,"canonical transport")
        print("PASS pinned validation parse/canonical, exact decimal string preserved")
        pin=c.ModelPin("ENGINEERING_TRANSPORT_FIXTURE","0.1.0","a"*40)
        desc=c.ModelDescriptor(pin)
        def local_factory():
            dispatcher=v.ModelDispatcher()
            dispatcher.register(desc,lambda value:value)
            return dispatcher
        echo=adapter.core_adapter("fixture-echo","v0.1",desc,local_factory)
        # Direct callback transport, never the dataset/preregister/runner entry points.
        unit=design.Unit(0,"engineering-fixture","calibration","boundary",None,"a"*64,payload)
        result=echo.evaluate(unit)
        need(result["result"]["output"]==payload and result["result"]["authorized_for_real_use"] is False,"bridge transport")
        need(result["result"]["status"]=="SYNTHETIC_CANDIDATE_ONLY" and [a["status"] for a in result["audit"]]==["PASS"],"bridge status")
        print("PASS pinned validation core_adapter direct echo; no experiment scheduled")
        for p in (b'{"x":1,"x":2}',b'{"x":NaN}'):
            try:design.parse(p)
            except design.FrameworkError: print("PASS pinned validation parse reject",p.decode())
            else: raise AssertionError("bad fixture JSON accepted")
        print("PASS 4 pinned direct bridge transport checks")

def docs_suite():
    with snapshot(START,DOC_FILES) as base:
        checks=verified_import("research.validation.docs_check",base)
        verified_import("engineering.governance_check",base)
        doc=folder.parent/"engineering-contract.md"
        raw=doc.read_text(encoding="utf8")
        errors,warnings=checks.markdown_lint(raw,str(doc.relative_to(root)))
        need(not errors,"Markdown lint errors")
        need(not checks.links(raw,doc,root),"Markdown link errors")
        print("PASS Markdown lint: 0 errors; warnings="+str(len(warnings)))
        print("PASS Markdown local links: 0 errors")

def main():
    if sys.flags.optimize:raise SystemExit("Run with Python optimization disabled.")
    for name,digest in FIXTURE_HASHES.items():
        need(sha((folder/name).read_bytes())==digest,"fixed engineering fixture changed; review revision before replay")
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--suite",choices=("fixture","core","bridge","docs"),default="fixture")
    p.add_argument("--opening-receipt",type=Path,help="Optional authorized private original; only its bytes' digest is checked, never displayed.")
    a=p.parse_args()
    if a.opening_receipt is not None and a.suite!="fixture":p.error("--opening-receipt only applies to fixture suite")
    if a.suite=="fixture":fixture_suite(a.opening_receipt)
    elif a.suite=="core":core_suite()
    elif a.suite=="bridge":bridge_suite()
    else:docs_suite()
    print("CHECKED: engineering fixture only; no model scoring, scientific experiment or decision.")

if __name__=="__main__":main()
