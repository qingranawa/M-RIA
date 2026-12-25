"""Deterministic, advisory bilingual prose checks (LQC pilot)."""

import hashlib
import json
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

CHECK_NAME = "MQG / LQC"
PROPOSED_WORKFLOW = "mqg-lqc.yml"
RULE_VERSION = "0.1.2"
MAX_FILE_BYTES = 512 * 1024
MAX_TOTAL_BYTES = 8 * 1024 * 1024
MAX_FILES = 200
FORMATS = {".md", ".markdown", ".txt"}
COMMIT = re.compile(r"[a-f0-9]{40}")
DIGEST = re.compile(r"[a-f0-9]{64}")


@dataclass(frozen=True)
class Finding:
    path: str
    rule: str
    line: int
    column: int
    end_column: int
    severity: str
    message: str


# Full statements, not bans on isolated words. Dot widths never skip a paragraph.
PHRASES = {
    "LQC-01": re.compile(
        r"(?:值得注意的是[，,:：]?\s*这(?:一)?点(?:十分|非常|尤其|相当)?重要"
        r"|众所周知[，,:：]?\s*这项工作意义重大"
        r"|(?:应当|需要)引起重视的是[，,:：]\s*这(?:件事|一点)的意义(?:自然|确实)?不容低估"
        r"|it is worth noting that (?:this|that) is (?:very |particularly |quite )?important"
        r"|(?:this|that) point (?:most )?(?:certainly |clearly )?deserves (?:our |close )?attention)",
        re.IGNORECASE,
    ),
    "LQC-03": re.compile(
        r"(?:(?:综上所述|总而言之)[，,:：]?\s*这为(?:未来|后续)(?:研究|发展|工作)奠定了坚实基础"
        r"|(?:由此可见|总的来说)[，,:：]\s*后续(?:建设|研究|工作)有了(?:扎实|稳固|良好)的起点"
        r"|(?:in conclusion|overall),?\s+(?:this lays|the results provide) a solid foundation for future work"
        r"|(?:taken together|all in all|overall),?\s+we (?:now )?have a "
        r"(?:promising|solid) springboard for (?:what comes next|future work))",
        re.IGNORECASE,
    ),
    "LQC-04": re.compile(
        r"(?:这(?:一)?问题不宜一概而论[，,；;]?\s*仍需结合实际情况综合研判"
        r"|具体问题需要具体分析[，,；;]?\s*仍应结合实际情况综合研判"
        r"|(?:至于(?:规模|范围|影响)(?:的)?(?:含义|解释)[，,]\s*)?"
        r"(?:还是|不妨)先(?:姑且)?放在具体语境里讨论为妥"
        r"|it depends on the specific circumstances and should be considered in context"
        r"|the nuances of each (?:situation|case) warrant a more nuanced approach)",
        re.IGNORECASE,
    ),
}
MESSAGES = {
    "LQC-01": "开场只强调重要性；指出事实、差异或需要采取的行动。",
    "LQC-02": "连续列出泛化免责；合并同义声明，保留独立的授权及适用条件。",
    "LQC-03": "结语没有报告结果；直接给出发现、有据限制或下一步。",
    "LQC-04": "回避式措辞未说明实际条件；列出会改变判断的证据或缺项。",
    "LQC-05": "与前一句字面重复；检查是否需要保留强调或删去重复。",
    "LQC-07": "构造测试与普遍现实有效性出现在同一断言；人工核对证据及推断范围。",
}
DEFENSE = re.compile(
    r"(?:不构成\s*(?P<zh>保证|背书|承诺|认可|担保|允诺)|\bnot\s+(?:an?\s+)?"
    r"(?P<en>guarantee|endorsement|commitment|promise|warranty|imprimatur|undertaking)\b)",
    re.IGNORECASE,
)
DEFENSE_GROUP = {
    spelling: category
    for category, spellings in {
        "guarantee": ("保证", "担保", "guarantee", "warranty"),
        "endorsement": ("背书", "认可", "endorsement", "imprimatur"),
        "commitment": ("承诺", "允诺", "commitment", "promise", "undertaking"),
    }.items()
    for spelling in spellings
}
GROUPED_DEFENSE_ZH = re.compile(
    r"(?:该|此|本)(?:内容|说明|文档|材料)只供(?:阅览|参考)[，,]\s*任何"
    r"(?P<terms>[^。！？;；]{1,180}?)(?:均|都)与(?:此|本材料)无涉"
)
GROUPED_DEFENSE_EN = re.compile(
    r"nothing (?:here|in this (?:note|document|summary)) should be (?:taken|read|treated) as "
    r"(?P<terms>[^.!?;]{1,180}?)(?: of any kind)?", re.IGNORECASE
)
DEFENSE_SEPARATOR = re.compile(r"\s*(?:[,，、]\s*(?:(?:or|and)\s+)?|[和或及]|\s+(?:and|or)\s+)\s*",
                               re.IGNORECASE)
SYNTHETIC = re.compile(
    r"(?:构造(?:测试|实验|演练)|合成(?:测试|实验|数据)|\bsynthetic (?:tests?|experiments?|fixtures?)\b)",
    re.IGNORECASE,
)
PROOF = re.compile(
    r"(?:已经)?(?:证明|证实)|\b(?:prove[sd]?|establish(?:es|ed)?|demonstrate[sd]?)\b",
    re.IGNORECASE,
)
UNIVERSAL_REAL = re.compile(
    r"(?:所有|任何)(?:真实|现实)(?:组织|案例|环境)|(?:普遍|必然)(?:真实有效|实证有效)"
    r"|\b(?:all|every|any)\s+(?:real(?:-world)?|actual)\s+"
    r"(?:organizations?|cases?|institutions?|settings?)\b", re.IGNORECASE,
)
NEGATED = re.compile(
    r"(?:并不|并未|不能|无法|尚未|不足以|不等于|不可|未能|不是|\b(?:not|never|cannot|"
    r"can['’]t|don['’]t|doesn['’]t|didn['’]t|without|insufficient)\b)", re.IGNORECASE
)
CONDITIONAL = re.compile(r"(?:假设|若要|是否|疑问|\b(?:whether|if|hypothetical|question)\b)",
                         re.IGNORECASE)
EPISTEMIC = re.compile(
    r"可能|或许|也许|有待|\b(?:may|might|could|possibly|potentially)\b", re.IGNORECASE
)
PUNCT = re.compile(r"[。！？!?]+|[.]+(?=\s|$)")
FENCE = re.compile(r"^ {0,3}(\x60{3,}|~{3,})(.*)$")
MD_EXCLUDED = re.compile(r"^(?: {4}|\t| {0,3}(?:>|#{1,6}(?:\s|$)|\|))")
BULLET = re.compile(r"^\s*(?:[-*+]|\d{1,9}[.)])\s+")
INLINE = re.compile(r"(\x60+)([^\x60\n]*?)\1|(?<=\])\([^)\n]{0,4096}\)|<https?://[^>\n]+>")
COMMENT = re.compile(r"<!--|-->")
EXAMPLE_CONTEXT = re.compile(
    r"(?:^|[。.!?;；])\s*(?:示例|例句|反例|对照例|例如|(?:counter)?example|for example)"
    r"[:：,，]\s*(?:从\s*)?", re.IGNORECASE,
)
EXAMPLE_QUOTE = re.compile(r'“[^“”]{1,1000}”|‘[^‘’]{1,1000}’|「[^「」]{1,1000}」|『[^『』]{1,1000}』|"[^"]{1,1000}"')
EXAMPLE_JOIN = re.compile(r"\s*(?:改为|改写为|替换为|→|to|versus)\s*", re.IGNORECASE)
LINE_LIMIT = 24_000


def _mask_inline(line):
    return INLINE.sub(lambda m: " " * len(m.group()), line)


def _mask_explicit_examples(line):
    spans = []
    for marker in EXAMPLE_CONTEXT.finditer(line):
        quote = EXAMPLE_QUOTE.match(line, marker.end())
        if quote is None:
            continue
        spans.append(quote.span())
        join = EXAMPLE_JOIN.match(line, quote.end())
        if join:
            variant = EXAMPLE_QUOTE.match(line, join.end())
            if variant:
                spans.append(variant.span())
    for start, end in sorted(set(spans), reverse=True):
        line = line[:start] + " " * (end - start) + line[end:]
    return line


def _segments(text, markdown):
    """Yield scan-visible lines, preserving original code point coordinates."""
    fence = None
    comment = False
    frontmatter = False
    for n, original in enumerate(text.splitlines(), 1):
        if len(original) > LINE_LIMIT:
            raise ValueError(f"line {n} exceeds {LINE_LIMIT} code points")
        line = original
        if not markdown:
            yield n, line
            continue
        if n == 1 and line == "---":
            frontmatter = True
            yield n, ""
            continue
        if frontmatter:
            if line in {"---", "..."}:
                frontmatter = False
            yield n, ""
            continue
        marker = FENCE.match(line)
        if fence:
            if marker and marker[1][0] == fence[0] and len(marker[1]) >= len(fence) and not marker[2].strip():
                fence = None
            yield n, ""
            continue
        if marker and not comment:
            fence = marker[1]
            yield n, ""
            continue
        if not comment and MD_EXCLUDED.match(line):
            yield n, ""
            continue
        cursor = 0
        parts = []
        for m in COMMENT.finditer(line):
            active_marker = m.group() == ("-->" if comment else "<!--")
            if active_marker:
                parts.append((" " * (m.start() - cursor) if comment else line[cursor:m.start()])
                             + " " * (m.end() - m.start()))
                cursor = m.end()
                comment = not comment
        parts.append(" " * (len(line) - cursor) if comment else line[cursor:])
        line = _mask_inline("".join(parts))
        if BULLET.match(line):
            line = BULLET.sub(lambda m: " " * len(m.group()), line, count=1)
        yield n, _mask_explicit_examples(line)


def _sentences(line):
    offset = 0
    for m in PUNCT.finditer(line):
        # Do not split initialisms or abbreviations inside a substantive line.
        if m.group() == "." and re.search(r"\b(?:e\.g|i\.e|etc|vs|Fig|No|Dr|Mr|Ms|[A-Z])$", line[:m.start()]):
            continue
        yield offset, m.end(), line[offset:m.end()]
        offset = m.end()
    if offset < len(line):
        yield offset, len(line), line[offset:]


def _is_overclaim(sentence):
    source = SYNTHETIC.search(sentence)
    proof = PROOF.search(sentence)
    if source is None or proof is None or source.end() > proof.start():
        return False
    scope = UNIVERSAL_REAL.search(sentence, proof.end())
    # Only direct positive synthetic -> universal external assertion.
    return (scope is not None
            and not NEGATED.search(sentence) and not CONDITIONAL.search(sentence)
            and not EPISTEMIC.search(sentence, source.end(), scope.start())
            and not sentence.endswith(("?", "？")))


def _is_defensive_stack(phrase):
    separate = {DEFENSE_GROUP[(m["zh"] or m["en"]).casefold()] for m in DEFENSE.finditer(phrase)}
    if len(separate) >= 3:
        return True
    grouped = GROUPED_DEFENSE_ZH.fullmatch(phrase) or GROUPED_DEFENSE_EN.fullmatch(phrase)
    if grouped is None:
        return False
    terms = [
        DEFENSE_GROUP.get(re.sub(r"^an?\s+", "", item.strip().casefold()))
        for item in DEFENSE_SEPARATOR.split(grouped["terms"])
    ]
    return None not in terms and len(set(terms)) >= 3


def scan(path, text):
    """No modifications or network; offsets are 1-based, end exclusive."""
    hits = []
    markdown = PurePosixPath(path).suffix.lower() in {".md", ".markdown"}
    previous = ""
    for line_no, visible in _segments(text, markdown):
        if not visible.strip():
            previous = ""
            continue
        for offset, _, statement in _sentences(visible):
            clean = statement.strip()
            if not clean:
                continue
            start = offset + len(statement) - len(statement.lstrip())
            end = start + len(clean)
            phrase = clean.rstrip("。！？.!?").strip()
            rules = [rid for rid, pattern in PHRASES.items() if pattern.fullmatch(phrase)]
            if _is_defensive_stack(phrase):
                rules.append("LQC-02")
            if _is_overclaim(clean):
                rules.append("LQC-07")
            key = " ".join(phrase.casefold().split())
            if key == previous and len(key) >= 12:
                rules.append("LQC-05")
            previous = key
            hits.extend(Finding(path, rid, line_no, start + 1, end + 1, "WARN", MESSAGES[rid])
                        for rid in sorted(rules))
    return hits


def _git(root, *args):
    try:
        run = subprocess.run(["git", "-C", str(root), *args], capture_output=True, check=False, timeout=20)
    except (OSError, subprocess.SubprocessError) as e:
        raise ValueError(f"Cannot read Git reference: {type(e).__name__}") from e
    if run.returncode:
        raise ValueError("Git command failed; check checkout and fixed commits")
    return run.stdout


def _safe_relative(path):
    p = PurePosixPath(path)
    return bool(path and not p.is_absolute() and p.as_posix() == path
                and ".." not in p.parts and "\\" not in path and ":" not in path
                and all(ord(c) >= 32 for c in path))


def changed_paths(root, base):
    if not COMMIT.fullmatch(base):
        raise ValueError("--since requires an exact 40-character commit hash")
    if _git(root, "status", "--porcelain", "--untracked-files=no"):
        raise ValueError("--since requires a clean tracked checkout")
    diff = _git(root, "diff", "--no-ext-diff", "--no-renames", "--name-only",
                "--diff-filter=ACMRT", "-z", f"{base}...HEAD", "--")
    return sorted(m for m in diff.decode("utf-8").split("\0")
                  if m and PurePosixPath(m).suffix.lower() in FORMATS)


def scan_files(root, paths):
    if len(paths) > MAX_FILES:
        raise ValueError(f"too many files (limit {MAX_FILES})")
    findings = []
    total = 0
    for name in sorted(set(paths)):
        if not _safe_relative(name) or PurePosixPath(name).suffix.lower() not in FORMATS:
            raise ValueError(f"not a supported relative text path: {name!r}")
        file = root.joinpath(*PurePosixPath(name).parts)
        if file.resolve(strict=True) != file or not file.is_file():
            raise ValueError(f"refusing symlink or non-regular input: {name!r}")
        with file.open("rb") as stream:
            data = stream.read(MAX_FILE_BYTES + 1)
        total += len(data)
        if len(data) > MAX_FILE_BYTES or total > MAX_TOTAL_BYTES:
            raise ValueError("scan input exceeds per-file or batch byte limit")
        findings.extend(scan(name, data.decode("utf-8")))
    return findings


def load_corpus(path):
    if path.stat().st_size > MAX_TOTAL_BYTES:
        raise ValueError("corpus exceeds byte limit")
    cases = []
    by_id = {}
    splits = {}
    source_splits = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        r = json.loads(line)
        rid, group, split = (r[k] for k in ("id", "family", "split"))
        if not isinstance(rid, str) or not rid or rid in by_id:
            raise ValueError("missing or duplicate corpus ID")
        if split not in {"development", "holdout"} or splits.setdefault(group, split) != split:
            raise ValueError("source family split overlap")
        source, ref = r["source"], r["reference"]
        if (not COMMIT.fullmatch(source["commit"]) or not _safe_relative(source["path"])
                or not DIGEST.fullmatch(source["sha256"])
                or type(source["start_line"]) != int or type(source["end_line"]) != int
                or not 0 < source["start_line"] <= source["end_line"]
                or source["end_line"] - source["start_line"] > 20):
            raise ValueError("invalid source pin")
        if source_splits.setdefault((source["commit"], source["path"]), split) != split:
            raise ValueError("source path split overlap")
        if r["origin"] not in {"repo_excerpt", "contrast_control", "counterfactual"}:
            raise ValueError("invalid origin")
        if r["lang"] not in {"zh", "en", "mixed"} or r["kind"] not in {
                "usage", "research", "governance", "overview", "release", "technical"}:
            raise ValueError("invalid sample language or document type")
        if (ref["actionable"] is not None and type(ref["actionable"]) is not bool
                or ref["assessor"] != "ai-rubric-v1" or ref["human_verified"] is not False
                or not isinstance(ref["rationale"], str) or not ref["rationale"].strip()):
            raise ValueError("invalid reference provenance")
        if not isinstance(r["text"], str) or not r["text"].strip():
            raise ValueError("missing corpus passage")
        by_id[rid] = r
        cases.append(r)
    if not cases:
        raise ValueError("empty corpus")
    for row in cases:
        if row["origin"] != "repo_excerpt":
            parent = by_id.get(row["parent_id"])
            if (parent is None or parent["origin"] != "repo_excerpt" or parent["source"] != row["source"]
                    or parent["family"] != row["family"] or parent["split"] != row["split"]
                    or not row.get("feature")):
                raise ValueError("counterfactual/control source or split invalid")
    return cases


def verify_sources(cases, root):
    files = {}
    errors = []
    excerpts = 0
    for case in cases:
        if case["origin"] != "repo_excerpt":
            continue
        excerpts += 1
        s = case["source"]
        pin = (s["commit"], s["path"])
        if pin not in files:
            files[pin] = _git(root, "show", f"{pin[0]}:{pin[1]}").decode("utf-8").splitlines()
        lines = files[pin]
        excerpt = "\n".join(lines[s["start_line"] - 1:s["end_line"]])
        if (len(lines) < s["end_line"] or excerpt != case["text"]
                or hashlib.sha256(excerpt.encode("utf-8")).hexdigest() != s["sha256"]):
            errors.append(case["id"])
    return {"excerpts": excerpts, "errors": errors}


def _divide(n, d):
    return round(n / d, 6) if d else None


def _metrics(rows):
    counts = dict(tp=0, fp=0, tn=0, fn=0, excluded=0, human_verified=0, total=len(rows))
    for row, rules in rows:
        label = row["reference"]["actionable"]
        counts["human_verified"] += int(row["reference"]["human_verified"])
        key = ("excluded" if label is None else "tp" if label and rules else "fn" if label
               else "fp" if rules else "tn")
        counts[key] += 1
    t, f, n, m = (counts[x] for x in ("tp", "fp", "tn", "fn"))
    return counts | dict(
        accuracy=_divide(t + n, t + f + n + m), precision=_divide(t, t + f),
        recall=_divide(t, t + m), f1=_divide(2 * t, 2 * t + f + m),
        false_positive_rate=_divide(f, f + n), false_negative_rate=_divide(m, m + t),
    )


def evaluate(cases, split):
    rows = [(r, sorted({hit.rule for hit in scan("sample.md", r["text"])}))
            for r in cases if split == "all" or r["split"] == split]
    if not rows:
        raise ValueError("no test cases in the requested split")
    chall = [(r, hit) for r, hit in rows if r["origin"] == "counterfactual"]
    lookup = {(r["parent_id"], r["feature"]): hit for r, hit in chall}
    pairs = []
    for (parent, feature), hit in lookup.items():
        if feature.endswith("-alias"):
            sibling = lookup.get((parent, feature[:-6]))
            if sibling is not None:
                pairs.append((bool(sibling), bool(hit)))

    def stratify(key, data=rows):
        return {v: _metrics([(r, h) for r, h in data if r[key] == v])
                for v in sorted({r[key] for r, _ in data})}

    return dict(
        check=CHECK_NAME, proposed_workflow=PROPOSED_WORKFLOW, rules_version=RULE_VERSION, reference="ai-rubric-v1; not human accuracy",
        split=split, overall=_metrics(rows), by_language=stratify("lang"),
        by_document_type=stratify("kind"), by_origin=stratify("origin"),
        counterfactuals_by_feature=stratify("feature", chall),
        robustness=dict(
            paired_base_alias_total=len(pairs),
            paired_base_alias_both_hit=sum(a and b for a, b in pairs),
            paired_base_only=sum(a and not b for a, b in pairs),
            paired_alias_only=sum(b and not a for a, b in pairs),
            paired_neither=sum(not a and not b for a, b in pairs),
        ),
        per_sample=[dict(id=r["id"], actionable=r["reference"]["actionable"], warnings=hits)
                    for r, hits in rows],
    )
