from analysis.clause_analysis import (
    is_to_infinitive,
    infinitive_kind,
    SUBJECT_DEPS,
    OBJECT_DEPS,
    TOUGH_ADJECTIVES,
)

SEMANTICS_VERSION = "1.2"

SUBJECT_CONTROL = {
    "decide", "hope", "want", "agree", "plan",
    "promise", "refuse", "choose", "learn",
    "manage", "intend", "pretend", "wish",
    "expect", "attempt", "try", "offer", "fail"
}

OBJECT_CONTROL = {
    "want", "ask", "tell", "allow", "force",
    "persuade", "encourage", "expect", "order",
    "invite", "remind", "enable", "require",
    "advise", "teach"
}

RAISING_VERBS = {
    "seem", "appear", "happen", "tend", "prove"
}

PERSON_ADJECTIVES = {
    "kind", "nice", "careless", "foolish",
    "clever", "wise", "rude", "polite",
    "thoughtful", "considerate", "generous",
    "stupid", "silly", "brave", "selfish"
}

HUMAN_NOUNS = {
    "person", "people", "man", "woman",
    "student", "teacher", "child", "friend",
    "someone", "somebody", "anyone",
    "anybody", "everyone", "everybody",
    "worker", "doctor", "helper"
}

TRANSITIVE_CANDIDATES = {
    "read", "write", "eat", "drink", "solve",
    "answer", "use", "buy", "sell", "finish",
    "complete", "open", "close", "carry",
    "repair", "watch", "visit", "meet",
    "understand", "learn", "discuss",
    "explain", "do", "make", "choose",
    "remember", "consider", "study"
}


CONTENT_NOUNS = {
    "chance", "opportunity", "decision", "desire",
    "attempt", "plan", "intention", "wish",
    "hope", "ability", "permission", "need",
    "determination", "time", "effort",
    "willingness", "ambition"
}

AGENT_NOUNS = HUMAN_NOUNS | {
    "machine", "robot", "computer", "device",
    "dog", "cat", "animal", "horse",
    "assistant", "system", "program"
}

TRANSITIVE_CANDIDATES.update({
    "say", "tell", "interview", "teach",
    "contact", "invite", "hire", "select",
    "protect", "cut", "help", "call",
    "find", "take", "bring", "send",
    "check", "test", "clean", "wash",
    "prepare", "translate", "describe"
})

def stranded_prepositions(head):
    return [
        t for t in head.children
        if t.pos_ == "ADP"
        and t.dep_ in {"prep", "agent"}
        and not any(
            c.dep_ in PREPOSITION_OBJECT_DEPS
            for c in t.children
        )
    ]


def has_local_object(head):
    return any(
        t.dep_ in OBJECT_DEPS
        or t.dep_ == "ccomp"
        for t in head.children
    )


def is_agent_candidate(token):
    return (
        token.lemma_.lower() in AGENT_NOUNS
        or token.lower_ in AGENT_NOUNS
        or token.pos_ == "PROPN"
    )


def context_reference(head, cache):
    current = head
    visited = set()

    while current.i not in visited:
        visited.add(current.i)

        if current.i in cache:
            inherited = cache[current.i]["semanticSubject"]

            if inherited["text"] is not None:
                return {
                    **inherited,
                    "type": "inherited_subject",
                    "certainty": "candidate"
                }

        subject = explicit_subject(current)

        if subject is not None:
            if subject.lower_ != "it":
                return reference(
                    subject,
                    "context_subject",
                    "candidate"
                )

            return unspecified()

        if current == current.head:
            break

        current = current.head

    return unspecified()


def nominal_gap_roles(head):
    parent = head.head

    if parent.lemma_.lower() in CONTENT_NOUNS:
        return []

    if len(stranded_prepositions(head)) == 1:
        return ["PREP_O"]

    if explicit_subject(head) is not None:
        if (
            not has_local_object(head)
            and not is_passive(head)
            and head.lemma_.lower() in TRANSITIVE_CANDIDATES
        ):
            return ["O"]

        return []

    agent = is_agent_candidate(parent)

    object_gap = (
        not has_local_object(head)
        and not is_passive(head)
        and head.lemma_.lower() in TRANSITIVE_CANDIDATES
    )

    if agent and object_gap:
        return ["O", "S"]

    if object_gap:
        return ["O"]

    if agent:
        return ["S"]

    return []

NP_DEPS = {
    "det", "poss", "compound", "amod",
    "nummod", "quantmod", "predet", "case"
}

PREPOSITION_DEPS = {"prep", "agent", "prt"}
PREPOSITION_OBJECT_DEPS = {"pobj", "pcomp", "obj"}

def phrase_tokens(token):
    selected = {token.i}
    queue = [token]

    while queue:
        current = queue.pop()

        for child in current.children:
            if child.dep_ in NP_DEPS:
                if child.i not in selected:
                    selected.add(child.i)
                    queue.append(child)

    return [token.doc[i] for i in sorted(selected)]


def reference(token, kind, certainty):
    tokens = phrase_tokens(token)

    return {
        "text": " ".join(t.text for t in tokens),
        "type": kind,
        "certainty": certainty,
        "tokenIndices": [
            t.i - token.sent.start for t in tokens
        ]
    }


def unspecified(kind="unknown"):
    return {
        "text": None,
        "type": kind,
        "certainty": "unknown",
        "tokenIndices": []
    }


def explicit_subject(head):
    candidates = [
        t for t in head.children
        if t.dep_ in SUBJECT_DEPS
    ]

    return candidates[0] if len(candidates) == 1 else None


def matrix_object(head):
    candidates = [
        t for t in head.head.children
        if t != head
        and t.dep_ in OBJECT_DEPS
        and t.pos_ in {"NOUN", "PROPN", "PRON"}
        and t.i < head.i
    ]

    return candidates[0] if len(candidates) == 1 else None


def nearest_subject(head):
    current = head
    visited = set()

    while current.i not in visited:
        visited.add(current.i)

        subject = explicit_subject(current)

        if subject is not None:
            if subject.lower_ == "it":
                return None
            return subject

        if current == current.head:
            break

        current = current.head

    return None


def marked_subject(head):
    parent = head.head

    for token in head.children:
        if token.lower_ != "for" or token.dep_ != "mark":
            continue

        for child in token.children:
            if child.dep_ in PREPOSITION_OBJECT_DEPS:
                return child, "for_subject"

    subject = explicit_subject(head)

    if subject is not None:
        if any(t.lower_ == "for" for t in head.children):
            return subject, "for_subject"

        if any(t.lower_ == "for" for t in subject.children):
            return subject, "for_subject"

    adjective_candidates = []

    if (
        parent.lemma_.lower() in PERSON_ADJECTIVES
        or parent.lower_ in PERSON_ADJECTIVES
    ):
        adjective_candidates.append(parent)

    if parent.lemma_.lower() == "be":
        dummy_subject = any(
            t.lower_ == "it" and t.dep_ in SUBJECT_DEPS
            for t in parent.children
        )

        if dummy_subject:
            adjective_candidates.extend(
                t for t in parent.children
                if t.dep_ in {"acomp", "attr", "oprd"}
                and t.i < head.i
                and (
                    t.lemma_.lower() in PERSON_ADJECTIVES
                    or t.lower_ in PERSON_ADJECTIVES
                )
            )

    of_subjects = []

    for adjective in adjective_candidates:
        for token in adjective.children:
            if token.lower_ != "of":
                continue

            for child in token.children:
                if (
                    child.dep_ in PREPOSITION_OBJECT_DEPS
                    and child.i < head.i
                ):
                    of_subjects.append(child)

    if len(of_subjects) == 1:
        return of_subjects[0], "of_subject"

    return None, None


def is_passive(head):
    return (
        any(t.dep_ == "auxpass" for t in head.children)
        or any(t.dep_ == "nsubjpass" for t in head.children)
    )


def semantic_subject(head, kind, cache):
    parent = head.head
    lemma = parent.lemma_.lower()

    marked, marked_kind = marked_subject(head)

    if marked is not None:
        return reference(marked, marked_kind, "high")

    subject = explicit_subject(head)

    if subject is not None:
        if lemma in OBJECT_CONTROL:
            return reference(subject, "object_control", "high")

        return reference(subject, "explicit_subject", "high")

    if lemma in OBJECT_CONTROL:
        obj = matrix_object(head)

        if obj is not None:
            return reference(obj, "object_control", "high")

        if is_passive(parent):
            subject = explicit_subject(parent)

            if subject is not None:
                return reference(
                    subject, "passive_control", "high"
                )

    if kind == "adjectival":
        roles = nominal_gap_roles(head)

        if roles == ["S"]:
            return reference(
                parent, "antecedent_subject", "candidate"
            )

        return context_reference(parent, cache)

    if kind == "limitation":
        return unspecified("generic_or_contextual")

    if kind in {"true_subject", "true_object", "nominal_subject"}:
        return unspecified("generic_or_contextual")

    if parent.i in cache:
        inherited = cache[parent.i]["semanticSubject"]

        if inherited["text"] is not None:
            if lemma in SUBJECT_CONTROL | RAISING_VERBS:
                return {
                    **inherited,
                    "type": "inherited_subject"
                }

            if kind in {"purpose", "result", "emotion", "degree"}:
                return {
                    **inherited,
                    "type": "inherited_subject",
                    "certainty": "candidate"
                }

    if lemma in RAISING_VERBS:
        subject = explicit_subject(parent)

        if subject is not None:
            return reference(subject, "raising", "high")

    if lemma in SUBJECT_CONTROL:
        subject = explicit_subject(parent)

        if subject is not None:
            return reference(subject, "subject_control", "high")

    if kind in {
        "purpose", "result", "result_candidate",
        "emotion", "degree"
    }:
        subject = nearest_subject(parent)

        if subject is not None:
            return reference(
                subject, "context_subject", "candidate"
            )

    return unspecified()


def gap_reference(token, role, certainty, governor):
    return {
        **reference(token, "gap", certainty),
        "role": role,
        "governorToken": governor.i - governor.sent.start,
        "governor": governor.text
    }


def detect_gaps(head, kind, subject):
    parent = head.head

    if kind == "adjectival":
        roles = nominal_gap_roles(head)

        if not roles:
            return []

        role = roles[0]

        governor = (
            stranded_prepositions(head)[0]
            if role == "PREP_O"
            else head
        )

        return [
            gap_reference(
                parent, role, "candidate", governor
            )
        ]

    if kind != "limitation":
        return []

    if parent.lemma_.lower() not in TOUGH_ADJECTIVES:
        return []

    antecedent = nearest_subject(parent)

    if antecedent is None:
        return []

    stranded = stranded_prepositions(head)

    if len(stranded) == 1:
        return [
            gap_reference(
                antecedent,
                "PREP_O",
                "candidate",
                stranded[0]
            )
        ]

    if (
        not has_local_object(head)
        and not is_passive(head)
        and head.lemma_.lower() in TRANSITIVE_CANDIDATES
    ):
        return [
            gap_reference(
                antecedent, "O", "candidate", head
            )
        ]

    return []


def alternative_readings(head, kind):
    readings = []

    if kind == "adjectival":
        roles = nominal_gap_roles(head)

        if roles == ["O", "S"]:
            readings.append({
                "kind": "subject_gap",
                "semanticSubject": reference(
                    head.head,
                    "antecedent_subject",
                    "candidate"
                ),
                "gaps": [
                    gap_reference(
                        head.head, "S", "candidate", head
                    )
                ]
            })

    if kind in {"purpose", "result_candidate"}:
        parent = head.head

        objects = [
            t for t in parent.children
            if t.dep_ in OBJECT_DEPS
            and t.i < head.i
            and is_agent_candidate(t)
        ]

        if (
            len(objects) == 1
            and parent.lemma_.lower() in {
                "need", "want", "buy", "get",
                "find", "hire", "choose"
            }
            and explicit_subject(head) is None
            and has_local_object(head)
        ):
            obj = objects[0]

            readings.append({
                "kind": "adjectival",
                "semanticSubject": reference(
                    obj,
                    "antecedent_subject",
                    "candidate"
                ),
                "gaps": [
                    gap_reference(
                        obj, "S", "candidate", head
                    )
                ]
            })

    return readings


def analyze_infinitive_semantics(sent, matrix_roles=None, special=None):
    heads = [
        t for t in sent
        if is_to_infinitive(t)
    ]

    # Process outer infinitives before nested infinitives.
    heads.sort(key=lambda t: (len(list(t.ancestors)), t.i))

    cache = {}

    for head in heads:
        kind = infinitive_kind(head, matrix_roles, special)

        subject = semantic_subject(head, kind, cache)

        tokens = [
            t for t in head.subtree
            if t.pos_ != "PUNCT"
        ]

        cache[head.i] = {
            "headToken": head.i - sent.start,
            "head": head.text,
            "text": " ".join(t.text for t in tokens),
            "tokenIndices": [
                t.i - sent.start for t in tokens
            ],
            "kind": kind,
            "semanticSubject": subject,
            "gaps": detect_gaps(head, kind, subject),
            "alternativeReadings": alternative_readings(head, kind)
        }

    return [
        cache[i] for i in sorted(cache)
    ]
