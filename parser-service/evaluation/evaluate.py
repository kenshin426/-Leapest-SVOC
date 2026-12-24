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

DATA_PATH = Path(__file__).resolve().parents[1] / "datasets" / "exam_style_gold.json"
PATTERN_RE = re.compile(r"\((SVOO|SVOC|SVC|SVO|SV)\)")

def extract_pattern(value):
    match = PATTERN_RE.search(value or "")
    return match.group(1) if match else None

def role_words(parts):
    return [(word.lower(), part["role"]) for part in parts
            for word in re.findall(r"\w+(?:['’]\w+)*", part["text"])]

def evaluate_roles(case, result):
    if "expectedParts" not in case:
        return None
    gold = role_words(case["expectedParts"])
    actual = role_words(result.get("parts") or [])
    aligned = [w for w, _ in gold] == [w for w, _ in actual]
    correct = sum(g == a for g, a in zip(gold, actual)) if aligned else 0
    return {"correct": correct, "total": len(gold), "aligned": aligned,
            "exact": aligned and gold == actual,
            "mismatches": [{"word": g[0], "expected": g[1], "predicted": a[1]}
                           for g, a in zip(gold, actual) if g != a] if aligned else []}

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
    roles = evaluate_roles(case, result)
    if roles is not None:
        checks.append(roles["exact"])
    special = None
    if "expectedSpecialConstructions" in case:
        def normalize(items):
            return sorted((x["kind"], x["dummy"].lower(), " ".join(x["actual"].lower().split())) for x in items)
        expected_special = normalize(case["expectedSpecialConstructions"])
        actual_special = normalize(result.get("specialConstructions") or [])
        special = {"expected": expected_special, "predicted": actual_special, "exact": expected_special == actual_special}
        checks.append(special["exact"])
    return {
        "special": special,
        "roles": roles,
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
    annotated = [r["roles"] for r in automatic if r.get("roles") is not None]
    special = [r["special"] for r in rows if r.get("special") is not None]
    return {"specialConstructionExact": ratio(sum(r["exact"] for r in special), len(special)),
            "wordRoleAccuracy": ratio(sum(r["correct"] for r in annotated), sum(r["total"] for r in annotated)),
            "sentenceRoleExact": ratio(sum(r["exact"] for r in annotated), len(annotated)),
            "roleAnnotatedCases": len(annotated),
            "pattern": patterns, "clauseRecall": ratio(sum(x["found"] for x in clauses), len(clauses)),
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
    for title, field in [("Special construction exact (including review cases)", "specialConstructionExact"), ("Pattern match", "pattern"), ("Expected clause recall", "clauseRecall"),
                         ("Expected modifier-link recall", "modifierRecall"), ("Full-case match", "fullCasePass"), ("Word role accuracy", "wordRoleAccuracy"), ("Sentence role exact", "sentenceRoleExact")]:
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
    parser.add_argument("--dataset", type=Path, default=DATA_PATH)
    parser.add_argument("--strict", action="store_true", help="Exit nonzero for any mismatch in non-review cases")
    parser.add_argument("--json", default="evaluation-results.json")
    parser.add_argument("--markdown", default="evaluation-report.md")
    args = parser.parse_args()
    cases = json.loads(args.dataset.read_text(encoding="utf-8"))["cases"]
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
        if row.get("special") is not None and not row["special"]["exact"]:
            print("  SPECIAL FAIL", row["special"])
    summary = summarize(results)
    Path(args.json).write_text(json.dumps({"summary": summary, "cases": results}, ensure_ascii=False, indent=2), encoding="utf-8")
    Path(args.markdown).write_text(markdown_report(summary, results), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 1 if args.strict and any(not r["pass"] for r in results if not r["review"]) else 0

if __name__ == "__main__":
    raise SystemExit(main())
