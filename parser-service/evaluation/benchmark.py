"""Regression benchmark for Leapest's basic school-grammar patterns.

Run from parser-service/: python benchmark.py
Requires dependencies and English models installed as in Dockerfile.
This reports failures instead of presenting guessed accuracy.
"""
import json
import re
from pathlib import Path
from main import nlp, analyze_sentence

def label(pattern: str) -> str | None:
    match = re.search(r"\((SVOO|SVOC|SVC|SVO|SV)\)", pattern)
    return match.group(1) if match else None

def run():
    fixtures = json.loads((Path(__file__).resolve().parents[1] / "datasets" / "basic_five_patterns.json").read_text(encoding="utf8"))
    checked = 0
    passed = 0
    rows = []
    for row in fixtures:
        doc = nlp(row["english"])
        sent = list(doc.sents)[0]
        result = analyze_sentence(sent)
        predicted = label(result["pattern"])
        status = "REVIEW" if row.get("ambiguous") else ("PASS" if predicted == row["pattern"] else "FAIL")
        if not row.get("ambiguous"):
            checked += 1
            passed += status == "PASS"
        rows.append({"sentence": row["english"], "expected": row["pattern"], "predicted": predicted, "status": status, "parts": result["parts"]})
        print(f'{status:6} expected={row["pattern"]:4} predicted={str(predicted):4}  {row["english"]}')
    print(f"\nBasic pattern match (excluding ambiguous items): {passed}/{checked} ({passed/checked:.1%})")
    output = Path("benchmark-results.json")
    output.write_text(json.dumps({"passed": passed, "checked": checked, "results": rows}, ensure_ascii=False, indent=2), encoding="utf8")
    print("Saved:", output)
    return 0 if passed == checked else 1

if __name__ == "__main__":
    raise SystemExit(run())
