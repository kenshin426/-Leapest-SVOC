# Leapest SVOC parser

spaCy-based English grammar analysis with rule-based SVOCM mapping and Tesseract English OCR. No paid LLM API is required. Ambiguous grammar and OCR output require review.

## Layout

- `main.py`: FastAPI entry point (`/health`, `/analyze`, `/extract`).
- `analysis/`: grammar rules and dependency recovery.
- `document/`: normalization, paragraph analysis, API responses and file extraction.
- `ocr/`: OCR quality and experimental layout helpers. Real-photo experiments are not integrated automatically.
- `evaluation/`: reproducible benchmarks and integration checks.
- `datasets/`: evaluation fixtures.
- `tests/`: unit tests.

## Build and run

```bash
docker build --build-arg SPACY_MODEL=en_core_web_trf -t leapest-svoc-trf:cleanup .
docker run --rm -p 127.0.0.1:7860:7860 leapest-svoc-trf:cleanup
```

Use `en_core_web_sm` for a smaller model. Optional benepar is not installed by the default Dockerfile.

## Checks

Run from `parser-service`:

```bash
python -m unittest -v tests.test_evaluation tests.test_modifier_graph
docker run --rm leapest-svoc-trf:cleanup python -m unittest discover -s tests -v
docker run --rm leapest-svoc-trf:cleanup python -m evaluation.benchmark
docker run --rm leapest-svoc-trf:cleanup python -m evaluation.benchmark_clauses
docker run --rm leapest-svoc-trf:cleanup python -m evaluation.evaluate --dataset datasets/eval_development.json --strict
```

Repeat the last command for `eval_validation.json`, `eval_final.json`, and `eval_challenge.json`. GitHub Actions runs lightweight unit tests, not model accuracy checks. Evaluation fixtures are not independent evidence of real-world accuracy.

## Image and PDF input

Use `/extract`, review and correct the text, then analyze it. PDF text is preferred over OCR. Limits: 8 MB, 10 PDF pages, 6000 characters. OCR confidence is not verified accuracy. Local experimental photos, outputs and logs must not be committed.

## Deployment

Use the Docker service on a compatible host and set Vercel `SVOC_PARSER_URL` to its base URL. See `SPACE_README.md` for Docker Space configuration. Hosting quotas and costs vary. Authentication and rate limiting are not implemented; avoid private uploads and unrestricted public exposure.
