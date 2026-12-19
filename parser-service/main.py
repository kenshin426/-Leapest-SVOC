import io
import fitz
import spacy
import benepar
import pytesseract
from PIL import Image
from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from clause_analysis import collect_clauses, find_subordinate_heads
from modifier_graph import modifier_graph

app = FastAPI(title="Leapest SVOC Parser", version="0.3.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["POST", "GET"], allow_headers=["*"])
nlp = spacy.load("en_core_web_sm")
if not nlp.has_pipe("benepar"):
    nlp.add_pipe("benepar", config={"model": "benepar_en3"})

SUBJECT_DEPS = {"nsubj", "nsubjpass", "csubj", "csubjpass"}
OBJECT_DEPS = {"dobj", "obj"}
INDIRECT_OBJECT_DEPS = {"iobj", "dative"}
COMPLEMENT_DEPS = {"attr", "acomp", "oprd", "xcomp"}
MODIFIER_DEPS = {"advmod", "obl", "npadvmod", "advcl", "prep", "agent", "mark", "relcl", "acl", "amod", "nmod"}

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

def analyze_sentence(sent):
    """Map dependency relations to a cautious school-grammar S/V/O/C/M approximation."""
    tokens = list(sent)
    root = sent.root
    roles = {token.i: "OTHER" for token in tokens}
    reasons = {}
    children = list(root.children)
    subjects = [t for t in children if t.dep_.lower() in SUBJECT_DEPS]
    direct_objects = [t for t in children if t.dep_.lower() in OBJECT_DEPS]
    gerund_objects = [t for t in children if t.dep_.lower() in {"xcomp", "ccomp"} and root.lemma_.lower() in {"like", "love", "enjoy", "hate", "prefer", "avoid", "finish", "practice", "mind", "consider"}]
    if not direct_objects and gerund_objects:
        direct_objects = gerund_objects
    indirect_objects = [t for t in children if t.dep_.lower() in INDIRECT_OBJECT_DEPS]
    complements = [t for t in children if t.dep_.lower() in COMPLEMENT_DEPS]
    clausal_objects = [t for t in children if t.dep_.lower() == "ccomp" and root.lemma_.lower() in {"say", "tell", "know", "think", "believe", "hope", "hear", "notice", "realize", "understand", "remember", "explain", "admit"}]
    if not direct_objects and clausal_objects:
        direct_objects = clausal_objects

    copulas = [t for t in children if t.dep_.lower() == "cop"]
    linking_lemmas = {"be", "become", "seem", "appear", "feel", "look", "sound", "taste", "smell", "remain", "stay", "get", "grow", "turn", "prove"}
    has_predicative_complement = any(t.dep_.lower() in {"attr", "acomp"} for t in children)
    copula_is_child = bool(copulas)
    linking_verb_root = root.lemma_.lower() in linking_lemmas and has_predicative_complement and not direct_objects
    is_copular = copula_is_child or linking_verb_root or (root.pos_ in {"ADJ", "NOUN", "PROPN"} and any(t.dep_.lower() in SUBJECT_DEPS for t in children))

    for token in subjects:
        roles[token.i] = "S"
        reasons[token.i] = "主語に対応する依存関係"
    if is_copular:
        if copula_is_child:
            roles[root.i] = "C"
            reasons[root.i] = "連結動詞の後に置かれる主格補語"
            for token in copulas:
                roles[token.i] = "V"
                reasons[token.i] = "連結動詞（be動詞など）"
        else:
            roles[root.i] = "V"
            reasons[root.i] = "主語と補語を結ぶ連結動詞"
            for token in children:
                if token.dep_.lower() in {"attr", "acomp"}:
                    roles[token.i] = "C"
                    reasons[token.i] = "主語の状態・性質を表す補語"
        pattern = "第2文型 (SVC)"
    else:
        roles[root.i] = "V"
        reasons[root.i] = "文の中心となる述語"
        for token in tokens:
            if token.head == root and token.dep_.lower() in {"aux", "auxpass", "neg"}:
                roles[token.i] = "V"
                reasons[token.i] = "助動詞・否定など述語の一部"
        for token in direct_objects:
            roles[token.i] = "O"
            reasons[token.i] = "動詞の直接目的語"
        for token in indirect_objects:
            roles[token.i] = "O"
            reasons[token.i] = "動詞の間接目的語"
        for token in complements:
            # An xcomp after a direct object often functions as object complement.
            if token.dep_.lower() == "xcomp" and direct_objects:
                roles[token.i] = "C"
                reasons[token.i] = "目的語の状態・動作を説明する補語候補"
            elif token.dep_.lower() in {"attr", "acomp", "oprd"}:
                roles[token.i] = "C"
                reasons[token.i] = "主語または目的語を説明する補語候補"

        if indirect_objects and direct_objects:
            pattern = "第4文型候補 (SVOO)"
        elif direct_objects and any(roles[t.i] == "C" for t in complements):
            pattern = "第5文型候補 (SVOC)"
        elif direct_objects:
            pattern = "第3文型候補 (SVO)"
        elif any(roles[t.i] == "C" for t in complements):
            pattern = "要確認（補語を含む構文候補）"
        else:
            pattern = "第1文型候補 (SV)"

    # Merge simple noun-phrase dependents into their head's S/O/C label.
    # Do NOT absorb relative clauses, prepositional phrases, or subordinate clauses.
    phrase_deps = {"det", "poss", "compound", "amod", "nummod", "quantmod", "predet", "neg"}
    for token in tokens:
        head_role = roles.get(token.head.i, "OTHER")
        if roles[token.i] == "OTHER" and token.dep_.lower() in phrase_deps and head_role in {"S", "O", "C"}:
            roles[token.i] = head_role
            reasons[token.i] = "名詞句・補語句の一部"

    for token in tokens:
        dep = token.dep_.lower()
        if roles[token.i] == "OTHER" and (dep in MODIFIER_DEPS or token.pos_ == "ADV"):
            roles[token.i] = "M"
            reasons[token.i] = "動詞・名詞などを修飾する語句候補"

    # Treat each embedded clause as one unit in the matrix sentence.
    # Analyze its internal S/V/O/C/M separately in collect_clauses().
    for head in find_subordinate_heads(sent):
        dependent_role = roles.get(head.i, "OTHER")
        if dependent_role not in {"S", "O", "C"}:
            dependent_role = "M" if head.dep_.lower() in {"relcl", "acl", "advcl"} else "OTHER"
        for token in head.subtree:
            if sent.start <= token.i < sent.end:
                roles[token.i] = dependent_role
                reasons[token.i] = "従属節全体（内部構造は下に表示）"

    # Preserve original order and merge adjacent tokens with the same role.
    parts = []
    prev_end = tokens[0].idx if tokens else 0
    for token in tokens:
        role = roles[token.i]
        value = token.text
        if parts and parts[-1]["role"] == role and token.pos_ != "PUNCT":
            parts[-1]["text"] += sent.doc.text[prev_end:token.idx] + value
            if reasons.get(token.i) and reasons.get(token.i) != parts[-1]["explanation"]:
                parts[-1]["explanation"] += "；" + reasons[token.i]
        else:
            parts.append({
                "text": value,
                "role": role,
                "explanation": reasons.get(token.i, f"依存関係: {token.dep_} / 品詞: {token.pos_}")
            })
        prev_end = token.idx + len(token.text)

    # A lightweight structural audit: patterns are candidates, not guaranteed labels.
    warning = None
    if root.lemma_.lower() == "be" and any(t.dep_.lower() == "expl" for t in children):
        pattern = "要確認（There is / There are の存在構文）"
        warning = "存在構文は学校文法上の文型分類に異なる扱いがあります。"
    elif not subjects:
        warning = "主語を通常の依存関係から特定できません。命令文・倒置・省略などの可能性があります。"
    elif is_copular and direct_objects:
        warning = "連結動詞構文と目的語候補が同時に検出されました。解析結果を確認してください。"
    elif root.pos_ not in {"VERB", "AUX"} and not is_copular:
        warning = "文の中心語が一般的な動詞ではありません。文型の判定は要確認です。"

    try:
        tree = sent._.parse_string
    except Exception:
        tree = ""
    dependencies = [
        f"{t.text} ← {t.head.text} ({t.dep_}, {t.pos_})"
        for t in tokens if t.dep_ != "ROOT"
    ]
    notes = [
        "これはspaCyの依存構造を学校文法のSVOCに対応付けた候補判定です。確定的な正解ではありません。",
        "依存関係: " + "; ".join(dependencies[:24]),
    ]
    if tree:
        notes.append("句構造木: " + tree)
    if warning:
        notes.append(warning)
    return {
        "original": sent.text,
        "pattern": pattern,
        "translation": "この無料解析エンジンは日本語訳を生成しません。",
        "parts": parts,
        "clauses": collect_clauses(sent),
        "modifierGraph": modifier_graph(sent),
        "explanation": "S=主語、V=述語、O=目的語、C=補語、M=修飾語。色分けは依存関係ラベルに基づく候補です。従属節の内部構造も下に表示します。",
        "notes": notes,
        "warning": warning,
    }

@app.get("/health")
def health():
    return {"ok": True, "engine": "spaCy + benepar", "version": "0.3.0"}

@app.post("/analyze")
async def analyze(text: str = Form(""), file: UploadFile | None = File(None)):
    extracted = text.strip()
    if file:
        data = await file.read()
        if len(data) > 8 * 1024 * 1024:
            raise HTTPException(413, "ファイルは8MB以下にしてください。")
        try:
            extracted += "\n" + extract_upload(file.filename or "upload", file.content_type or "", data)
        except Exception:
            raise HTTPException(400, "ファイルを読み取れませんでした。形式や画質を確認してください。")
    if not extracted.strip():
        raise HTTPException(400, "英文を読み取れませんでした。")
    doc = nlp(extracted[:12000])
    sentences = [analyze_sentence(sent) for sent in list(doc.sents)[:10]]
    warnings = ["無料の統語解析モデルによる候補判定です。学校文法のSVOCと依存文法は一対一に対応しません。"]
    if any(item["warning"] for item in sentences):
        warnings.append("一部の文に構造上の注意があります。各文の学習ポイントを確認してください。")
    return {
        "extractedText": extracted,
        "warnings": warnings,
        "sentences": [{k: v for k, v in item.items() if k != "warning"} for item in sentences]
    }
