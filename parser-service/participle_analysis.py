
PARTICIPLE_RULE_VERSION = "4.2.1b"

SUBJECT_DEPS = {"nsubj", "nsubjpass", "csubj", "csubjpass"}

IDIOMS = {
    ("generally", "speaking"),
    ("strictly", "speaking"),
    ("frankly", "speaking"),
    ("broadly", "speaking"),
    ("judging", "from"),
    ("speaking", "of"),
    ("considering", "that"),
}

OBJECT_COMPLEMENT_VERBS = {
    "see", "hear", "watch", "notice", "feel",
    "find", "keep", "leave", "have", "get",
    "want", "catch", "observe"
}

SUBJECT_COMPLEMENT_VERBS = {
    "remain", "stand", "sit", "lie", "seem",
    "look", "become", "stay"
}

ADJECTIVAL_PARTICIPLES = {
    "broken", "injured", "tired", "interested",
    "surprised", "excited", "worried", "closed",
    "lost", "exhausted", "confused", "disappointed",
    "fallen", "retired", "married", "satisfied",
    "damaged", "frightened", "bored"
}


SUBJECT_COMPLEMENT_FORMS = {
    "remain", "remains", "remained",
    "stand", "stands", "stood",
    "sit", "sits", "sat",
    "lie", "lies", "lay", "lain",
    "stay", "stays", "stayed",
    "seem", "seems", "seemed",
    "look", "looks", "looked",
    "become", "becomes", "became"
}

PARTICIPLE_CONJUNCTIONS = {
    "when", "while", "if", "unless",
    "though", "although", "once",
    "whenever", "wherever"
}


def recovered_subject_complement(head):
    if head.dep_ != "ROOT":
        return None

    if head.tag_ not in {"VBG", "VBN"}:
        return None

    for child in head.children:
        if child.dep_ != "aux":
            continue

        if child.i >= head.i:
            continue

        if child.tag_ not in {"VBD", "VBP", "VBZ"}:
            continue

        if (
            child.lemma_.lower() not in SUBJECT_COMPLEMENT_VERBS
            and child.lower_ not in SUBJECT_COMPLEMENT_FORMS
        ):
            continue

        if any(
            t.dep_ in SUBJECT_DEPS
            for t in child.children
        ) or any(
            t.dep_ in SUBJECT_DEPS
            for t in head.children
        ):
            return child

    return None


def span_tokens(head):
    return [
        t for t in head.subtree
        if t.pos_ != "PUNCT"
    ]


def is_candidate(head):
    if head.tag_ in {"VBG", "VBN"}:
        return True

    return (
        head.pos_ == "ADJ"
        and head.lower_ in ADJECTIVAL_PARTICIPLES
    )


def classify(head, gerund_heads):
    if head.i in gerund_heads:
        return None

    if not is_candidate(head):
        return None

    dep = head.dep_
    parent = head.head
    lemma = parent.lemma_.lower()

    if dep in {"aux", "auxpass"}:
        return None

    if recovered_subject_complement(head) is not None:
        return "subject_complement"

    tokens = span_tokens(head)
    words = {t.lower_ for t in tokens}

    subjects = [
        t for t in head.children
        if t.dep_ in SUBJECT_DEPS
    ]

    if dep in {"pcomp", "pobj"}:
        if parent.lower_ == "with" and subjects:
            return "with_construction"
        return None

    if dep == "amod" and parent.pos_ in {"NOUN", "PROPN"}:
        return "prenominal_modifier"

    if dep in {"acl", "relcl"}:
        if any(
            t.tag_ in {"VBD", "VBP", "VBZ", "MD"}
            for t in head.children
            if t.dep_ in {"aux", "auxpass"}
        ):
            return None

        if dep == "acl":
            return "postnominal_modifier"

        return None

    if dep in {"xcomp", "ccomp", "oprd"}:
        if lemma in OBJECT_COMPLEMENT_VERBS:
            has_object = bool(subjects) or any(
                t.dep_ in {"dobj", "obj"}
                for t in parent.children
                if t.i != head.i
            )
            if has_object:
                return "object_complement"

        if lemma in SUBJECT_COMPLEMENT_VERBS:
            return "subject_complement"

    if dep == "acomp":
        if lemma in SUBJECT_COMPLEMENT_VERBS:
            return "subject_complement"

    if dep == "advcl":
        if any(
            t.tag_ in {"VBD", "VBP", "VBZ", "MD"}
            for t in head.children
            if t.dep_ in {"aux", "auxpass"}
        ):
            return None

        for first, second in IDIOMS:
            if first in words and second in words:
                return "idiomatic_participle"

        if subjects or any(
            t.dep_ == "expl" for t in head.children
        ):
            return "absolute_construction"

        if any(
            t.dep_ == "mark"
            or (
                t.lower_ in PARTICIPLE_CONJUNCTIONS
                and t.pos_ == "SCONJ"
                and t.dep_ == "advmod"
            )
            for t in head.children
        ):
            return "conjunction_participle"

        return "participial_clause"

    return None


def analyze_participles(sent, gerunds=None):
    gerunds = gerunds or []

    gerund_heads = {
        sent.start + g["headToken"]
        for g in gerunds
        if "headToken" in g
    }

    results = []

    for head in sent:
        kind = classify(head, gerund_heads)

        if kind is None:
            continue

        tokens = span_tokens(head)

        if not tokens:
            continue

        if kind == "with_construction":
            tokens = span_tokens(head.head)

        recovered = recovered_subject_complement(head)

        if recovered is not None:
            excluded = {t.i for t in recovered.subtree}

            for child in head.children:
                if child.dep_ in SUBJECT_DEPS:
                    excluded.update(t.i for t in child.subtree)

            tokens = [
                t for t in tokens
                if t.i not in excluded
            ]

        if not tokens:
            continue

        if head.tag_ == "VBG":
            form = "present"
        elif head.tag_ == "VBN":
            form = "past"
        else:
            form = "past_candidate"

        if any(
            t.lower_ == "having"
            and t.dep_ == "aux"
            for t in head.children
        ):
            form = "perfect"

        certainty = (
            "candidate"
            if head.pos_ == "ADJ" or recovered is not None
            else "high"
        )

        results.append({
            "text": head.doc[tokens[0].i:tokens[-1].i+1].text,
            "head": head.text,
            "headToken": head.i - sent.start,
            "tokenIndices": [
                t.i - sent.start for t in tokens
            ],
            "form": form,
            "kind": kind,
            "dependency": head.dep_,
            "certainty": certainty,
        })

    return results
