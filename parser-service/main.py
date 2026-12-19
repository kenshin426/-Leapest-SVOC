import io
import re
from typing import Any
import fitz
import spacy
import benepar
import pytesseract
from PIL import Image
from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from fastapi.middleware.cors import CORSMiddleware

app = FastAPI(title="Leapest SVOC Parser", version="0.1.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["POST","GET"], allow_headers=["*"])
nlp = spacy.load("en_core_web_sm")
if not nlp.has_pipe("benepar"):
    nlp.add_pipe("benepar", config={"model": "benepar_en3"})

def extract_upload(name: str, mime: str, data: bytes) -> str:
    if mime == "application/pdf" or name.lower().endswith(".pdf"):
        doc = fitz.open(stream=data, filetype="pdf")
        pages = []
        for page in doc[:10]:
            text = page.get_text("text").strip()
            if not text:
                pix = page.get_pixmap(matrix=fitz.Matrix(1.5, 1.5))
                image = Image.open(io.BytesIO(pix.tobytes("png")))
                text = pytesseract.image_to_string(image, lang="eng")
            pages.append(text)
        return "\n".join(pages)
    image = Image.open(io.BytesIO(data))
    return pytesseract.image_to_string(image, lang="eng")

def role_for(token) -> str:
    dep = token.dep_.lower()
    if dep in {"nsubj", "nsubjpass", "csubj", "csubjpass", "expl"}: return "S"
    if dep in {"dobj", "obj", "pobj", "attr_obj"}: return "O"
    if dep in {"iobj", "dative"}: return "O"
    if dep in {"attr", "acomp", "oprd", " acomp"}: return "C"
    if dep in {"ROOT"} or token.pos_ == "VERB" and dep in {"conj"}: return "V"
    if dep in {"aux", "auxpass", "neg", "prt"}: return "V"
    if dep in {"advmod", "obl", "npadvmod", "advcl", "prep", "agent", "mark"}: return "M"
    if token.pos_ in {"PUNCT", "CCONJ", "SCONJ", "DET", "ADP"}: return "OTHER"
    return "OTHER"

def group_parts(sent):
    # Preserve token order; merge adjacent tokens assigned the same role.
    groups = []
    for token in sent:
        role = role_for(token)
        value = token.text
        if groups and groups[-1]["role"] == role and token.pos_ != "PUNCT":
            groups[-1]["text"] += token.whitespace_ and (" " + value) or value
        else:
            groups.append({"text": value, "role": role, "explanation": f"依存関係: {token.dep_} / 品詞: {token.pos_}"})
    return groups

def pattern_for(parts):
    roles = [p["role"] for p in parts if p["role"] in {"S","V","O","C"}]
    # Only summarize the core; never claim a pattern when required roles are absent.
    core = "".join(roles)
    patterns = {"SV":"第1文型 (SV)", "SVC":"第2文型 (SVC)", "SVO":"第3文型 (SVO)", "SVOO":"第4文型 (SVOO)", "SVOC":"第5文型 (SVOC)"}
    return patterns.get(core, "要確認（構文の省略・節・複雑な構造の可能性）")

@app.get("/health")
def health():
    return {"ok": True, "engine": "spaCy + benepar"}

@app.post("/analyze")
async def analyze(text: str = Form(""), file: UploadFile | None = File(None)):
    extracted = text.strip()
    if file:
        data = await file.read()
        if len(data) > 8 * 1024 * 1024: raise HTTPException(413, "ファイルは8MB以下にしてください。")
        extracted += "\n" + extract_upload(file.filename or "upload", file.content_type or "", data)
    if not extracted.strip(): raise HTTPException(400, "英文を読み取れませんでした。")
    doc = nlp(extracted[:12000])
    sentences = []
    for sent in list(doc.sents)[:10]:
        parts = group_parts(sent)
        try: tree = sent._.parse_string
        except Exception: tree = ""
        sentences.append({
            "original": sent.text,
            "pattern": pattern_for(parts),
            "translation": "無料の構文解析エンジンでは翻訳を生成しません。",
            "parts": parts,
            "clauses": [],
            "explanation": "色分けはspaCyの依存構造ラベルをS/V/O/C/Mに対応付けた暫定結果です。下の構文木と各語の依存関係を確認してください。",
            "notes": [f"構文木: {tree}" if tree else "構文木を取得できませんでした。", "この分類は学習用の補助です。複雑な節・倒置・省略・慣用表現では誤判定する可能性があります。"]
        })
    return {"extractedText": extracted, "warnings": ["無料の統語解析モデルによる暫定判定です。学校文法のSVOCと依存文法の関係は一対一ではありません。必ず原文と構文木を確認してください。"], "sentences": sentences}
