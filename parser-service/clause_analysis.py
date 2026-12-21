"""Conservative subordinate clause extraction for school-grammar SVOC practice.

Uses spaCy dependency relations, not a generative model.
Reported patterns are candidates and can be wrong when the parser is wrong.
"""

from __future__ import annotations

CLAUSE_LABELS = {
    "relcl": ("形容詞節（関係詞節）", "先行詞を修飾する節"),
    "acl": ("形容詞的な節", "名詞を修飾する節・分詞構文の可能性"),
    "ccomp": ("名詞節（内容節）", "動詞や形容詞の内容を表す節"),
    "csubj": ("名詞節（主語）", "主語の役割をする節"),
    "csubjpass": ("名詞節（主語）", "主語の役割をする節"),
    "advcl": ("副詞節", "主節に時・条件・理由などを付け加える節"),
}
# 'xcomp' is intentionally omitted here: infinitives/gerunds need more rules
# to distinguish object complements, nominalized phrases and control verbs.
SUBJECT_DEPS = {"nsubj", "nsubjpass", "csubj", "csubjpass"}
OBJECT_DEPS = {"dobj", "obj", "iobj", "dative"}
COMPLEMENT_DEPS = {"attr", "acomp", "oprd"}
PHRASE_DEPS = {"det", "poss", "compound", "amod", "nummod", "quantmod", "predet"}


def find_subordinate_heads(sent, include_infinitives=False):
    """Return clause heads within the sentence, sorted by position."""
    return [
        tok for tok in sent
        if (tok.dep_.lower() in CLAUSE_LABELS or (include_infinitives and is_to_infinitive(tok))) and tok.head.i != tok.i
    ]


INFINITIVE_RULE_VERSION = "3.1"

EMOTION_ADJECTIVES = {
    "glad", "happy", "sad", "sorry", "pleased",
    "delighted", "surprised", "shocked", "relieved",
    "disappointed", "excited", "grateful", "proud"
}

TOUGH_ADJECTIVES = {
    "easy", "hard", "difficult", "impossible",
    "pleasant", "unpleasant", "comfortable",
    "dangerous", "safe", "convenient"
}

CONTROL_VERBS = {
    "hope", "decide", "want", "agree", "plan",
    "promise", "refuse", "choose", "learn",
    "manage", "intend", "pretend", "wish",
    "expect", "attempt", "try", "offer", "fail", "need", "continue"
}

OBJECT_CONTROL_VERBS = {
    "want", "ask", "tell", "allow", "force",
    "persuade", "encourage", "expect", "order",
    "invite", "remind", "enable", "require",
    "advise", "teach", "believe"
}


def is_to_infinitive(head):
    return (
        head.pos_ in {"VERB", "AUX"}
        and any(
            child.tag_ == "TO" and child.lower_ == "to"
            for child in head.children
        )
    )


def infinitive_kind(head, matrix_roles=None, special=None):
    if not is_to_infinitive(head):
        return None

    parent = head.head
    dep = head.dep_.lower()
    lemma = parent.lemma_.lower()
    roles = matrix_roles or {}
    role = roles.get(head.i)

    for item in special or []:
        if head.i - head.sent.start in item.get("actualTokens", []):
            if item["kind"] == "formalSubject":
                return "true_subject"
            if item["kind"] == "formalObject":
                return "true_object"

    if dep in {"csubj", "csubjpass"}:
        return "nominal_subject"

    if (
        dep in {"relcl", "acl", "advcl"}
        and parent.pos_ in {"NOUN", "PROPN", "PRON"}
    ):
        return "adjectival"

    if (
        parent.pos_ == "ADJ"
        or (
            parent.dep_ == "acomp"
            and parent.tag_ in {"VBN", "VBG"}
        )
    ):
        degree = {t.lower_ for t in parent.children}

        if "too" in degree or "enough" in degree:
            return "degree"

        if (
            lemma in EMOTION_ADJECTIVES
            or parent.lower_ in EMOTION_ADJECTIVES
        ):
            return "emotion"

        if lemma in TOUGH_ADJECTIVES:
            return "limitation"

        return "adverbial_uncertain"

    if dep in {"advcl", "xcomp"}:
        child_words = {t.lower_ for t in head.children}
        parent_words = {t.lower_ for t in parent.children}

        if (
            lemma in {"wake", "awake"}
            and head.lemma_.lower() in {"find", "discover", "realize"}
        ):
            return "result"

        if (
            lemma == "live"
            and head.lemma_.lower() == "be"
            and any(
                t.pos_ == "NUM" or t.like_num
                for t in head.subtree
            )
        ):
            return "result"

        if (
            dep == "advcl"
            and "only" in child_words
            and any(
                t.text == ","
                and parent.i < t.i < head.i
                for t in head.sent
            )
        ):
            return "result"

    if dep in {"xcomp", "ccomp", "oprd"}:
        embedded_subject = any(
            t.dep_ in SUBJECT_DEPS for t in head.children
        )

        matrix_object = any(
            t.dep_ in OBJECT_DEPS and t != head
            for t in parent.children
        )

        if lemma in OBJECT_CONTROL_VERBS and (
            embedded_subject or matrix_object
        ):
            return "object_complement"

        if lemma == "stop" and dep == "xcomp":
            return "purpose"

        if role == "O":
            return "nominal_object"

        if role == "C" and lemma == "be":
            return "nominal_complement"

        if lemma == "be":
            return "nominal_complement"

        if lemma in CONTROL_VERBS:
            return "nominal_object"

        return "complement_uncertain"

    if dep == "advcl":
        particles = {t.lower_ for t in parent.children}

        if lemma == "grow" and "up" in particles:
            return "result"

        if lemma in {"live", "awake", "wake"}:
            return "result_candidate"

        if any(t.lower_ == "only" for t in head.children):
            return "result_candidate"

        if parent.pos_ in {"VERB", "AUX"}:
            return "purpose"

    return "uncertain"


def adjectival_infinitive_antecedent(head):
    if infinitive_kind(head) == "adjectival":
        return head.head
    return None


def is_purpose_infinitive(head):
    return infinitive_kind(head) == "purpose"


def clause_attachment_head(head):
    return head.head


def clause_label(head, matrix_roles=None, special=None):
    kind = infinitive_kind(head, matrix_roles, special)

    if kind is not None:
        return INFINITIVE_LABELS[kind]

    return CLAUSE_LABELS.get(
        head.dep_.lower(),
        ("Clause candidate", "Uncertain clause")
    )


INFINITIVE_LABELS = {'nominal_subject': ('\u540d\u8a5e\u7684\u7528\u6cd5\u306e\u4e0d\u5b9a\u8a5e\uff08\u4e3b\u8a9e\uff09', '\u4e3b\u8a9e\u3068\u3057\u3066\u50cd\u304f'), 'nominal_object': ('\u540d\u8a5e\u7684\u7528\u6cd5\u306e\u4e0d\u5b9a\u8a5e\uff08\u76ee\u7684\u8a9e\uff09', '\u76ee\u7684\u8a9e\u3068\u3057\u3066\u50cd\u304f'), 'nominal_complement': ('\u540d\u8a5e\u7684\u7528\u6cd5\u306e\u4e0d\u5b9a\u8a5e\uff08\u88dc\u8a9e\uff09', '\u4e3b\u683c\u88dc\u8a9e\u3068\u3057\u3066\u50cd\u304f'), 'adjectival': ('\u5f62\u5bb9\u8a5e\u7684\u7528\u6cd5\u306e\u4e0d\u5b9a\u8a5e', '\u540d\u8a5e\u3084\u4ee3\u540d\u8a5e\u3092\u4fee\u98fe\u3059\u308b'), 'purpose': ('\u526f\u8a5e\u7684\u7528\u6cd5\u306e\u4e0d\u5b9a\u8a5e\uff08\u76ee\u7684\uff09', '\u52d5\u4f5c\u306e\u76ee\u7684\u3092\u8868\u3059\u5019\u88dc'), 'result': ('\u526f\u8a5e\u7684\u7528\u6cd5\u306e\u4e0d\u5b9a\u8a5e\uff08\u7d50\u679c\uff09', '\u52d5\u4f5c\u306e\u7d50\u679c\u3092\u8868\u3059'), 'result_candidate': ('\u526f\u8a5e\u7684\u7528\u6cd5\u306e\u4e0d\u5b9a\u8a5e\uff08\u7d50\u679c\u5019\u88dc\uff09', '\u7d50\u679c\u3092\u8868\u3059\u53ef\u80fd\u6027'), 'emotion': ('\u526f\u8a5e\u7684\u7528\u6cd5\u306e\u4e0d\u5b9a\u8a5e\uff08\u611f\u60c5\u306e\u539f\u56e0\uff09', '\u611f\u60c5\u304c\u751f\u3058\u305f\u7406\u7531\u3092\u8868\u3059'), 'limitation': ('\u526f\u8a5e\u7684\u7528\u6cd5\u306e\u4e0d\u5b9a\u8a5e\uff08\u5f62\u5bb9\u8a5e\u306e\u9650\u5b9a\uff09', '\u5f62\u5bb9\u8a5e\u306e\u610f\u5473\u3092\u9650\u5b9a\u3059\u308b'), 'degree': ('\u526f\u8a5e\u7684\u7528\u6cd5\u306e\u4e0d\u5b9a\u8a5e\uff08\u7a0b\u5ea6\uff09', 'too / enough'), 'object_complement': ('\u76ee\u7684\u683c\u88dc\u8a9e\u3068\u306a\u308b\u4e0d\u5b9a\u8a5e', '\u76ee\u7684\u8a9e\u306e\u52d5\u4f5c\u3084\u72b6\u614b\u3092\u8868\u3059'), 'true_subject': ('\u540d\u8a5e\u7684\u7528\u6cd5\u306e\u4e0d\u5b9a\u8a5e\uff08\u771f\u4e3b\u8a9e\uff09', '\u5f62\u5f0f\u4e3b\u8a9eit\u306b\u5bfe\u5fdc\u3059\u308b'), 'true_object': ('\u540d\u8a5e\u7684\u7528\u6cd5\u306e\u4e0d\u5b9a\u8a5e\uff08\u771f\u76ee\u7684\u8a9e\uff09', '\u5f62\u5f0f\u76ee\u7684\u8a9eit\u306b\u5bfe\u5fdc\u3059\u308b'), 'adverbial_uncertain': ('\u526f\u8a5e\u7684\u7528\u6cd5\u306e\u4e0d\u5b9a\u8a5e\uff08\u8a73\u7d30\u8981\u78ba\u8a8d\uff09', '\u7528\u6cd5\u306e\u78ba\u8a8d\u304c\u5fc5\u8981'), 'complement_uncertain': ('\u88dc\u90e8\u3068\u306a\u308b\u4e0d\u5b9a\u8a5e\uff08\u8981\u78ba\u8a8d\uff09', '\u7528\u6cd5\u306e\u78ba\u8a8d\u304c\u5fc5\u8981'), 'uncertain': ('\u4e0d\u5b9a\u8a5e\uff08\u7528\u6cd5\u8981\u78ba\u8a8d\uff09', '\u7528\u6cd5\u306e\u78ba\u8a8d\u304c\u5fc5\u8981')}

def _constituent_role(token, root):
    dep = token.dep_.lower()
    if token.i == root.i:
        return "V"
    if dep in SUBJECT_DEPS:
        return "S"
    if dep in OBJECT_DEPS:
        return "O"
    if dep in COMPLEMENT_DEPS:
        return "C"
    if dep in {"aux", "auxpass", "neg", "prt", "cop"}:
        return "V"
    if dep in {
        "advmod", "npadvmod", "prep",
        "advcl", "obl", "agent", "mark",
        "relcl", "pobj"
}:
        return "M"
    return "OTHER"
    


def analyze_clause(head, sentence, matrix_roles=None, special=None):
    """Expose a clause's own token roles without confusing them with matrix roles."""
    candidates = [tok for tok in head.subtree if sentence.start <= tok.i < sentence.end]
    if not candidates:
        return None
    ids = {tok.i for tok in candidates}
    # A non-contiguous subtree would misrepresent the original text.
    start, end = min(ids), max(ids) + 1
    if len(ids) != end - start:
        return None
    tokens = list(sentence.doc[start:end])
    roles = {tok.i: _constituent_role(tok, head) for tok in tokens}
    children = [tok for tok in head.children if tok.i in ids]
    has_subject = any(tok.dep_.lower() in SUBJECT_DEPS for tok in children)
    # Assign embedded arguments relative to this clause, not the sentence root.
    local_clause_roles = {}
    for tok in children:
        if tok.dep_ in {"csubj", "csubjpass"}:
            local_clause_roles[tok.i] = "S"
        elif tok.dep_ == "ccomp":
            local_clause_roles[tok.i] = "C" if head.lemma_.lower() == "be" else "O"
    has_object = any(tok.dep_.lower() in OBJECT_DEPS for tok in children) or "O" in local_clause_roles.values()
    has_complement = any(tok.dep_.lower() in COMPLEMENT_DEPS for tok in children) or "C" in local_clause_roles.values()
    if head.pos_ in {"ADJ", "NOUN"}:
        # spaCy can treat adjective/noun as clause head in some constructions.
        roles[head.i] = "C"
    for tok in children:
        if tok.dep_.lower() == "cop":
            roles[tok.i] = "V"
    for tok in children:
        if tok.dep_ == "mark":
            roles[tok.i] = "OTHER"
    for tok in tokens:
        if tok.dep_.lower() in PHRASE_DEPS and roles.get(tok.head.i) in {"S", "O", "C", "M"}:
            roles[tok.i] = roles[tok.head.i]
    # Only outermost embedded clauses affect this level.
    embedded = [t for t in tokens if t != head and t.dep_ in CLAUSE_LABELS]
    embedded_ids = {t.i for t in embedded}
    for tok in embedded:
        if any(a.i in embedded_ids for a in tok.ancestors if a != head and a.i in ids):
            continue
        role = local_clause_roles.get(tok.i, "M")
        for descendant in tok.subtree:
            if descendant.i in ids and descendant.pos_ != "PUNCT":
                roles[descendant.i] = role
    # Clause markers belong to the connector layer, never to S/O/C/M.
    for tok in tokens:
        if tok.dep_ == "mark":
            roles[tok.i] = "OTHER"
    parts = []
    last_end = tokens[0].idx
    for tok in tokens:
        role = roles[tok.i]
        if parts and parts[-1]["role"] == role and tok.pos_ != "PUNCT":
            parts[-1]["text"] += sentence.doc.text[last_end:tok.idx] + tok.text
        else:
            parts.append({
                "text": tok.text, "role": role,
                "explanation": f"節内の依存関係: {tok.dep_}（{tok.head.text} に係る）",
            })
        last_end = tok.idx + len(tok.text)

    if not has_subject:
        pattern = "要確認（主語の省略・不定詞・分詞など）"
    elif has_object and has_complement:
        pattern = "第5文型候補 (SVOC)"
    elif has_object:
        pattern = "第3文型候補 (SVO)"
    elif has_complement or roles[head.i] == "C":
        pattern = "第2文型候補 (SVC)"
    else:
        pattern = "第1文型候補 (SV)"

    label, description = clause_label(head, matrix_roles, special)
    target = clause_attachment_head(head).text
    explanation = f"{description}。主節側の係り先候補: {target}。"
    if head.dep_.lower() == "relcl" and not is_to_infinitive(head):
        explanation += " 関係詞が省略されている場合、節内に目的語の空所がある可能性があります。"
    explanation += " 文型は自動判定の候補です。"
    return {
        "connectors": [{"text": t.text, "tokenIndex": t.i - sentence.start} for t in children if t.dep_ == "mark"],
        "title": label,
        "sentence": sentence.doc[start:end].text,
        "pattern": pattern,
        "parts": parts,
        "explanation": explanation,
    }


def collect_clauses(sent, matrix_roles=None, special=None):
    result = []
    for head in find_subordinate_heads(sent, include_infinitives=True):
        clause = analyze_clause(head, sent, matrix_roles, special)
        if clause is not None:
            result.append(clause)
    return result


def collect_hierarchy(sent, matrix_parts, matrix_pattern, matrix_roles=None, special=None):
    """Build a dependency-based tree; preserve the existing flat API.
    Token indices are sentence-relative. Internal roles remain candidates.
    """
    root = sent.root
    heads = [root] + [t for t in find_subordinate_heads(sent, include_infinitives=True) if t != root]
    head_ids = {t.i for t in heads}
    nodes = {}
    for head in heads:
        ids = [t.i - sent.start for t in head.subtree if sent.start <= t.i < sent.end]
        if head == root:
            data = {"title": "主節", "sentence": sent.text, "pattern": matrix_pattern, "parts": matrix_parts}
        else:
            data = analyze_clause(head, sent, matrix_roles, special)
            if data is None:
                data = {
                        "title": clause_label(head, matrix_roles, special)[0],
                        "sentence": " ".join(sent.doc[i + sent.start].text for i in ids),
                        "pattern": "要確認（非連続の節）",
                        "parts": []
                }
        nodes[head.i] = {**data, "id": head.i - sent.start, "tokenIndices": ids,
                         "attachmentToken": (
                            None if head == root
                            else clause_attachment_head(head).i - sent.start
                        ),
                         "relation": head.dep_, "children": []}
    for head in heads[1:]:
        parent = head.head
        visited = {head.i}
        while parent.i not in head_ids and parent.i not in visited:
            visited.add(parent.i)
            parent = parent.head
        parent_id = parent.i if parent.i in nodes and parent != head else root.i
        nodes[parent_id]["children"].append(nodes[head.i])
    return nodes[root.i]
