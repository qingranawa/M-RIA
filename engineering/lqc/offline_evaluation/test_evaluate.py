"""Offline fixed contrast integrity and AI-opinion handling tests."""
import json
from pathlib import Path
import tempfile
import unittest

from engineering.lqc.offline_evaluation.evaluate import (
    CORPUS, CORPUS_SHA, PACKET_SHA, blind_packet, load_corpus, load_ai_review,
    metrics, packet_id, sha, stable_json,
)


class TestLQCOffline(unittest.TestCase):
    def setUp(self):
        self.rows = load_corpus()

    def test_exact_pre_scan_anchor(self):
        self.assertEqual(sha(CORPUS.read_bytes()), CORPUS_SHA)
        self.assertEqual(len(self.rows), 52)
        self.assertEqual(sum(r["reference"] is None for r in self.rows), 1)

    def test_tampered_corpus_not_used(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp) / "altered.json"
            f.write_bytes(CORPUS.read_bytes()+b" ")
            with self.assertRaisesRegex(ValueError,"pre-scan anchor"):
                load_corpus(f)

    def test_blind_packet_anchored_and_has_no_labels(self):
        data=blind_packet(self.rows)
        self.assertEqual(sha(data),PACKET_SHA)
        items=json.loads(data)["items"]
        self.assertEqual(len(items),52)
        self.assertEqual(len({x["packet_id"] for x in items}),52)
        self.assertTrue(all(set(x) == {"packet_id","text"} for x in items))

    def test_metrics_exclude_unknown_and_keep_disagreement(self):
        data=[{"x":True,"y":True},{"x":False,"y":True},{"x":True,"y":False},
              {"x":False,"y":False},{"x":None,"y":True},{"x":True,"y":None}]
        r=metrics(data,"x","y")
        self.assertEqual((r["tp"],r["fp"],r["tn"],r["fn"],r["excluded"]),(1,1,1,1,2))
        self.assertEqual(r["agreement"],0.5)

    def review(self):
        return {"format":"MRIA-LQC-AI-REVIEW/1","packet_sha256":PACKET_SHA,
                "reviewer":"format-fixture-only","labels":[{"packet_id":packet_id(r),
                "actionable":None,"rationale":"Synthetic abstention fixture."} for r in self.rows]}

    def test_AI_review_remains_nonhuman_declared_metadata(self):
        value=self.review()
        with tempfile.TemporaryDirectory() as tmp:
            f=Path(tmp)/"review.json"
            f.write_bytes(stable_json(value))
            result=load_ai_review(f,self.rows)
            self.assertEqual(result["human_verified"],0)
            self.assertFalse(result["identity_and_isolation_attested_by_tool"])
            self.assertEqual(len(result["labels"]),52)

    def test_invalid_AI_review_rejected(self):
        for variant in ("wrong-packet","missing","duplicate","bad-label","blank-reason","false-human"):
            with self.subTest(variant=variant), tempfile.TemporaryDirectory() as tmp:
                value=self.review()
                if variant=="wrong-packet": value["packet_sha256"]="0"*64
                elif variant=="missing": value["labels"].pop()
                elif variant=="duplicate": value["labels"][-1]=value["labels"][0]
                elif variant=="bad-label": value["labels"][0]["actionable"]=1
                elif variant=="blank-reason": value["labels"][0]["rationale"]=" "
                else: value["human_verified"]=52
                f=Path(tmp)/"review.json"
                f.write_bytes(stable_json(value))
                with self.assertRaises(ValueError):
                    load_ai_review(f,self.rows)


if __name__ == "__main__":
    unittest.main()
