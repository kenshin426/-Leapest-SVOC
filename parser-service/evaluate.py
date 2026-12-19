"""Evaluate school-grammar pattern, clause detection and modifier attachment.

The JSON dataset contains original exam-style sentences, NOT sourced from
real entrance examinations. The evaluation is a small developer regression
suite, not a scientifically representative accuracy estimate.

Usage from parser-service/:
  python evaluate.py
  python evaluate.py --strict
  python evaluate.py --json /tmp/evaluation.json --markdown /tmp/evaluation.md
"""
import argparse
import json
import re
from pathlib import Path

DATA_PATH = Path(__file__).with_name("exam_style_gold.json")
PATTERN_RE = re.compile(r"\((SVOO|SVOC|SVC|SVO|SV)\)")

def extract_pattern(value):
    match = PATTERN_RE.search(value or "")
    return match.group(1) if match else None

def evaluate_result(case, result):
    """Pure function, testable without installing spaCy or loading its models."""
    predicted = extract_pattern(result.get("pattern", ""))
    expected = case["expectedPattern"]
    clauses = result.get("clauses") or []
    detected_titles = [c.get("title", "") for c in clauses]
    expected_clauses = case.get("expectedClauseKinds", [])
    clause_checks = [{"expected": kind, "found": kind in detected_titles} for kind in expected_clauses]
    graph = result.get("modifierGraph") or {}
    tokens = graph.get("tokens") or []
    edges = graph.get("edges") or []
    actual_modifiers = set()
    for edge in edges:
        try:
            source = tokens[edge["from"]]["text"].lower()
            target = tokens[edge["to"]]["text"].lower()
            actual_modifiers.add((source, target))
        except (IndexError, TypeError, KeyError):
            continue
    modifier_checks = [
        {"from": item["from"], "to": item["to"], "found": (item["from"].lower(), item["to"].lower()) in actual_modifiers}
        for item in case.get("expectedModifiers", [])
    ]
    checks = [predicted == expected] + [i["found"] for i in clause_checks + modifier_checks]
    return {
        "id": case["id"],
        "sentence": case["english"],
        "review": bool(case.get("review", False)),
        "pattern": {"expected": expected, "predicted": predicted, "pass": predicted == expected},
        "clauses": clause_checks,
        "modifiers": modifier_checks,
        "pass": all(checks),
        "notes": "要人手確認：文法上の分析が教材によって異なる可能性" if case.get("review") else "",
    }

def summarize(rows):
    # Review cases appear in detailed results but do not enter headline accuracy.
    reviewed = [r for r in rows if r["review"]]
    automatic = [r for r in rows if not r["review"]]
    def ratio(n, d):
        return {"correct": n, "total": d, "percentage": round(100 * n / d, 1) if d else None}
    patterns = ratio(sum(r["pattern"]["pass"] for r in automatic), len(automatic))
    clauses = [x for r in automatic for x in r["clauses"]]
    modifiers = [x for r in automatic for x in r["modifiers"]]
    return {"pattern": patterns, "clauseRecall": ratio(sum(x["found"] for x in clauses), len(clauses)),
            "modifierRecall": ratio(sum(x["found"] for x in modifiers), len(modifiers)),
            "reviewCases": len(reviewed), "automaticCases": len(automatic),
            "fullCasePass": ratio(sum(r["pass"] for r in automatic), len(automatic))}

def markdown_report(summary, results):
    lines = [
        "# SVOC evaluation report",
        "",
        "This is a small, hand-authored developer regression suite, not an objective benchmark of entrance-exam accuracy.",
        "Cases requiring human review are omitted from headline measurements.",
        "",
        "| Metric | Correct | Total | Rate |",
        "|---|---:|---:|---:|",
    ]
    for title, field in [("Pattern match", "pattern"), ("Expected clause recall", "clauseRecall"),
                         ("Expected modifier-link recall", "modifierRecall"), ("Full-case match", "fullCasePass")]:
        value = summary[field]
        rate = f'{value["percentage"]}%' if value["percentage"] is not None else "N/A"
        lines.append(f'| {title} | {value["correct"]} | {value["total"]} | {rate} |')
    lines.extend(["", f'Human-review cases: {summary["reviewCases"]}', "", "## Cases", "",
                  "| ID | Result | Expected | Predicted | Text |",
                  "|---|---|---|---|---|"])
    for row in results:
        status = "REVIEW" if row["review"] else ("PASS" if row["pass"] else "FAIL")
        text = row["sentence"].replace("|", "\\|")
        lines.append(f'| {row["id"]} | {status} | {row["pattern"]["expected"]} | {row["pattern"]["predicted"] or "?"} | {text} |')
    return "\n".join(lines) + "\n"

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--strict", action="store_true", help="Exit nonzero for any mismatch in non-review cases")
    parser.add_argument("--json", default="evaluation-results.json")
    parser.add_argument("--markdown", default="evaluation-report.md")
    args = parser.parse_args()
    cases = json.loads(DATA_PATH.read_text(encoding="utf-8"))["cases"]
    # Heavy dependencies are imported only when actually evaluating.
    from main import nlp, analyze_sentence
    results = []
    for case in cases:
        doc = nlp(case["english"])
        sentences = list(doc.sents)
        if not sentences:
            result = {}
        else:
            result = analyze_sentence(sentences[0])
        row = evaluate_result(case, result)
        results.append(row)
        print(("REVIEW" if row["review"] else "PASS" if row["pass"] else "FAIL").ljust(7),
              row["id"], f'{row["pattern"]["expected"]} -> {row["pattern"]["predicted"]}', case["english"])
    summary = summarize(results)
    Path(args.json).write_text(json.dumps({"summary": summary, "cases": results}, ensure_ascii=False, indent=2), encoding="utf-8")
    Path(args.markdown).write_text(markdown_report(summary, results), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 1 if args.strict and any(not r["pass"] for r in results if not r["review"]) else 0

if __name__ == "__main__":
    raise SystemExit(main())
