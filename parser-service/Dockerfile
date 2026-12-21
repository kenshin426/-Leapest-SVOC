FROM python:3.11-slim
RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-eng libgomp1 && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
ARG SPACY_MODEL=en_core_web_sm
RUN if [ "$SPACY_MODEL" = "en_core_web_trf" ]; then \
      pip install --no-cache-dir --index-url https://download.pytorch.org/whl/cpu torch==2.6.0 && \
      python -c "import torch; assert torch.version.cuda is None, 'CPU-only PyTorch required'"; \
    fi
RUN python -m spacy download "$SPACY_MODEL"
RUN if [ "$SPACY_MODEL" = "en_core_web_trf" ]; then \
      python -c "import torch; assert torch.version.cuda is None, 'CPU-only PyTorch required'"; \
    fi
ENV SPACY_MODEL=${SPACY_MODEL}
COPY main.py clause_analysis.py infinitive_semantics.py gerund_analysis.py participle_analysis.py modifier_graph.py text_extraction.py benchmark.py benchmark_clauses.py evaluate.py test_modifier_graph.py test_evaluation.py test_text_extraction.py basic_five_patterns.json subordinate_clauses.json exam_style_gold.json ./
ENV PYTHONUNBUFFERED=1
EXPOSE 7860
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "7860"]
