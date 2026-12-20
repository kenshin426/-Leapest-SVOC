"""
Dependency-edge metadata for visual modifier relationships.
"""

from clause_analysis import (
    adjectival_infinitive_antecedent,
    is_purpose_infinitive,
    clause_attachment_head,
)

MAX_TOKENS = 70
MAX_EDGES = 30

MODIFIER_DEPS = {
    "amod": "形容詞 → 名詞",
    "advmod": "副詞 → 修飾先",
    "npadvmod": "副詞的名詞句 → 修飾先",
    "compound": "複合名詞 → 中心語",
    "poss": "所有・限定 → 名詞",
    "relcl": "関係詞節 → 先行詞",
    "acl": "節・分詞句 → 名詞",
    "advcl": "副詞節 → 主節の述語",
    "prep": "前置詞句 → 修飾先",
    "nmod": "名詞修飾 → 名詞",
    "appos": "同格 → 名詞",
    "pobj": "前置詞の目的語 → 前置詞",
    "pcomp": "前置詞の補語 → 前置詞",
    "agent": "動作主 → 受動態の動詞",
}


def modifier_graph(sent):
    tokens = list(sent)

    nodes = [
        {
            "id": i,
            "text": t.text,
            "start": t.idx - sent.start_char,
            "end": t.idx - sent.start_char + len(t.text),
        }
        for i, t in enumerate(tokens[:MAX_TOKENS])
    ]

    edges = []

    for token in tokens[:MAX_TOKENS]:
        dep = token.dep_.lower()

        if dep not in MODIFIER_DEPS:
            continue

        if dep in {"pobj", "pcomp"}:
            continue

        if token.head.i == token.i:
            continue

        target = token.head
        label = MODIFIER_DEPS[dep]

        # Infinitive classification
        if dep in {"advcl", "acl", "relcl"}:
            antecedent = adjectival_infinitive_antecedent(token)

            if antecedent is not None:
                target = antecedent
                label = "形容詞的用法の不定詞 → 修飾先"

            elif is_purpose_infinitive(token):
                target = clause_attachment_head(token)
                label = "副詞的用法の不定詞（目的） → 動詞"

            elif (
                dep in {"acl", "relcl"}
                and token.pos_ == "VERB"
                and any(c.tag_ == "TO" for c in token.children)
            ):
                label = "形容詞的用法の不定詞 → 修飾先"

        source = token.i - sent.start
        target_id = target.i - sent.start

        if not (
            0 <= source < len(nodes)
            and 0 <= target_id < len(nodes)
        ):
            continue

        edges.append({
            "from": source,
            "to": target_id,
            "label": label,
            "dependency": dep,
        })

    for token in tokens[:MAX_TOKENS]:
        dep = token.dep_.lower()

        if dep not in {"pobj", "pcomp"}:
            continue

        source = token.i - sent.start
        target_id = token.head.i - sent.start

        if not (
            0 <= source < len(nodes)
            and 0 <= target_id < len(nodes)
        ):
            continue

        edges.append({
            "from": source,
            "to": target_id,
            "label": MODIFIER_DEPS[dep],
            "dependency": dep,
        })

    truncated = (
        len(tokens) > MAX_TOKENS
        or len(edges) > MAX_EDGES
    )

    return {
        "tokens": nodes,
        "edges": edges[:MAX_EDGES],
        "truncated": truncated,
    }