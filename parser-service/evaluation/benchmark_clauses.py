"""STEP 2 clause detection regression checks.

Run: python benchmark_clauses.py
Records observed matches. This does not prove accuracy of inner S/V/O/C tags.
"""
import json
from pathlib import Path
from main import nlp, analyze_sentence

def main():
    cases=json.loads((Path(__file__).resolve().parents[1] / "datasets" / "subordinate_clauses.json").read_text(encoding="utf8"))
    passed=0
    for case in cases:
        doc=nlp(case["english"])
        result=analyze_sentence(list(doc.sents)[0])
        found=any(
            c["title"]==case["clauseKind"] and case["clauseContains"] in c["sentence"]
            for c in result["clauses"]
        )
        passed+=int(found)
        print(("PASS" if found else "FAIL"), case["english"])
        print("    clauses:", [(c["title"], c["sentence"], c["pattern"]) for c in result["clauses"]])
        print("    matrix:", result["pattern"])
    print(f"Clause detection match: {passed}/{len(cases)}")
    return 0 if passed==len(cases) else 1

if __name__=="__main__":
    raise SystemExit(main())
