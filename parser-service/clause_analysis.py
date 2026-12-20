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


def find_subordinate_heads(sent):
    """Return clause heads within the sentence, sorted by position."""
    return [
        tok for tok in sent
        if tok.dep_.lower() in CLAUSE_LABELS and tok.head.i != tok.i
    ]

INFINITIVE_RULE_VERSION = "2.0"


def is_to_infinitive(head):
    return (
        head.pos_ in {"VERB", "AUX"}
        and any(
            child.tag_ == "TO"
            and child.lower_ == "to"
            for child in head.children
        )
    )


def adjectival_infinitive_antecedent(head):
    if (
        is_to_infinitive(head)
        and head.dep_.lower() in {"relcl", "acl"}
        and head.head.pos_ in {"NOUN", "PROPN", "PRON"}
    ):
        return head.head

    return None


def is_purpose_infinitive(head):
    return (
        is_to_infinitive(head)
        and head.dep_.lower() == "advcl"
        and head.head.pos_ in {"VERB", "AUX"}
    )


def clause_attachment_head(head):
    return head.head


def clause_label(head):
    if adjectival_infinitive_antecedent(head) is not None:
        return (
            "\u5f62\u5bb9\u8a5e\u7684\u7528\u6cd5\u306e\u4e0d\u5b9a\u8a5e",
            "\u540d\u8a5e\u3084\u4ee3\u540d\u8a5e\u3092\u4fee\u98fe\u3059\u308b\u4e0d\u5b9a\u8a5e"
        )

    if is_purpose_infinitive(head):
        return (
            "\u526f\u8a5e\u7684\u7528\u6cd5\u306e\u4e0d\u5b9a\u8a5e\uff08\u76ee\u7684\uff09",
            "\u52d5\u4f5c\u306e\u76ee\u7684\u3092\u8868\u3059\u4e0d\u5b9a\u8a5e\u306e\u5019\u88dc"
        )

    return CLAUSE_LABELS[head.dep_.lower()]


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
    


def analyze_clause(head, sentence):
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

    label, description = clause_label(head)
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


def collect_clauses(sent):
    result = []
    for head in find_subordinate_heads(sent):
        clause = analyze_clause(head, sent)
        if clause is not None:
            result.append(clause)
    return result


def collect_hierarchy(sent, matrix_parts, matrix_pattern):
    """Build a dependency-based tree; preserve the existing flat API.
    Token indices are sentence-relative. Internal roles remain candidates.
    """
    root = sent.root
    heads = [root] + [t for t in find_subordinate_heads(sent) if t != root]
    head_ids = {t.i for t in heads}
    nodes = {}
    for head in heads:
        ids = [t.i - sent.start for t in head.subtree if sent.start <= t.i < sent.end]
        if head == root:
            data = {"title": "主節", "sentence": sent.text, "pattern": matrix_pattern, "parts": matrix_parts}
        else:
            data = analyze_clause(head, sent)
            if data is None:
                data = {
                        "title": clause_label(head)[0],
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
