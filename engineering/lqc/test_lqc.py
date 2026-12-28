"""LQC prototype contracts and negative cases."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from engineering.lqc.lqc import evaluate, load_corpus, scan, verify_sources

ROOT = Path(__file__).resolve().parents[2]
CORPUS = ROOT / "research/ENG/docs/technical/lqc/reference-set.jsonl"


class TextTests(unittest.TestCase):
    def rules(self, text):
        return {x.rule for x in scan("a.md", text)}

    def test_empty_wrapper_in_both_languages(self):
        self.assertEqual(self.rules("值得注意的是，这一点十分重要。"), {"LQC-01"})
        self.assertEqual(self.rules("It is worth noting that this is particularly important."), {"LQC-01"})
        self.assertEqual(self.rules("值得注意的是，Windows 有 1 项预期跳过。"), set())

    def test_narrow_paraphrases_keep_concrete_followthrough(self):
        examples = (
            ("应当引起重视的是，这件事的意义自然不容低估。", "LQC-01"),
            ("This point certainly deserves our attention.", "LQC-01"),
            ("由此可见，后续研究有了稳固的起点。", "LQC-03"),
            ("All in all, we have a promising springboard for what comes next.", "LQC-03"),
            ("The nuances of each case warrant a more nuanced approach.", "LQC-04"),
            ("还是先放在具体语境里讨论为妥。", "LQC-04"),
        )
        for text, rule in examples:
            with self.subTest(text=text):
                self.assertEqual(self.rules(text), {rule})
        for text in (
            "应当引起重视的是，这次遗漏了两条独立样本。",
            "This point certainly deserves our attention because audit logs are incomplete.",
            "由此可见，后续研究有了统一的 12 例基线。",
            "All in all, the dependency audit gives us a stable starting point for validation.",
            "The nuances of each case warrant a more nuanced approach when consent is uncertain.",
            "还是先放在具体语境里讨论为妥，接下来比较两组数据采集条件。",
            "The rehearsal outcomes were useful, but cannot establish real-world validity.",
            "演练结果可能表明记录完整，实际机构的适用性仍待验证。",
            "这个四层模型分别记载研究类型、来源、资源和结论状态。",
            "A four-layer registry separates evidence, provenance, decisions and review status.",
        ):
            with self.subTest(text=text):
                self.assertFalse(self.rules(text))

    def test_generic_grouped_disclaimers_count_distinct_concepts(self):
        self.assertEqual(self.rules("本说明只供参考，任何担保、认可和允诺均与此无涉。"), {"LQC-02"})
        self.assertEqual(self.rules(
            "Nothing in this note should be read as a promise, an endorsement, or a guarantee."
        ), {"LQC-02"})
        for text in (
            "不构成保证，不构成担保，不构成保证。",
            "Nothing here should be taken as a promise, a commitment, or an undertaking of any kind.",
            "Nothing in this note should be read as a release, authorization, or permission to unblind.",
            "Nothing in this note should be read as a guarantee that the measured effects generalize.",
            "本说明只供参考，任何真实样本访问、解盲和裁定均与此无涉。",
            "不是知情同意，不是审批，不是研究阶段裁定。",
        ):
            with self.subTest(text=text):
                self.assertFalse(self.rules(text))

    def test_scoped_disclaimer_is_not_penalized(self):
        self.assertEqual(self.rules("本诊断不构成 GJ-1 裁定，不改变冻结阈值，不授予真实数据访问权限。"), set())
        self.assertEqual(self.rules("Synthetic tests are not evidence of empirical effectiveness."), set())

    def test_only_generic_defensive_stack(self):
        self.assertEqual(self.rules("仅供参考，不构成保证，不构成背书，不构成承诺。"), {"LQC-02"})
        self.assertEqual(self.rules("This is not a guarantee, not an endorsement, and not a commitment."), {"LQC-02"})
        self.assertFalse(self.rules("This is not a substitute for consent, not a release, and not a GJ-1 decision."))

    def test_never_mark_contextual_doubt_as_evasion(self):
        self.assertEqual(self.rules("It depends on the specific circumstances and should be considered in context."), {"LQC-04"})
        self.assertFalse(self.rules("It depends on whether the review took place before unblinding."))

    def test_generic_summary_does_not_flag_concrete_result(self):
        self.assertEqual(self.rules("综上所述，这为未来发展奠定了坚实基础。"), {"LQC-03"})
        self.assertFalse(self.rules("综上所述，冻结样本的 9 项检查全部通过。"))

    def test_synthetic_external_effectiveness_conflict(self):
        self.assertEqual(self.rules("构造测试证明该模型在所有真实组织中均有效。"), {"LQC-07"})
        self.assertEqual(self.rules("Synthetic tests prove this model is effective in all real organizations."), {"LQC-07"})
        self.assertFalse(self.rules("Synthetic tests do not prove effectiveness in all real organizations."))
        self.assertFalse(self.rules("构造测试证明固定输入的回归一致性。"))
        self.assertFalse(self.rules("构造测试不能证明在所有真实组织中有效。"))
        self.assertFalse(self.rules("We tested 7 synthetic fixtures under the frozen configuration."))
        self.assertFalse(self.rules("Synthetic tests did not prove this model is effective in all real organizations."))

    def test_explicit_epistemic_limits_and_nonautomatic_categories(self):
        for text in (
            "Synthetic tests might demonstrate effectiveness in all real organizations after validation.",
            "构造测试可能证明所有真实组织均有效，尚待实证验证。",
            "样本量有限，公开日期未知；未复核数据时不应扩大推断。",
            "The reviewers may disagree because no real cases were tested.",
            "The framework uses a multidimensional, multistage calibration taxonomy.",
            "Synthetic tests demonstrate that the method may be effective in every real setting.",
            "构造测试证实模型可能在所有真实组织中有效。",
        ):
            with self.subTest(text=text):
                self.assertFalse(self.rules(text))

    def test_rules_manual_counterexamples_do_not_self_alert(self):
        doc = CORPUS.parent / "validation.md"
        self.assertFalse(scan(doc.name, doc.read_text(encoding="utf-8")))

    def test_repetition_has_precise_original_span(self):
        s = "标题\n\n- 验证队列须与校准队列隔离。验证队列须与校准队列隔离。"
        hit, = scan("文件.md", s)
        self.assertEqual((hit.rule, hit.line, hit.severity), ("LQC-05", 3, "WARN"))
        line = s.splitlines()[2]
        self.assertEqual(line[hit.column - 1:hit.end_column - 1], "验证队列须与校准队列隔离。")

    def test_no_cross_paragraph_duplicate(self):
        t = "The checker validates source hashes."
        self.assertEqual(self.rules(t + "\n" + t), {"LQC-05"})
        self.assertFalse(self.rules(t + "\n\n" + t))

    def test_markdown_ignored_zones_do_not_raise_warning(self):
        filler = "值得注意的是，这一点十分重要。"
        for wrapped in (
            "~~~text\n" + filler + "\n~~~",
            "\x60\x60\x60text\n" + filler + "\n\x60\x60\x60",
            "> " + filler, "    " + filler, "# " + filler,
            "<!--\n" + filler + "\n-->", "\x60" + filler + "\x60",
            "[词语](https://example.invalid/" + filler + ")", "| " + filler + " |",
            "---\ntitle: " + filler + "\n---",
        ):
            with self.subTest(wrapped=wrapped):
                self.assertFalse(self.rules(wrapped))

    def test_explicit_example_quotes_are_not_prose_claims(self):
        for text in (
            "示例：从“构造测试证明所有真实组织有效”改为“演练产出假设”。",
            'Counterexample: "Synthetic tests prove this is effective in all real organizations."',
            "例如，“综上所述，这为未来发展奠定了坚实基础。”是空洞结语。",
        ):
            with self.subTest(text=text):
                self.assertFalse(self.rules(text))
        self.assertEqual(self.rules(
            "示例：“构造测试证明所有真实组织有效”。构造测试证明所有真实组织有效。"
        ), {"LQC-07"})
        self.assertEqual(self.rules(
            "作者断言：“构造测试证明所有真实组织有效”。"
        ), {"LQC-07"})

    def test_typographic_examples_exempt_only_the_marked_quote(self):
        suffix = "Synthetic tests prove this is effective in all real organizations."
        for marker, quotes in (("Counterexample:", "“”"), ("For example,", "“”"),
                               ("Counterexample:", "‘’")):
            text = f'{marker} {quotes[0]}{suffix}{quotes[1]} Then an assertion follows. {suffix}'
            with self.subTest(marker=marker, quotes=quotes):
                hits = scan("a.md", text)
                self.assertEqual([(hit.rule, hit.column) for hit in hits],
                                 [("LQC-07", text.rindex(suffix) + 1)])
        self.assertEqual(self.rules(f'The author claims: “{suffix}”'), {"LQC-07"})
        self.assertFalse(self.rules(f'Example: “{suffix}”'))

    def test_preserve_line_and_columns_after_comment(self):
        text = "<!--memo--> 值得注意的是，这一点十分重要。"
        h, = scan("a.md", text)
        self.assertEqual(h.column, text.index("值") + 1)
        self.assertEqual(h.end_column, len(text) + 1)

    def test_plain_text_is_not_treated_as_indented_code(self):
        hits = scan("note.txt", "    It is worth noting that this is particularly important.")
        self.assertEqual(len(hits), 1)
        self.assertEqual(hits[0].column, 5)


class EvaluationTests(unittest.TestCase):
    def test_load_and_provenance(self):
        cases = load_corpus(CORPUS)
        self.assertEqual(len(cases), 77)
        self.assertEqual(verify_sources(cases, ROOT)["excerpts"], 38)
        self.assertFalse(verify_sources(cases, ROOT)["errors"])

    def test_report_tracks_indeterminate_and_namesakes(self):
        out = evaluate(load_corpus(CORPUS), "holdout")
        count = out["overall"]
        self.assertEqual(count["total"], sum(count[x] for x in ("tp", "fp", "tn", "fn", "excluded")))
        self.assertGreater(count["excluded"], 0)
        self.assertEqual(count["human_verified"], 0)
        self.assertGreater(count["fn"], 0)
        self.assertGreater(count["tp"], 0)
        self.assertIn("en", out["by_language"])
        self.assertIn("repeat", out["counterfactuals_by_feature"])
        self.assertIn("paired_base_alias_both_hit", out["robustness"])
        self.assertEqual(out, evaluate(load_corpus(CORPUS), "holdout"))

    def test_corpus_rejects_family_leakage(self):
        cases = load_corpus(CORPUS)
        row = dict(cases[0], id="unexpected_holdout_variant", split="holdout")
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "x.jsonl"
            p.write_text("\n".join(json.dumps(r) for r in cases + [row]), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "split"):
                load_corpus(p)

    def test_provenance_tamper_fails(self):
        cases = load_corpus(CORPUS)
        changed = [dict(cases[0], text="changed")] + cases[1:]
        self.assertTrue(verify_sources(changed, ROOT)["errors"])


class CLITests(unittest.TestCase):
    def call(self, *args):
        return subprocess.run([sys.executable, "-B", "-m", "engineering.lqc", *args],
                              cwd=ROOT, check=False, capture_output=True, text=True)

    def test_advisory_warn_exits_zero(self):
        # Each repo source excerpt still exists in the supplied snapshot; use a temporary input for CLI.
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "a.md").write_text("构造测试证明该模型在所有真实组织中均有效。", encoding="utf-8")
            r = self.call("scan", "--root", d, "a.md")
            self.assertEqual(r.returncode, 0, r.stderr)
            data = json.loads(r.stdout)
            self.assertEqual(data["verdict"], "WARN")
            self.assertEqual(data["check"], "MQG / LQC")
            self.assertEqual(data["proposed_workflow"], "mqg-lqc.yml")

    def test_missing_input_is_tool_failure(self):
        r = self.call("scan", "missing.md")
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertEqual(json.loads(r.stdout)["verdict"], "FAIL")

    def test_symlink_is_not_read(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "x.md").symlink_to(ROOT / "README.md")
            r = self.call("scan", "--root", d, "x.md")
            self.assertEqual(r.returncode, 2, r.stderr)

    def test_incremental_checks_committed_changed_files_only(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            subprocess.run(["git", "init", "-q", d], check=True)
            a, b = root / "a.md", root / "b.md"
            for p in (a, b):
                p.write_text("It is worth noting that this is particularly important.\n", encoding="utf-8")

            def commit(message):
                subprocess.run(["git", "-C", d, "add", "."], check=True)
                subprocess.run(["git", "-C", d, "-c", "user.name=LQC fixture",
                                "-c", "user.email=lqc@example.invalid", "-c", "commit.gpgsign=false",
                                "commit", "-qm", message], check=True)

            commit("base")
            base = subprocess.check_output(["git", "-C", d, "rev-parse", "HEAD"], text=True).strip()
            b.write_text("It is worth noting that this is particularly important.\nConcrete fact.\n", encoding="utf-8")
            commit("update b")
            r = self.call("scan", "--root", d, "--since", base)
            self.assertEqual(r.returncode, 0, r.stderr)
            data = json.loads(r.stdout)
            self.assertEqual(data["files"], ["b.md"])
            self.assertEqual([f["path"] for f in data["findings"]], ["b.md"])
            a.write_text("dirty\n", encoding="utf-8")
            self.assertEqual(self.call("scan", "--root", d, "--since", base).returncode, 2)


if __name__ == "__main__":
    unittest.main()
