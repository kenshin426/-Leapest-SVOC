
PARTICIPLE_RULE_VERSION = "4.2.3d"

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



NP_DEPS = {
    "det", "poss", "compound", "amod",
    "nummod", "quantmod", "predet",
    "case", "conj", "cc"
}


def unique_subject(head):
    candidates = [
        t for t in head.children
        if t.dep_ in SUBJECT_DEPS
    ]
    return candidates[0] if len(candidates) == 1 else None


def token_text(tokens):
    return "".join(
        t.text + (
            t.whitespace_
            if i + 1 < len(tokens) and tokens[i+1].i == t.i+1
            else " " if i+1 < len(tokens) else ""
        )
        for i, t in enumerate(tokens)
    )


def reference(token, kind, certainty, exclude=None, nominal=True):
    if token is None:
        return {
            "text": None,
            "type": kind,
            "certainty": "unknown",
            "tokenIndices": []
        }

    selected = {token.i}
    queue = [token]

    while nominal and queue:
        current = queue.pop()

        for child in current.children:
            if (
                child.dep_ in NP_DEPS
                and child.i not in selected
                and child.i != exclude
            ):
                selected.add(child.i)
                queue.append(child)

    tokens = [
        token.doc[i]
        for i in sorted(selected)
    ]

    return {
        "text": token_text(tokens),
        "type": kind,
        "certainty": certainty,
        "tokenIndices": [
            t.i - token.sent.start
            for t in tokens
        ]
    }



def recovered_absolute_subject(head):
    if head.dep_ != "advcl":
        return None

    if head.tag_ != "VBG":
        return None

    if head.lemma_.lower() != "permit":
        return None

    if unique_subject(head) is not None:
        return None

    candidates = [
        t for t in head.children
        if t.dep_ == "npadvmod"
        and t.pos_ == "NOUN"
        and t.lower_ in {"weather", "time"}
        and t.i == head.i - 1
        and t.i == head.sent.start
    ]

    if len(candidates) != 1:
        return None

    if head.i + 1 >= head.sent.end:
        return None

    if head.doc[head.i + 1].text != ",":
        return None

    return candidates[0]


def existential_subject(head):
    if head.lemma_.lower() != "be":
        return None

    if not any(
        t.dep_ == "expl"
        for t in head.children
    ):
        return None

    candidates = [
        t for t in head.children
        if t.dep_ in {"attr", "nsubj", "nsubjpass"}
        and t.pos_ in {"NOUN", "PROPN", "PRON"}
        and t.i > head.i
    ]

    return candidates[0] if len(candidates) == 1 else None


def participle_semantics(head, kind, recovered):
    parent = head.head
    subject = None
    certainty = "high"
    target = None
    role = "M"
    scope = "clause"
    subject_type = "unknown"

    if kind in {
        "prenominal_modifier",
        "postnominal_modifier"
    }:
        subject = parent
        subject_type = "modified_noun"
        scope = "noun_phrase"
        target = reference(
            parent, "noun", "high", head.i
        )

    elif kind == "object_complement":
        role = "C"
        subject = unique_subject(head)

        if subject is None:
            objects = [
                t for t in parent.children
                if t.dep_ in {"dobj", "obj"}
                and t.i < head.i
            ]

            subject = (
                objects[0]
                if len(objects) == 1
                else None
            )
            certainty = "candidate"

        subject_type = "matrix_object"
        target = reference(
            subject, "object", certainty, head.i
        )

    elif kind == "subject_complement":
        role = "C"

        subject = unique_subject(
            recovered if recovered is not None else parent
        )

        if subject is None and recovered is not None:
            subject = unique_subject(head)

        certainty = (
            "candidate"
            if recovered is not None
            else "high"
        )

        subject_type = "matrix_subject"
        target = reference(
            subject, "subject", certainty, head.i
        )

    elif kind == "idiomatic_participle":
        subject_type = "generic_speaker"

        target = reference(
            parent, "clause", "candidate",
            nominal=False
        )

    elif kind in {
        "absolute_construction",
        "with_construction"
    }:
        subject = unique_subject(head)
        subject_type = "explicit_subject"

        if subject is None and any(
            t.dep_ == "expl"
            for t in head.children
        ):
            subject_type = "existential"
            subject = existential_subject(head)
            certainty = "candidate"

        target = reference(
            parent.head
            if kind == "with_construction"
            else parent,
            "clause",
            "high",
            nominal=False
        )

    else:
        subject = unique_subject(parent)
        subject_type = "context_subject"
        certainty = "candidate"

        if subject is not None and (
            subject.dep_ == "expl"
            or subject.lower_ == "it"
        ):
            subject = None

        target = reference(
            parent, "clause", "candidate",
            nominal=False
        )

    return {
        "grammaticalRole": role,
        "roleScope": scope,
        "semanticSubject": reference(
            subject, subject_type, certainty, head.i
        ),
        "modifierTarget": target
    }



INTRANSITIVE_PAST_PARTICIPLES = {
    "fallen": "theme",
    "risen": "theme",
    "arrived": "theme",
    "departed": "theme",
    "vanished": "theme",
    "escaped": "theme",
    "expired": "theme",
    "elapsed": "theme",
    "retired": "unknown",
    "died": "theme"
}


def participle_voice(head, predicate, recovered=None):
    auxiliaries = [
        t for t in head.children
        if t.dep_ in {"aux", "auxpass"}
        and (
            recovered is None
            or t.i != recovered.i
        )
    ]

    passive_aux = any(
        t.dep_ == "auxpass"
        for t in auxiliaries
    )

    passive_be = (
        head.tag_ == "VBN"
        and any(
            t.lemma_.lower() in {"be", "get"}
            for t in auxiliaries
        )
    )

    perfect_aux = any(
        t.dep_ == "aux"
        and t.tag_ == "VBG"
        and (
            t.lemma_.lower() == "have"
            or t.lower_ == "having"
        )
        for t in auxiliaries
    )

    by_agent = any(
        t.lower_ == "by"
        and t.dep_ == "agent"
        for t in head.children
    )

    voice = "unknown"
    certainty = "unknown"
    evidence = "insufficient_evidence"
    subject_role = "unknown"

    if passive_aux or passive_be:
        voice = "passive"
        certainty = "high"
        evidence = "passive_auxiliary"
        subject_role = "patient"

    elif by_agent and head.tag_ == "VBN":
        voice = "passive"
        certainty = "high"
        evidence = "by_agent"
        subject_role = "patient"

    elif perfect_aux:
        voice = "active"
        certainty = "high"
        evidence = "perfect_auxiliary"

    elif head.lower_ in INTRANSITIVE_PAST_PARTICIPLES:
        voice = "active"
        certainty = "candidate"
        evidence = "intransitive_past_participle"
        subject_role = INTRANSITIVE_PAST_PARTICIPLES[
            head.lower_
        ]

    elif head.pos_ == "ADJ":
        voice = "unknown"
        certainty = "unknown"
        evidence = "adjectival_participle"

    elif head.tag_ == "VBG":
        voice = "active"
        certainty = "high"
        evidence = "present_participle"

    elif head.tag_ == "VBN":
        voice = "passive"
        certainty = "candidate"
        evidence = "past_participle"
        subject_role = "patient"

    return {
        "voice": voice,
        "voiceCertainty": certainty,
        "voiceEvidence": evidence,
        "semanticSubjectRole": subject_role
    }



def participle_aspect(head, predicate, recovered=None):
    selected = {t.i for t in predicate}

    auxiliaries = [
        t for t in head.children
        if t.dep_ in {"aux", "auxpass"}
        and t.i in selected
        and (
            recovered is None
            or t.i != recovered.i
        )
    ]

    perfect = any(
        t.dep_ == "aux"
        and t.tag_ == "VBG"
        and (
            t.lower_ == "having"
            or t.lemma_.lower() == "have"
        )
        for t in auxiliaries
    )

    progressive = (
        head.tag_ == "VBG"
        and any(
            t.lower_ in {"been", "being", "be"}
            or t.lemma_.lower() == "be"
            for t in auxiliaries
        )
    ) or (
        head.tag_ == "VBN"
        and any(
            t.lower_ == "being"
            and t.dep_ in {"aux", "auxpass"}
            for t in auxiliaries
        )
    )

    negative = any(
        t.lower_ in {"not", "n't", "never"}
        and t.dep_ in {"neg", "advmod"}
        and t.i in selected
        for t in head.children
    ) or any(
        t.lower_ in {"not", "n't", "never"}
        and t.dep_ in {"neg", "advmod"}
        and t.i in selected
        for aux in auxiliaries
        for t in aux.children
    )

    if perfect and progressive:
        aspect = "perfect_progressive"
    elif perfect:
        aspect = "perfect"
    elif progressive:
        aspect = "progressive"
    else:
        aspect = "simple"

    return {
        "perfect": perfect,
        "negative": negative,
        "progressive": progressive,
        "aspect": aspect
    }



TEMPORAL_CLAUSE_KINDS = {
    "participial_clause",
    "absolute_construction",
    "with_construction",
    "conjunction_participle"
}


def participle_temporal(head, kind, aspect):
    relation = "unknown"
    certainty = "unknown"
    evidence = "insufficient_evidence"

    if kind not in TEMPORAL_CLAUSE_KINDS:
        evidence = "outside_temporal_scope"

    elif aspect["perfect"]:
        relation = "prior"
        certainty = "candidate"
        evidence = "perfect_aspect"

    elif kind == "with_construction":
        relation = "simultaneous"
        certainty = "candidate"
        evidence = "with_construction"

    elif (
        head.lemma_.lower() == "permit"
        or head.lower_ == "permitting"
    ) and kind == "absolute_construction":
        evidence = "conditional_absolute"

    elif any(
        t.lower_ in {"if", "unless", "although", "though"}
        and t.dep_ in {"mark", "advmod"}
        for t in head.children
    ):
        evidence = "non_temporal_conjunction"

    elif any(
        t.lower_ == "while"
        and t.dep_ in {"mark", "advmod"}
        for t in head.children
    ):
        relation = "simultaneous"
        certainty = "high"
        evidence = "while_conjunction"

    elif aspect["progressive"]:
        relation = "simultaneous"
        certainty = "candidate"
        evidence = "progressive_aspect"

    elif (
        head.tag_ == "VBG"
        and head.i < head.head.i
    ):
        relation = "simultaneous"
        certainty = "candidate"
        evidence = "initial_present_participle"

    return {
        "temporalRelation": relation,
        "temporalCertainty": certainty,
        "temporalEvidence": evidence
    }



PARTICIPLE_MEANING_MARKERS = {
    "when": ["time"],
    "while": ["time", "accompanying"],
    "whenever": ["time"],
    "once": ["time"],
    "if": ["condition"],
    "unless": ["condition"],
    "although": ["concession"],
    "though": ["concession"]
}

REASON_PARTICIPLES = {
    "know", "feel", "realize", "believe",
    "understand", "fear", "want", "need",
    "lack", "recognize", "remember"
}

RESULT_PARTICIPLES = {
    "break", "cause", "damage", "destroy",
    "kill", "injure", "result", "leave"
}


def participle_meaning(head, kind, aspect, temporal):
    candidates = []

    def add(meaning, certainty, evidence):
        if not any(
            c["kind"] == meaning for c in candidates
        ):
            candidates.append({
                "kind": meaning,
                "certainty": certainty,
                "evidence": evidence
            })

    if kind == "idiomatic_participle":
        add("discourse", "high", "idiomatic_expression")
        return {"meaningCandidates": candidates}

    if kind not in TEMPORAL_CLAUSE_KINDS:
        return {"meaningCandidates": candidates}

    markers = [
        t.lower_ for t in head.children
        if t.dep_ in {"mark", "advmod"}
        and t.lower_ in PARTICIPLE_MEANING_MARKERS
    ]

    if markers:
        for marker in markers:
            meanings = PARTICIPLE_MEANING_MARKERS[marker]

            for meaning in meanings:
                add(
                    meaning,
                    "high" if len(meanings) == 1 else "candidate",
                    "explicit_conjunction:" + marker
                )

        return {"meaningCandidates": candidates}

    if (
        kind == "absolute_construction"
        and head.lower_ == "permitting"
    ):
        add("condition", "candidate", "conditional_absolute")
        return {"meaningCandidates": candidates}

    if kind == "with_construction":
        add("accompanying", "candidate", "with_construction")
        return {"meaningCandidates": candidates}

    if aspect["perfect"]:
        add("time", "candidate", "perfect_aspect")
        add("reason", "candidate", "possible_causal_relation")

    if head.lemma_.lower() in REASON_PARTICIPLES:
        add("reason", "candidate", "lexical_semantics")

    if (
        aspect["negative"]
        and head.i < head.head.i
    ):
        add("reason", "candidate", "initial_negative_clause")

    if temporal["temporalRelation"] == "simultaneous":
        add("time", "candidate", "temporal_overlap")
        add("accompanying", "candidate", "temporal_overlap")

    if (
        head.i > head.head.i
        and head.tag_ == "VBG"
        and not aspect["perfect"]
    ):
        if head.lemma_.lower() in RESULT_PARTICIPLES:
            add("result", "candidate", "postposed_result_verb")

        add("accompanying", "candidate", "postposed_participle")

    return {"meaningCandidates": candidates}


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

        recovered_absolute = None

        if kind == "participial_clause":
            recovered_absolute = recovered_absolute_subject(head)

            if recovered_absolute is not None:
                kind = "absolute_construction"

        semantics = participle_semantics(
            head, kind, recovered
        )

        if recovered_absolute is not None:
            semantics["semanticSubject"] = reference(
                recovered_absolute,
                "explicit_subject",
                "candidate",
                head.i
            )

        excluded = set()

        if kind in {
            "object_complement",
            "absolute_construction",
            "with_construction"
        }:
            for child in head.children:
                if (
                    child.dep_ in SUBJECT_DEPS
                    or child.dep_ == "expl"
                ):
                    excluded.update(
                        t.i for t in child.subtree
                    )

        if recovered_absolute is not None:
            excluded.update(
                t.i for t in recovered_absolute.subtree
            )

        predicate = [
            t for t in tokens
            if t.i not in excluded
            and not (
                kind == "with_construction"
                and t == head.head
            )
        ]

        if not predicate:
            predicate = [head]

        voice_analysis = participle_voice(
            head, predicate, recovered
        )

        aspect_analysis = participle_aspect(
            head, predicate, recovered
        )

        temporal_analysis = participle_temporal(
            head, kind, aspect_analysis
        )

        meaning_analysis = participle_meaning(
            head, kind, aspect_analysis, temporal_analysis
        )

        results.append({
            **semantics,
            **voice_analysis,
            **aspect_analysis,
            **temporal_analysis,
            **meaning_analysis,
            "constructionText": head.doc[
                tokens[0].i:tokens[-1].i+1
            ].text,
            "constructionTokenIndices": [
                t.i - sent.start for t in tokens
            ],
            "predicateText": token_text(predicate),
            "predicateTokenIndices": [
                t.i - sent.start for t in predicate
            ],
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
