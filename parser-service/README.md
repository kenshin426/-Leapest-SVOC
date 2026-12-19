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
