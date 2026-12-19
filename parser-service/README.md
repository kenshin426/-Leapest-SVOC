# Leapest SVOC parser (free/open-source prototype)

This service uses spaCy dependency parsing and Berkeley Neural Parser (benepar) constituency trees. It does not call a paid LLM API.

## Run
```bash
docker build -t leapest-svoc .
docker run -p 7860:7860 leapest-svoc
```

## Deploy
Create a Hugging Face Space with Docker SDK and upload this directory. Free CPU Spaces can sleep and have cold starts; model loading may be slow. Check current platform quotas before relying on it.

Set Vercel environment variable `SVOC_PARSER_URL` to the Space URL (without trailing slash).

## Important limits
- This is a parser-assisted educational prototype, not a fully trained Japanese-school-grammar SVOC classifier.
- Dependency labels and phrase trees are mapped to S/V/O/C/M using explicit rules. Ambiguous cases must be reviewed.
- Translation and natural-language grammar explanations are intentionally not fabricated; the parser provides structural evidence only.
- Image OCR requires Tesseract English data; PDF text extraction is attempted first, with OCR fallback.
- The service is free/open-source software, but hosting, bandwidth, and compute availability depend on the hosting provider's free-tier policy.

## STEP 1: 基本5文型の正答テスト

`basic_five_patterns.json` に基本文型と難しい境界例の正解ラベルを保存しています。

Dockerイメージ作成後、次でベンチマークを実行します。

```bash
docker build -t leapest-svoc .
docker run --rm leapest-svoc python benchmark.py
```

**注意:** ベンチマークを実行していない状態では正答率を報告しません。比較対象はまず文型ラベルのみで、単語ごとのSVOCMの一致率も別途測定する必要があります。

## STEP 2: subordinate clauses

`clause_analysis.py` separates the matrix clause from supported embedded clauses.
Current candidates: relative/adjectival clauses (`relcl`, `acl`), nominal content and subject clauses (`ccomp`, `csubj`), and adverbial clauses (`advcl`).

Run regression checks:
```bash
docker build -t leapest-svoc .
docker run --rm leapest-svoc python benchmark.py
docker run --rm leapest-svoc python benchmark_clauses.py
```

The second benchmark evaluates only clause detection and rough labels, **not** accuracy of individual word tags, missing relative pronouns, or nested/clausal object complements. The tests have not yet been executed in this development environment. User-facing results must remain marked as tentative.

## STEP 3: modifier visualization

`modifier_graph.py` returns token positions and directed dependencies, and `ModifierGraphView.tsx` draws arrows from a modifier to its candidate target. Tapping a token highlights its links.

Run the dependency-map unit tests:
```bash
docker build -t leapest-svoc .
docker run --rm leapest-svoc python -m unittest test_modifier_graph.py
```

Current implementation draws an edge for selected spaCy dependencies such as `amod`, `advmod`, `relcl`, `advcl`, `prep` and `poss`; this is **not a gold-standard grammar annotation**. Prepositional attachment and relative-clause scope can be ambiguous. Long sentences are truncated to 70 displayed tokens and 30 edges. Results are still unverified in a deployed application.

## STEP 4: university entrance exam-style evaluation

- `exam_style_gold.json` contains 24 **original, exam-style** sentences with expected main clause patterns, clause kinds and selected modifier links.
- `evaluate.py` reports (1) main-clause pattern match, (2) recall of expected clauses, (3) recall of expected modifier links, and (4) complete case match.
- Items with `review: true` require human review and are excluded from headline figures; they are still shown in the report.
- This is a small regression suite and **does not measure general accuracy on real university exams**. The labels and ambiguous constructions need independent human checking.

Run on an environment with English models installed:
```bash
docker build -t leapest-svoc .
docker run --rm leapest-svoc python -m unittest -v test_evaluation.py test_modifier_graph.py
docker run --rm leapest-svoc python evaluate.py --strict --json /tmp/evaluation.json --markdown /tmp/evaluation.md
```

To preserve reports on the host, use a bind mount:
```bash
docker run --rm -v "$PWD/reports:/reports" leapest-svoc python evaluate.py --json /reports/results.json --markdown /reports/report.md
```

The GitHub Action runs lightweight checks for the evaluation code, **not full model inference**. The current development environment lacks the downloadable English models, so measured accuracy is not available until a full benchmark is executed.

## STEP 5: image/PDF extraction and proofreading

The UI uses a two-step workflow: select image/PDF → press **画像・PDFから英文を抽出** → manually inspect and edit the extracted English → press **確認した英文をSVOC解析する**.

- `POST /extract` accepts a single PNG/JPEG/WebP/PDF file and returns `extractedText`, page details, OCR confidence (Tesseract's word confidence, **not** a verified accuracy percentage), and warnings.
- Prefer text extraction from PDFs with embedded selectable text; otherwise render the page and use English OCR.
- Deskewing, layout analysis and multi-column reconstruction are not yet implemented. Manual correction is mandatory for high-stakes grammar study.
- Limits: 8 MB file, 10 PDF pages, 6000 returned characters; files with wrong MIME types are rejected.
- Vercel proxy `/api/svoc-extract` forwards upload to `SVOC_PARSER_URL/extract`, and `/api/svoc` analyzes *only* the corrected text.

Test locally with:
```bash
python -m unittest -v test_text_extraction.py
```

External tests of real photographed textbooks and scanned examination papers have not yet been performed. As in previous steps, deployment is separate from committing this code.
