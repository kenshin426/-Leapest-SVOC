"""Dependency-edge metadata for visual modifier relationships.

Token indexes are relative to the displayed sentence. These are candidate
relations, not guaranteed school-grammar annotations.
"""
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
}
MAX_EDGES = 30
MAX_TOKENS = 70


def modifier_graph(sent):
    tokens = list(sent)
    nodes = [{"id": i, "text": t.text, "start": t.idx - sent.start_char, "end": t.idx - sent.start_char + len(t.text)}
             for i, t in enumerate(tokens[:MAX_TOKENS])]
    edges = []
    for token in tokens[:MAX_TOKENS]:
        dep = token.dep_.lower()
        if dep not in MODIFIER_DEPS or token.head.i == token.i:
            continue
        source = token.i - sent.start
        target = token.head.i - sent.start
        if not (0 <= source < len(nodes) and 0 <= target < len(nodes)):
            continue
        edges.append({
            "from": source, "to": target, "label": MODIFIER_DEPS[dep],
            "dependency": dep
        })
        if len(edges) >= MAX_EDGES:
            break
    return {"tokens": nodes, "edges": edges, "truncated": len(tokens) > MAX_TOKENS}
