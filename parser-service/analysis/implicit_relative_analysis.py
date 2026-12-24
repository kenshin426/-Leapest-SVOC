IMPLICIT_RELATIVE_RULE_VERSION = "4.3.3e1"

QUESTION_SUBJECTS = {
    "question", "problem", "issue",
    "uncertainty", "mystery", "puzzle",
    "dilemma", "concern", "difficulty"
}

DEMONSTRATIVE_SUBJECTS = {
    "this", "that", "these", "those"
}

SUBJECT_DEPS = {
    "nsubj", "nsubjpass"
}

FINITE_TAGS = {
    "VBD", "VBP", "VBZ", "MD"
}


def _ir_finite(token):

    if token.tag_ in FINITE_TAGS:
        return True

    return any(
        child.dep_ in {"aux", "auxpass"}
        and child.tag_ in FINITE_TAGS
        for child in token.children
    )


def _ir_in_sentence(token, sent):

    return sent.start <= token.i < sent.end


def _ir_index(token, sent):

    return token.i - sent.start


def _ir_subjects(token):

    return [
        child for child in token.children
        if child.dep_ in SUBJECT_DEPS
    ]


def _ir_span(root, marker, sent):

    tokens = sorted(
        [
            token for token in root.subtree
            if _ir_in_sentence(token, sent)
            and token.i >= marker.i
            and not token.is_punct
        ],
        key=lambda token: token.i
    )

    if not tokens:
        return None

    if tokens[0].i != marker.i:
        return None

    selected = {token.i for token in tokens}

    if root.i not in selected:
        return None

    if any(
        token.i not in selected
        and not token.is_punct
        for token in sent.doc[
            tokens[0].i:tokens[-1].i + 1
        ]
    ):
        return None

    return {
        "text": sent.doc[
            tokens[0].i:tokens[-1].i + 1
        ].text,
        "tokenIndices": [
            _ir_index(token, sent)
            for token in tokens
        ]
    }


def _ir_basic_how(marker, sent):

    if marker.lower_ != "how":
        return None

    if marker.tag_ != "WRB":
        return None

    if marker.dep_ != "advmod":
        return None

    governor = marker.head

    if governor.pos_ not in {"VERB", "AUX"}:
        return None

    if governor.dep_ != "ccomp":
        return None

    if not _ir_finite(governor):
        return None

    if not _ir_subjects(governor):
        return None

    matrix = governor.head

    if matrix.lemma_.lower() != "be":
        return None

    if not _ir_in_sentence(matrix, sent):
        return None

    if matrix.i >= marker.i:
        return None

    subjects = _ir_subjects(matrix)

    if len(subjects) != 1:
        return None

    subject = subjects[0]

    if subject.lemma_.lower() in QUESTION_SUBJECTS:
        return None

    if subject.lower_ not in DEMONSTRATIVE_SUBJECTS:
        return None

    span = _ir_span(governor, marker, sent)

    if span is None:
        return None

    return {
        "constructionType": "implicit_relative",
        "relativeWord": marker.text,
        "relativeType": "adverb",
        "relativeRole": "M",
        "relativeTokenIndex": _ir_index(marker, sent),
        "clauseRole": "C",
        "clauseText": span["text"],
        "clauseTokenIndices": span["tokenIndices"],
        "clauseHead": governor.text,
        "clauseHeadTokenIndex": _ir_index(governor, sent),
        "governor": governor.text,
        "governorTokenIndex": _ir_index(governor, sent),
        "matrixGovernor": matrix.text,
        "matrixGovernorTokenIndex": _ir_index(matrix, sent),
        "matrixSubject": subject.text,
        "matrixSubjectTokenIndex": _ir_index(subject, sent),
        "antecedent": None,
        "implicitAntecedent": {
            "text": "the way",
            "type": "manner",
            "explicit": False
        },
        "semanticType": "manner",
        "interpretationCandidates": [
            "manner_clause"
        ],
        "ambiguity": "single_candidate",
        "certainty": "candidate",
        "evidence": [
            "wh_adverb",
            "finite_complement_clause",
            "copular_matrix",
            "demonstrative_subject"
        ]
    }


def analyze_implicit_relatives(sent):

    results = []

    for token in sent:

        record = _ir_basic_how(token, sent)

        if record is not None:
            results.append(record)

    return results

# ============================================================
# 4.3.3e2
# ============================================================

_IR_E2_BASE_ANALYZER = analyze_implicit_relatives

_IR_E2_SEMANTICS = {
    "where": ("place", "the place"),
    "when": ("time", "the time"),
    "why": ("reason", "the reason")
}

_IR_E2_LOCATION_VERBS = {
    "stay", "live", "remain", "go",
    "come", "return", "sit", "stand",
    "wait", "sleep", "work", "hide",
    "put", "place", "leave", "keep",
    "settle", "stop", "park"
}

_IR_E2_LOCATION_SUBJECTS = {
    "home", "place", "location",
    "destination"
}

_IR_E2_TIME_SUBJECTS = {
    "time", "moment", "day",
    "period", "occasion"
}

_IR_E2_REASON_SUBJECTS = {
    "reason", "cause"
}


def _ir_e2_record(
    marker,
    governor,
    matrix,
    subject,
    span,
    role,
    evidence,
    sent
):

    semantic, implicit_text = (
        _IR_E2_SEMANTICS[marker.lower_]
    )

    return {
        "constructionType": "implicit_relative",
        "relativeWord": marker.text,
        "relativeType": "adverb",
        "relativeRole": "M",
        "relativeTokenIndex": _ir_index(marker, sent=sent),
        "clauseRole": role,
        "clauseText": span["text"],
        "clauseTokenIndices": span["tokenIndices"],
        "clauseHead": governor.text,
        "clauseHeadTokenIndex": governor.i - sent.start,
        "governor": governor.text,
        "governorTokenIndex": governor.i - sent.start,
        "matrixGovernor": matrix.text,
        "matrixGovernorTokenIndex": matrix.i - sent.start,
        "matrixSubject": subject.text if subject is not None else None,
        "matrixSubjectTokenIndex": (
            subject.i - sent.start
            if subject is not None else None
        ),
        "antecedent": None,
        "implicitAntecedent": {
            "text": implicit_text,
            "type": semantic,
            "explicit": False
        },
        "semanticType": semantic,
        "interpretationCandidates": [
            semantic + "_clause"
        ],
        "ambiguity": "single_candidate",
        "certainty": "candidate",
        "evidence": evidence
    }


def _ir_e2_analyze(marker, sent):

    word = marker.lower_

    if word not in _IR_E2_SEMANTICS:
        return None

    if marker.tag_ != "WRB":
        return None

    if marker.dep_ != "advmod":
        return None

    governor = marker.head

    if governor.pos_ not in {"VERB", "AUX", "ADJ"}:
        return None

    if governor.dep_ not in {"ccomp", "advcl"}:
        return None

    if not _ir_finite(governor):
        return None

    if not _ir_subjects(governor):
        return None

    matrix = governor.head

    if not _ir_in_sentence(matrix, sent):
        return None

    if matrix.i >= marker.i:
        return None

    span = _ir_span(governor, marker, sent)

    if span is None:
        return None

    subjects = _ir_subjects(matrix)

    subject = subjects[0] if len(subjects) == 1 else None

    matrix_lemma = matrix.lemma_.lower()

    role = None

    evidence = [
        "wh_adverb",
        "finite_clause",
        "postposed_clause"
    ]

    if matrix_lemma == "be":

        if subject is None:
            return None

        subject_lemma = subject.lemma_.lower()

        if subject_lemma in QUESTION_SUBJECTS:
            return None

        allowed = (
            subject.lower_ in DEMONSTRATIVE_SUBJECTS
            and subject.pos_ == "PRON"
        )

        if word == "where":
            allowed = allowed or (
                subject_lemma in _IR_E2_LOCATION_SUBJECTS
            )

        elif word == "when":
            allowed = allowed or (
                subject_lemma in _IR_E2_TIME_SUBJECTS
            )

        elif word == "why":
            allowed = allowed or (
                subject_lemma in _IR_E2_REASON_SUBJECTS
            )

        if not allowed:
            return None

        role = "C"

        evidence.extend([
            "copular_matrix",
            "compatible_matrix_subject"
        ])

    elif (
        word == "where"
        and matrix_lemma in _IR_E2_LOCATION_VERBS
        and (
            governor.dep_ == "advcl"
            or (
                governor.dep_ == "ccomp"
                and matrix_lemma in {
                    "leave", "keep", "put",
                    "place", "park"
                }
                and any(
                    child.dep_ in {"dobj", "obj"}
                    and child.i < marker.i
                    and _ir_in_sentence(child, sent)
                    for child in matrix.children
                )
            )
        )
    ):

        role = "M"

        evidence.append(
            "locative_matrix_predicate"
        )

        if governor.dep_ == "advcl":

            evidence.append(
                "locative_adverbial_clause"
            )

        else:

            evidence.extend([
                "locative_complement_clause",
                "matrix_direct_object"
            ])

    else:

        return None

    return _ir_e2_record(
        marker,
        governor,
        matrix,
        subject,
        span,
        role,
        evidence,
        sent
    )


def analyze_implicit_relatives(sent):

    results = _IR_E2_BASE_ANALYZER(sent)

    for token in sent:

        record = _ir_e2_analyze(token, sent)

        if record is not None:
            results.append(record)

    results.sort(
        key=lambda record: record["relativeTokenIndex"]
    )

    return results


IMPLICIT_RELATIVE_RULE_VERSION = "4.3.3e2a"
