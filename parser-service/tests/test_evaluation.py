"""Checks for the evaluation machinery; no ML packages/models required."""
import json
import unittest
from pathlib import Path
from evaluation.evaluate import evaluate_result, summarize, extract_pattern, markdown_report

BASE = Path(__file__).resolve().parents[1] / "datasets"

class EvaluationTests(unittest.TestCase):
    def test_pattern_regex_matches_unambiguous_suffix(self):
        self.assertEqual(extract_pattern("第5文型候補 (SVOC)"), "SVOC")
        self.assertEqual(extract_pattern("第3文型候補 (SVO)"), "SVO")
        self.assertIsNone(extract_pattern("要確認"))

    def test_combines_pattern_clause_and_modifier_checks(self):
        case = {"id": "test", "english": "The nice boy who ran arrived quickly.",
                "expectedPattern": "SV", "expectedClauseKinds": ["形容詞節（関係詞節）"],
                "expectedModifiers": [{"from": "quickly", "to": "arrived"}]}
        analysis = {"pattern": "第1文型候補 (SV)",
                    "clauses": [{"title": "形容詞節（関係詞節）"}],
                    "modifierGraph": {"tokens": [{"text": "quickly"}, {"text": "arrived"}],
                                      "edges": [{"from": 0, "to": 1}]}}
        result = evaluate_result(case, analysis)
        self.assertTrue(result["pass"])
        analysis["modifierGraph"]["edges"] = []
        result = evaluate_result(case, analysis)
        self.assertFalse(result["pass"])
        self.assertFalse(result["modifiers"][0]["found"])

    def test_review_cases_are_separate_from_metrics(self):
        reviewed = {"id": "review", "english": "There is a book.", "expectedPattern": "SV",
                    "review": True}
        standard = {"id": "standard", "english": "Birds fly.", "expectedPattern": "SV"}
        cases = [evaluate_result(reviewed, {"pattern": "要確認"}),
                 evaluate_result(standard, {"pattern": "第1文型候補 (SV)"})]
        summary = summarize(cases)
        self.assertEqual(summary["reviewCases"], 1)
        self.assertEqual(summary["pattern"]["correct"], 1)
        self.assertEqual(summary["pattern"]["total"], 1)
        self.assertIn("Birds fly", markdown_report(summary, cases))

    def test_unique_and_valid_cases(self):
        data = json.loads((BASE / "exam_style_gold.json").read_text(encoding="utf8"))
        cases = data["cases"]
        self.assertGreaterEqual(len(cases), 20)
        self.assertEqual(len({c["id"] for c in cases}), len(cases))
        for c in cases:
            self.assertIn(c["expectedPattern"], {"SV", "SVC", "SVO", "SVOO", "SVOC"})
            self.assertTrue(c["english"].strip())
            self.assertIsInstance(c["expectedClauseKinds"], list)
            self.assertIsInstance(c["expectedModifiers"], list)
            self.assertIsInstance(c["review"], bool)

if __name__ == "__main__":
    unittest.main()
