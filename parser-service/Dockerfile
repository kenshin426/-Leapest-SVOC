FROM python:3.11-slim
RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-eng libgomp1 && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
RUN python -m spacy download en_core_web_sm
RUN python -c "import benepar; benepar.download('benepar_en3')"
COPY main.py clause_analysis.py modifier_graph.py text_extraction.py benchmark.py benchmark_clauses.py evaluate.py test_modifier_graph.py test_evaluation.py test_text_extraction.py basic_five_patterns.json subordinate_clauses.json exam_style_gold.json ./
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "7860"]
