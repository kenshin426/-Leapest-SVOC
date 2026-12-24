INTERROGATIVE_RULE_VERSION = "4.3.3e3a"

WH_ADVERBS = {
    "where": "place",
    "when": "time",
    "why": "reason",
    "how": "manner",
}

QUESTION_VERBS = {
    "wonder", "ask", "inquire", "enquire",
    "discuss", "investigate", "tell",
    "determine", "ascertain", "consider",
}

AMBIGUOUS_VERBS = {
    "know", "remember", "forget", "forgot",
    "explain", "discover", "show",
    "understand", "learn", "find",
    "see", "recall", "realize",
}

QUESTION_NOUNS = {
    "question", "problem", "mystery",
    "issue", "concern", "puzzle",
    "uncertainty", "dilemma", "difficulty",
}

QUESTION_PREDICATES = {
    "unknown", "unclear", "uncertain",
    "undetermined", "unanswered",
    "question", "problem", "mystery",
    "issue", "puzzle", "doubt",
}

SUBJECT_DEPS = {
    "nsubj", "nsubjpass",
}

FINITE_TAGS = {
    "VBD", "VBP", "VBZ", "MD",
}

PREDICATE_POS = {
    "VERB", "AUX",
}


def _iq_finite(token):
    if token.tag_ in FINITE_TAGS:
        return True

    return any(
        child.dep_ in {"aux", "auxpass", "cop"}
        and child.tag_ in FINITE_TAGS
        for child in token.children
    )


def _iq_subjects(token):
    return [
        child for child in token.children
        if child.dep_ in SUBJECT_DEPS
    ]


def _iq_clause_tokens(root, sent, marker):

    tokens = sorted(
        [
            token for token in root.subtree
            if sent.start <= token.i < sent.end
        ],
        key=lambda token: token.i
    )

    while tokens and tokens[-1].is_punct:
        tokens.pop()

    if not tokens:
        return []

    if tokens[0].i != marker.i:
        return []

    indices = {token.i for token in tokens}

    if any(
        token.i not in indices
        for token in sent.doc[
            tokens[0].i:tokens[-1].i + 1
        ]
    ):
        return []

    return tokens


def _iq_subject_context(matrix):

    if matrix.lemma_.lower() in QUESTION_PREDICATES:
        return True

    return any(
        child.dep_ in {
            "acomp", "attr", "oprd"
        }
        and child.lemma_.lower()
        in QUESTION_PREDICATES
        for child in matrix.children
    )


def _iq_classify(root, matrix, marker):

    lemma = matrix.lemma_.lower()

    if root.dep_ == "ccomp":

        if matrix.i >= marker.i:
            return None

        if lemma == "be":

            subjects = _iq_subjects(matrix)

            if any(
                subject.lemma_.lower()
                in QUESTION_NOUNS
                for subject in subjects
            ):
                return (
                    "C",
                    "predicative_interrogative",
                    False,
                    ["question_noun_subject"]
                )

            return None

        if lemma in QUESTION_VERBS:
            return (
                "O",
                "object_interrogative",
                False,
                ["interrogative_selecting_verb"]
            )

        if lemma in AMBIGUOUS_VERBS:
            return (
                "O",
                "object_interrogative",
                True,
                ["potentially_ambiguous_matrix_verb"]
            )

    if root.dep_ in {"csubj", "csubjpass"}:

        if not _iq_subject_context(matrix):
            return None

        return (
            "S",
            "subject_interrogative",
            False,
            ["question_related_predicate"]
        )

    return None


def analyze_interrogatives(sent):

    records = []

    for marker in sent:

        word = marker.lower_

        if word not in WH_ADVERBS:
            continue

        if marker.tag_ != "WRB":
            continue

        if marker.dep_ != "advmod":
            continue

        root = marker.head

        if root.pos_ not in PREDICATE_POS:
            continue

        if not _iq_finite(root):
            continue

        subjects = _iq_subjects(root)

        if not subjects:
            continue

        if not any(
            marker.i < subject.i
            for subject in subjects
        ):
            continue

        matrix = root.head

        if matrix.i == root.i:
            continue

        if not (
            sent.start <= matrix.i < sent.end
        ):
            continue

        tokens = _iq_clause_tokens(
            root, sent, marker
        )

        if not tokens:
            continue

        if matrix.i in {
            token.i for token in tokens
        }:
            continue

        result = _iq_classify(
            root, matrix, marker
        )

        if result is None:
            continue

        role, kind, ambiguous, evidence = result

        interpretations = [
            "embedded_interrogative"
        ]

        if ambiguous:

            alternatives = {
                "where": "place_clause",
                "when": "time_clause",
                "why": "reason_clause",
                "how": "manner_clause",
            }

            interpretations.append(
                alternatives[word]
            )

        records.append({

            "interrogativeWord": marker.text,
            "interrogativeTokenIndex":
                marker.i - sent.start,

            "clauseType": kind,
            "clauseRole": role,
            "interrogativeRole": "M",

            "semanticType": WH_ADVERBS[word],

            "clauseText":
                sent.doc[
                    tokens[0].i:tokens[-1].i + 1
                ].text,

            "clauseTokenIndices": [
                token.i - sent.start
                for token in tokens
            ],

            "clauseHead": root.text,
            "clauseHeadTokenIndex":
                root.i - sent.start,

            "governor": root.text,
            "governorTokenIndex":
                root.i - sent.start,

            "matrixPredicate": matrix.text,
            "matrixPredicateTokenIndex":
                matrix.i - sent.start,

            "matrixLemma": matrix.lemma_.lower(),

            "interpretationCandidates":
                interpretations,

            "ambiguity":
                "possible" if ambiguous
                else "single_candidate",

            "certainty": "candidate",

            "evidence": [
                "wh_adverb",
                "finite_clause",
                "explicit_subject",
                root.dep_,
            ] + evidence,

        })

    return records

# ============================================================
# 4.3.3e3a1
# ============================================================

_IQ_A1_BASE_SUBJECT_CONTEXT = _iq_subject_context

_IQ_A1_EPISTEMIC_ADJECTIVES = {
    "clear",
    "certain",
    "obvious",
    "evident",
    "apparent",
    "undisclosed",
    "unresolved",
    "undecided",
    "unexplained",
    "debatable",
}

_IQ_A1_KNOWLEDGE_VERBS = {
    "know",
    "determine",
    "establish",
    "ascertain",
    "understand",
    "explain",
    "resolve",
}


def _iq_subject_context(matrix):

    if _IQ_A1_BASE_SUBJECT_CONTEXT(matrix):
        return True

    if (
        matrix.pos_ == "ADJ"
        and matrix.lemma_.lower()
        in _IQ_A1_EPISTEMIC_ADJECTIVES
    ):
        return True

    for child in matrix.children:

        if (
            child.dep_ in {"acomp", "attr", "oprd"}
            and child.pos_ == "ADJ"
            and child.lemma_.lower()
            in _IQ_A1_EPISTEMIC_ADJECTIVES
        ):
            return True

    passive = any(
        child.dep_ == "auxpass"
        for child in matrix.children
    )

    if (
        passive
        and matrix.lemma_.lower()
        in _IQ_A1_KNOWLEDGE_VERBS
    ):
        return True

    return False


INTERROGATIVE_RULE_VERSION = "4.3.3e3a1"

# ============================================================
# 4.3.3e3b1: Adjectival degree interrogatives
# ============================================================

_IQ_B1_BASE_ANALYZER = analyze_interrogatives

_IQ_B1_EXCLUDED_ADJECTIVES = {
    "many", "much"
}


def _iq_b1_analyze_adjective(marker, sent):

    if (
        marker.lower_ != "how"
        or marker.tag_ != "WRB"
        or marker.dep_ != "advmod"
    ):
        return None

    adjective = marker.head

    if adjective.pos_ != "ADJ":
        return None

    if (
        adjective.lemma_.lower()
        in _IQ_B1_EXCLUDED_ADJECTIVES
    ):
        return None

    if adjective.dep_ != "acomp":
        return None

    if adjective.i != marker.i + 1:
        return None

    root = adjective.head

    if root.pos_ not in PREDICATE_POS:
        return None

    if not _iq_finite(root):
        return None

    subjects = _iq_subjects(root)

    if not subjects:
        return None

    if not any(
        adjective.i < subject.i
        for subject in subjects
    ):
        return None

    matrix = root.head

    if matrix.i == root.i:
        return None

    if not all(
        sent.start <= token.i < sent.end
        for token in (
            marker, adjective, root, matrix
        )
    ):
        return None

    tokens = _iq_clause_tokens(
        root, sent, marker
    )

    if not tokens:
        return None

    selected = {
        token.i for token in tokens
    }

    if (
        matrix.i in selected
        or adjective.i not in selected
        or root.i not in selected
    ):
        return None

    result = _iq_classify(
        root, matrix, marker
    )

    if result is None:
        return None

    role, kind, ambiguous, evidence = result

    interpretations = [
        "embedded_interrogative"
    ]

    if ambiguous:
        interpretations.append(
            "embedded_exclamative"
        )

    phrase_indices = [
        marker.i - sent.start,
        adjective.i - sent.start,
    ]

    return {

        "interrogativeWord": marker.text,

        "interrogativeTokenIndex":
            marker.i - sent.start,

        "clauseType": kind,

        "clauseRole": role,

        "interrogativeRole": "M",

        "semanticType": "degree",

        "clauseText":
            sent.doc[
                tokens[0].i:tokens[-1].i + 1
            ].text,

        "clauseTokenIndices": [
            token.i - sent.start
            for token in tokens
        ],

        "clauseHead": root.text,

        "clauseHeadTokenIndex":
            root.i - sent.start,

        "governor": adjective.text,

        "governorTokenIndex":
            adjective.i - sent.start,

        "matrixPredicate": matrix.text,

        "matrixPredicateTokenIndex":
            matrix.i - sent.start,

        "matrixLemma": matrix.lemma_.lower(),

        "interrogativePhrase": {

            "text":
                sent.doc[
                    marker.i:adjective.i + 1
                ].text,

            "tokenIndices": phrase_indices,

            "role": "C",

            "head": adjective.text,

            "headTokenIndex":
                adjective.i - sent.start,

            "type": "adjective_phrase",

        },

        "modifiedWord": adjective.text,

        "modifiedTokenIndex":
            adjective.i - sent.start,

        "phraseGovernor": root.text,

        "phraseGovernorTokenIndex":
            root.i - sent.start,

        "interpretationCandidates":
            interpretations,

        "ambiguity":
            "possible" if ambiguous
            else "single_candidate",

        "certainty": "candidate",

        "evidence": [
            "wh_adverb",
            "adjectival_degree",
            "adjective_complement",
            "finite_clause",
            "explicit_subject",
            root.dep_,
        ] + evidence,

    }


def analyze_interrogatives(sent):

    records = _IQ_B1_BASE_ANALYZER(sent)

    existing_indices = {
        record["interrogativeTokenIndex"]
        for record in records
    }

    for marker in sent:

        index = marker.i - sent.start

        if index in existing_indices:
            continue

        record = _iq_b1_analyze_adjective(
            marker, sent
        )

        if record is not None:

            records.append(record)

            existing_indices.add(index)

    return sorted(
        records,
        key=lambda record:
            record["interrogativeTokenIndex"]
    )


INTERROGATIVE_RULE_VERSION = "4.3.3e3b1"

# ============================================================
# 4.3.3e3b2: Adverbial degree interrogatives
# ============================================================

_IQ_B2_BASE_ANALYZER = analyze_interrogatives

_IQ_B2_EXCLUDED_ADVERBS = {
    "much", "many"
}


def _iq_b2_analyze_adverb(marker, sent):

    if (
        marker.lower_ != "how"
        or marker.tag_ != "WRB"
        or marker.dep_ != "advmod"
    ):
        return None

    adverb = marker.head

    if adverb.pos_ != "ADV":
        return None

    if (
        adverb.lemma_.lower()
        in _IQ_B2_EXCLUDED_ADVERBS
    ):
        return None

    if adverb.dep_ != "advmod":
        return None

    if adverb.i != marker.i + 1:
        return None

    root = adverb.head

    if root.pos_ not in PREDICATE_POS:
        return None

    if not _iq_finite(root):
        return None

    subjects = _iq_subjects(root)

    if not subjects:
        return None

    if not any(
        adverb.i < subject.i
        for subject in subjects
    ):
        return None

    matrix = root.head

    if matrix.i == root.i:
        return None

    if not all(
        sent.start <= token.i < sent.end
        for token in (
            marker, adverb, root, matrix
        )
    ):
        return None

    tokens = _iq_clause_tokens(
        root, sent, marker
    )

    if not tokens:
        return None

    selected = {
        token.i for token in tokens
    }

    if (
        matrix.i in selected
        or adverb.i not in selected
        or root.i not in selected
    ):
        return None

    result = _iq_classify(
        root, matrix, marker
    )

    if result is None:
        return None

    role, kind, ambiguous, evidence = result

    interpretations = [
        "embedded_interrogative"
    ]

    if ambiguous:
        interpretations.append(
            "embedded_exclamative"
        )

    return {

        "interrogativeWord": marker.text,

        "interrogativeTokenIndex":
            marker.i - sent.start,

        "clauseType": kind,

        "clauseRole": role,

        "interrogativeRole": "M",

        "semanticType": "degree",

        "clauseText":
            sent.doc[
                tokens[0].i:tokens[-1].i + 1
            ].text,

        "clauseTokenIndices": [
            token.i - sent.start
            for token in tokens
        ],

        "clauseHead": root.text,

        "clauseHeadTokenIndex":
            root.i - sent.start,

        "governor": adverb.text,

        "governorTokenIndex":
            adverb.i - sent.start,

        "matrixPredicate": matrix.text,

        "matrixPredicateTokenIndex":
            matrix.i - sent.start,

        "matrixLemma": matrix.lemma_.lower(),

        "interrogativePhrase": {

            "text":
                sent.doc[
                    marker.i:adverb.i + 1
                ].text,

            "tokenIndices": [
                marker.i - sent.start,
                adverb.i - sent.start,
            ],

            "role": "M",

            "head": adverb.text,

            "headTokenIndex":
                adverb.i - sent.start,

            "type": "adverb_phrase",

        },

        "modifiedWord": adverb.text,

        "modifiedTokenIndex":
            adverb.i - sent.start,

        "phraseGovernor": root.text,

        "phraseGovernorTokenIndex":
            root.i - sent.start,

        "interpretationCandidates":
            interpretations,

        "ambiguity":
            "possible" if ambiguous
            else "single_candidate",

        "certainty": "candidate",

        "evidence": [
            "wh_adverb",
            "adverbial_degree",
            "adverb_modifier",
            "finite_clause",
            "explicit_subject",
            root.dep_,
        ] + evidence,

    }


def analyze_interrogatives(sent):

    records = _IQ_B2_BASE_ANALYZER(sent)

    existing_indices = {
        record["interrogativeTokenIndex"]
        for record in records
    }

    for marker in sent:

        index = marker.i - sent.start

        if index in existing_indices:
            continue

        record = _iq_b2_analyze_adverb(
            marker, sent
        )

        if record is not None:

            records.append(record)

            existing_indices.add(index)

    return sorted(
        records,
        key=lambda record:
            record["interrogativeTokenIndex"]
    )


INTERROGATIVE_RULE_VERSION = "4.3.3e3b2"

# ============================================================
# 4.3.3e3b3a: Quantified noun phrase interrogatives
# ============================================================

_IQ_B3A_BASE_ANALYZER = analyze_interrogatives

_IQ_B3A_QUANTIFIERS = {
    "many": "count",
    "much": "quantity",
}

_IQ_B3A_NOUN_ROLES = {
    "nsubj": "S",
    "nsubjpass": "S",
    "dobj": "O",
    "obj": "O",
}


def _iq_b3a_analyze_quantity(marker, sent):

    if (
        marker.lower_ != "how"
        or marker.tag_ != "WRB"
        or marker.dep_ != "advmod"
    ):
        return None

    quantifier = marker.head

    word = quantifier.lower_

    if word not in _IQ_B3A_QUANTIFIERS:
        return None

    if quantifier.dep_ not in {
        "amod", "det", "nummod"
    }:
        return None

    if quantifier.i != marker.i + 1:
        return None

    noun = quantifier.head

    if noun.pos_ not in {"NOUN", "PROPN"}:
        return None

    if noun.i <= quantifier.i:
        return None

    phrase_role = _IQ_B3A_NOUN_ROLES.get(
        noun.dep_
    )

    if phrase_role is None:
        return None

    root = noun.head

    if root.pos_ not in PREDICATE_POS:
        return None

    if not _iq_finite(root):
        return None

    if root.dep_ not in {
        "ccomp", "csubj", "csubjpass"
    }:
        return None

    matrix = root.head

    if matrix.i == root.i:
        return None

    if not all(
        sent.start <= token.i < sent.end
        for token in (
            marker, quantifier,
            noun, root, matrix
        )
    ):
        return None

    subjects = _iq_subjects(root)

    if not subjects:
        return None

    phrase_tokens = _iq_clause_tokens(
        noun, sent, marker
    )

    if not phrase_tokens:
        return None

    phrase_selected = {
        token.i for token in phrase_tokens
    }

    if (
        quantifier.i not in phrase_selected
        or noun.i not in phrase_selected
        or root.i in phrase_selected
        or matrix.i in phrase_selected
    ):
        return None

    if phrase_role == "S":

        if not any(
            subject.i == noun.i
            for subject in subjects
        ):
            return None

    else:

        if not any(
            subject.i > phrase_tokens[-1].i
            and subject.i not in phrase_selected
            for subject in subjects
        ):
            return None

    tokens = _iq_clause_tokens(
        root, sent, marker
    )

    if not tokens:
        return None

    selected = {
        token.i for token in tokens
    }

    if (
        not phrase_selected.issubset(selected)
        or root.i not in selected
        or matrix.i in selected
    ):
        return None

    result = _iq_classify(
        root, matrix, marker
    )

    if result is None:
        return None

    role, kind, ambiguous, evidence = result

    interpretations = [
        "embedded_interrogative"
    ]

    if ambiguous:
        interpretations.append(
            "embedded_exclamative"
        )

    return {

        "interrogativeWord": marker.text,

        "interrogativeTokenIndex":
            marker.i - sent.start,

        "clauseType": kind,

        "clauseRole": role,

        "interrogativeRole": "M",

        "semanticType":
            _IQ_B3A_QUANTIFIERS[word],

        "clauseText":
            sent.doc[
                tokens[0].i:tokens[-1].i + 1
            ].text,

        "clauseTokenIndices": [
            token.i - sent.start
            for token in tokens
        ],

        "clauseHead": root.text,

        "clauseHeadTokenIndex":
            root.i - sent.start,

        "governor": quantifier.text,

        "governorTokenIndex":
            quantifier.i - sent.start,

        "matrixPredicate": matrix.text,

        "matrixPredicateTokenIndex":
            matrix.i - sent.start,

        "matrixLemma": matrix.lemma_.lower(),

        "interrogativePhrase": {

            "text":
                sent.doc[
                    phrase_tokens[0].i:
                    phrase_tokens[-1].i + 1
                ].text,

            "tokenIndices": [
                token.i - sent.start
                for token in phrase_tokens
            ],

            "role": phrase_role,

            "head": noun.text,

            "headTokenIndex":
                noun.i - sent.start,

            "type": "noun_phrase",

        },

        "modifiedWord": quantifier.text,

        "modifiedTokenIndex":
            quantifier.i - sent.start,

        "phraseGovernor": root.text,

        "phraseGovernorTokenIndex":
            root.i - sent.start,

        "quantifier": quantifier.text,

        "quantifierTokenIndex":
            quantifier.i - sent.start,

        "quantifiedNoun": noun.text,

        "quantifiedNounTokenIndex":
            noun.i - sent.start,

        "quantityType":
            _IQ_B3A_QUANTIFIERS[word],

        "phraseDependency": noun.dep_,

        "interpretationCandidates":
            interpretations,

        "ambiguity":
            "possible" if ambiguous
            else "single_candidate",

        "certainty": "candidate",

        "evidence": [
            "wh_adverb",
            "quantity_interrogative",
            "explicit_quantified_noun",
            "finite_clause",
            "explicit_subject",
            noun.dep_,
            root.dep_,
        ] + evidence,

    }


def analyze_interrogatives(sent):

    records = _IQ_B3A_BASE_ANALYZER(sent)

    existing_indices = {
        record["interrogativeTokenIndex"]
        for record in records
    }

    for marker in sent:

        index = marker.i - sent.start

        if index in existing_indices:
            continue

        record = _iq_b3a_analyze_quantity(
            marker, sent
        )

        if record is not None:

            records.append(record)
            existing_indices.add(index)

    return sorted(
        records,
        key=lambda record:
            record["interrogativeTokenIndex"]
    )


INTERROGATIVE_RULE_VERSION = "4.3.3e3b3a"

# ============================================================
# 4.3.3e3b3b: Standalone quantity interrogatives
# ============================================================

_IQ_B3B_BASE_ANALYZER = analyze_interrogatives

_IQ_B3B_QUANTIFIERS = {
    "many": "count",
    "much": "quantity",
}

_IQ_B3B_ROLES = {
    "nsubj": "S",
    "nsubjpass": "S",
    "dobj": "O",
    "obj": "O",
}

_IQ_B3B_DEFERRED_MEASURE_VERBS = {
    "cost",
    "weigh",
    "measure",
    "earn",
    "spend",
    "pay",
    "charge",
}


def _iq_b3b_analyze_quantity(marker, sent):

    if (
        marker.lower_ != "how"
        or marker.tag_ != "WRB"
        or marker.dep_ != "advmod"
    ):
        return None

    quantifier = marker.head

    word = quantifier.lower_

    if word not in _IQ_B3B_QUANTIFIERS:
        return None

    if quantifier.i != marker.i + 1:
        return None

    if quantifier.pos_ not in {
        "ADJ", "PRON", "DET", "NUM"
    }:
        return None

    phrase_role = _IQ_B3B_ROLES.get(
        quantifier.dep_
    )

    if phrase_role is None:
        return None

    root = quantifier.head

    if root.pos_ not in PREDICATE_POS:
        return None

    if not _iq_finite(root):
        return None

    if root.dep_ not in {
        "ccomp", "csubj", "csubjpass"
    }:
        return None

    if (
        word == "much"
        and root.lemma_.lower()
        in _IQ_B3B_DEFERRED_MEASURE_VERBS
    ):
        return None

    matrix = root.head

    if matrix.i == root.i:
        return None

    if not all(
        sent.start <= token.i < sent.end
        for token in (
            marker, quantifier, root, matrix
        )
    ):
        return None

    phrase_tokens = sorted(
        quantifier.subtree,
        key=lambda token: token.i
    )

    if [
        token.i for token in phrase_tokens
    ] != [marker.i, quantifier.i]:
        return None

    subjects = _iq_subjects(root)

    if not subjects:
        return None

    if phrase_role == "S":

        if not any(
            subject.i == quantifier.i
            for subject in subjects
        ):
            return None

    else:

        if not any(
            subject.i > quantifier.i
            for subject in subjects
        ):
            return None

    tokens = _iq_clause_tokens(
        root, sent, marker
    )

    if not tokens:
        return None

    selected = {
        token.i for token in tokens
    }

    if (
        quantifier.i not in selected
        or root.i not in selected
        or matrix.i in selected
    ):
        return None

    result = _iq_classify(
        root, matrix, marker
    )

    if result is None:
        return None

    role, kind, ambiguous, evidence = result

    interpretations = [
        "embedded_interrogative"
    ]

    if ambiguous:
        interpretations.append(
            "embedded_exclamative"
        )

    return {

        "interrogativeWord": marker.text,

        "interrogativeTokenIndex":
            marker.i - sent.start,

        "clauseType": kind,

        "clauseRole": role,

        "interrogativeRole": "M",

        "semanticType":
            _IQ_B3B_QUANTIFIERS[word],

        "clauseText":
            sent.doc[
                tokens[0].i:tokens[-1].i + 1
            ].text,

        "clauseTokenIndices": [
            token.i - sent.start
            for token in tokens
        ],

        "clauseHead": root.text,

        "clauseHeadTokenIndex":
            root.i - sent.start,

        "governor": quantifier.text,

        "governorTokenIndex":
            quantifier.i - sent.start,

        "matrixPredicate": matrix.text,

        "matrixPredicateTokenIndex":
            matrix.i - sent.start,

        "matrixLemma": matrix.lemma_.lower(),

        "interrogativePhrase": {

            "text":
                sent.doc[
                    marker.i:quantifier.i + 1
                ].text,

            "tokenIndices": [
                marker.i - sent.start,
                quantifier.i - sent.start,
            ],

            "role": phrase_role,

            "head": quantifier.text,

            "headTokenIndex":
                quantifier.i - sent.start,

            "type": "standalone_quantity_phrase",

        },

        "modifiedWord": quantifier.text,

        "modifiedTokenIndex":
            quantifier.i - sent.start,

        "phraseGovernor": root.text,

        "phraseGovernorTokenIndex":
            root.i - sent.start,

        "quantifier": quantifier.text,

        "quantifierTokenIndex":
            quantifier.i - sent.start,

        "quantifiedNoun": None,

        "quantifiedNounTokenIndex": None,

        "quantityType":
            _IQ_B3B_QUANTIFIERS[word],

        "explicitQuantifiedNoun": False,

        "phraseDependency": quantifier.dep_,

        "interpretationCandidates":
            interpretations,

        "ambiguity":
            "possible" if ambiguous
            else "single_candidate",

        "certainty": "candidate",

        "evidence": [
            "wh_adverb",
            "quantity_interrogative",
            "standalone_quantifier",
            "finite_clause",
            "explicit_subject",
            quantifier.dep_,
            root.dep_,
        ] + evidence,

    }


def analyze_interrogatives(sent):

    records = _IQ_B3B_BASE_ANALYZER(sent)

    existing_indices = {
        record["interrogativeTokenIndex"]
        for record in records
    }

    for marker in sent:

        index = marker.i - sent.start

        if index in existing_indices:
            continue

        record = _iq_b3b_analyze_quantity(
            marker, sent
        )

        if record is not None:

            records.append(record)
            existing_indices.add(index)

    return sorted(
        records,
        key=lambda record:
            record["interrogativeTokenIndex"]
    )


INTERROGATIVE_RULE_VERSION = "4.3.3e3b3b"

# ============================================================
# 4.3.3e3b3c1: Price and weight measure complements
# ============================================================

_IQ_B3C1_BASE_ANALYZER = analyze_interrogatives

_IQ_B3C1_MEASURE_TYPES = {
    "cost": "price",
    "weigh": "weight",
}


def _iq_b3c1_analyze_measure(marker, sent):

    if (
        marker.lower_ != "how"
        or marker.tag_ != "WRB"
        or marker.dep_ != "advmod"
    ):
        return None

    quantifier = marker.head

    if quantifier.lower_ != "much":
        return None

    if quantifier.i != marker.i + 1:
        return None

    if quantifier.pos_ not in {
        "ADJ", "ADV", "PRON", "DET", "NUM"
    }:
        return None

    if quantifier.dep_ not in {
        "dobj", "obj", "advmod", "npadvmod"
    }:
        return None

    root = quantifier.head

    if root.pos_ not in PREDICATE_POS:
        return None

    semantic = _IQ_B3C1_MEASURE_TYPES.get(
        root.lemma_.lower()
    )

    if semantic is None:
        return None

    if not _iq_finite(root):
        return None

    if root.dep_ not in {
        "ccomp", "csubj", "csubjpass"
    }:
        return None

    matrix = root.head

    if matrix.i == root.i:
        return None

    if not all(
        sent.start <= token.i < sent.end
        for token in (
            marker, quantifier, root, matrix
        )
    ):
        return None

    subjects = _iq_subjects(root)

    if not subjects:
        return None

    if not any(
        subject.i > quantifier.i
        for subject in subjects
    ):
        return None

    if any(
        child.dep_ == "auxpass"
        for child in root.children
    ):
        return None

    if any(
        child.dep_ in {"dobj", "obj"}
        and child.i != quantifier.i
        for child in root.children
    ):
        return None

    phrase_tokens = sorted(
        quantifier.subtree,
        key=lambda token: token.i
    )

    if [
        token.i for token in phrase_tokens
    ] != [marker.i, quantifier.i]:
        return None

    tokens = _iq_clause_tokens(
        root, sent, marker
    )

    if not tokens:
        return None

    selected = {
        token.i for token in tokens
    }

    if (
        quantifier.i not in selected
        or root.i not in selected
        or matrix.i in selected
    ):
        return None

    result = _iq_classify(
        root, matrix, marker
    )

    if result is None:
        return None

    role, kind, ambiguous, evidence = result

    interpretations = [
        "embedded_interrogative"
    ]

    if ambiguous:
        interpretations.append(
            "embedded_exclamative"
        )

    return {

        "interrogativeWord": marker.text,

        "interrogativeTokenIndex":
            marker.i - sent.start,

        "clauseType": kind,

        "clauseRole": role,

        "interrogativeRole": "M",

        "semanticType": semantic,

        "clauseText":
            sent.doc[
                tokens[0].i:tokens[-1].i + 1
            ].text,

        "clauseTokenIndices": [
            token.i - sent.start
            for token in tokens
        ],

        "clauseHead": root.text,

        "clauseHeadTokenIndex":
            root.i - sent.start,

        "governor": quantifier.text,

        "governorTokenIndex":
            quantifier.i - sent.start,

        "matrixPredicate": matrix.text,

        "matrixPredicateTokenIndex":
            matrix.i - sent.start,

        "matrixLemma": matrix.lemma_.lower(),

        "interrogativePhrase": {

            "text":
                sent.doc[
                    marker.i:quantifier.i + 1
                ].text,

            "tokenIndices": [
                marker.i - sent.start,
                quantifier.i - sent.start,
            ],

            "role": "M",

            "head": quantifier.text,

            "headTokenIndex":
                quantifier.i - sent.start,

            "type": "measure_quantity_phrase",

            "grammaticalFunction":
                "measure_complement",

        },

        "modifiedWord": quantifier.text,

        "modifiedTokenIndex":
            quantifier.i - sent.start,

        "phraseGovernor": root.text,

        "phraseGovernorTokenIndex":
            root.i - sent.start,

        "quantifier": quantifier.text,

        "quantifierTokenIndex":
            quantifier.i - sent.start,

        "quantifiedNoun": None,

        "quantifiedNounTokenIndex": None,

        "explicitQuantifiedNoun": False,

        "quantityType": "quantity",

        "phraseDependency": quantifier.dep_,

        "grammaticalFunction":
            "measure_complement",

        "measureComplement": True,

        "semanticTypeCandidates": [
            semantic
        ],

        "semanticAmbiguity":
            "single_candidate",

        "semanticResolved": False,

        "semanticEvidence": [
            "measure_predicate",
            "predicate_lemma:" + root.lemma_.lower(),
            "standalone_how_much",
        ],

        "interpretationCandidates":
            interpretations,

        "ambiguity":
            "possible" if ambiguous
            else "single_candidate",

        "certainty": "candidate",

        "evidence": [
            "wh_adverb",
            "quantity_interrogative",
            "measure_complement",
            "finite_clause",
            "explicit_subject",
            quantifier.dep_,
            root.dep_,
        ] + evidence,

    }


def analyze_interrogatives(sent):

    records = _IQ_B3C1_BASE_ANALYZER(sent)

    existing_indices = {
        record["interrogativeTokenIndex"]
        for record in records
    }

    for marker in sent:

        index = marker.i - sent.start

        if index in existing_indices:
            continue

        record = _iq_b3c1_analyze_measure(
            marker, sent
        )

        if record is not None:

            records.append(record)
            existing_indices.add(index)

    return sorted(
        records,
        key=lambda record:
            record["interrogativeTokenIndex"]
    )


INTERROGATIVE_RULE_VERSION = "4.3.3e3b3c1"

# ============================================================
# 4.3.3e3b3c2: Financial quantity interrogatives
# ============================================================

_IQ_B3C2_BASE_ANALYZER = analyze_interrogatives

_IQ_B3C2_NEW_VERBS = {
    "earn",
    "spend",
    "pay",
    "charge",
}

_IQ_B3C2_SEMANTICS = {
    "earn": ("money", "quantity"),
    "spend": ("money", "time", "quantity"),
    "pay": ("money",),
    "charge": ("money", "quantity"),
    "owe": ("money", "quantity"),
    "make": ("money", "quantity"),
    "save": ("money", "time", "quantity"),
    "borrow": ("money", "quantity"),
    "invest": ("money", "time", "quantity"),
}


def _iq_b3c2_analyze_financial(marker, sent):

    if (
        marker.lower_ != "how"
        or marker.tag_ != "WRB"
        or marker.dep_ != "advmod"
    ):
        return None

    quantifier = marker.head

    if (
        quantifier.lower_ != "much"
        or quantifier.i != marker.i + 1
        or quantifier.dep_ not in {"dobj", "obj"}
    ):
        return None

    root = quantifier.head

    lemma = root.lemma_.lower()

    if lemma not in _IQ_B3C2_NEW_VERBS:
        return None

    if any(
        child.dep_ in {"dobj", "obj"}
        and child.i != quantifier.i
        for child in root.children
    ):
        return None

    # Reuse the validated standalone quantity rule.
    # The copied function receives a private globals dictionary.

    record = _IQ_B3C2_QUANTITY_ANALYZER(
        marker, sent
    )

    if record is None:
        return None

    if record["interrogativePhrase"]["role"] != "O":
        return None

    return record


def _iq_b3c2_enrich(record, sent):

    phrase = record.get(
        "interrogativePhrase", {}
    )

    if (
        phrase.get("type")
        != "standalone_quantity_phrase"
        or phrase.get("role") != "O"
        or record.get("quantifier", "").lower()
        != "much"
    ):
        return record

    root = sent[
        record["clauseHeadTokenIndex"]
    ]

    lemma = root.lemma_.lower()

    candidates = _IQ_B3C2_SEMANTICS.get(
        lemma
    )

    if candidates is None:
        return record

    candidates = list(candidates)

    preferred = (
        "money"
        if lemma in {
            "earn", "pay", "charge", "owe"
        }
        else "quantity"
    )

    evidence = [
        "financial_quantity_candidate",
        "predicate_lemma:" + lemma,
        "standalone_quantity_object",
    ]

    result = dict(record)

    result.update({

        "semanticTypePreferred":
            preferred,

        "semanticTypeCandidates":
            candidates,

        "semanticAmbiguity":
            "possible"
            if len(candidates) > 1
            else "single_candidate",

        "semanticResolved": False,

        "semanticEvidence":
            evidence,

        "financialQuantityCandidate":
            True,

        "financialPredicate":
            root.text,

        "financialPredicateTokenIndex":
            root.i - sent.start,

        "financialPredicateLemma":
            lemma,

    })

    return result


# Copy the existing function without changing its global rules.

from types import FunctionType as _IQ_B3C2_FunctionType

_IQ_B3C2_PRIVATE_GLOBALS = dict(
    _iq_b3b_analyze_quantity.__globals__
)

_IQ_B3C2_PRIVATE_GLOBALS[
    "_IQ_B3B_DEFERRED_MEASURE_VERBS"
] = (
    _IQ_B3B_DEFERRED_MEASURE_VERBS
    - _IQ_B3C2_NEW_VERBS
)

_IQ_B3C2_QUANTITY_ANALYZER = (
    _IQ_B3C2_FunctionType(
        _iq_b3b_analyze_quantity.__code__,
        _IQ_B3C2_PRIVATE_GLOBALS,
        "_iq_b3c2_quantity_analyzer"
    )
)


def analyze_interrogatives(sent):

    records = _IQ_B3C2_BASE_ANALYZER(sent)

    existing_indices = {
        record["interrogativeTokenIndex"]
        for record in records
    }

    for marker in sent:

        index = marker.i - sent.start

        if index in existing_indices:
            continue

        record = _iq_b3c2_analyze_financial(
            marker, sent
        )

        if record is not None:

            records.append(record)

            existing_indices.add(index)

    records = [
        _iq_b3c2_enrich(record, sent)
        for record in records
    ]

    return sorted(
        records,
        key=lambda record:
            record["interrogativeTokenIndex"]
    )


INTERROGATIVE_RULE_VERSION = "4.3.3e3b3c2"

# ============================================================
# 4.3.3e3b3c3: Verbal degree interrogatives
# ============================================================

_IQ_B3C3_BASE_ANALYZER = analyze_interrogatives

_IQ_B3C3_DEGREE_VERBS = {
    "love",
    "like",
    "hate",
    "care",
    "matter",
    "enjoy",
    "suffer",
    "miss",
    "hurt",
    "disagree",
    "agree",
    "appreciate",
    "affect",
    "admire",
    "respect",
    "value",
    "regret",
    "fear",
    "worry",
    "depend",
    "differ",
    "trust",
}


def _iq_b3c3_analyze_degree(marker, sent):

    if (
        marker.lower_ != "how"
        or marker.tag_ != "WRB"
        or marker.dep_ != "advmod"
    ):
        return None

    quantifier = marker.head

    if quantifier.lower_ != "much":
        return None

    if quantifier.i != marker.i + 1:
        return None

    if quantifier.pos_ not in {
        "ADV", "ADJ", "PRON", "DET", "NUM"
    }:
        return None

    if quantifier.dep_ not in {
        "advmod", "npadvmod"
    }:
        return None

    root = quantifier.head

    if root.pos_ not in PREDICATE_POS:
        return None

    lemma = root.lemma_.lower()

    if lemma not in _IQ_B3C3_DEGREE_VERBS:
        return None

    if not _iq_finite(root):
        return None

    if root.dep_ not in {
        "ccomp", "csubj", "csubjpass"
    }:
        return None

    matrix = root.head

    if matrix.i == root.i:
        return None

    if not all(
        sent.start <= token.i < sent.end
        for token in (
            marker, quantifier, root, matrix
        )
    ):
        return None

    subjects = _iq_subjects(root)

    if not subjects:
        return None

    if not any(
        subject.i > quantifier.i
        for subject in subjects
    ):
        return None

    phrase_tokens = sorted(
        quantifier.subtree,
        key=lambda token: token.i
    )

    if [
        token.i for token in phrase_tokens
    ] != [marker.i, quantifier.i]:
        return None

    tokens = _iq_clause_tokens(
        root, sent, marker
    )

    if not tokens:
        return None

    selected = {
        token.i for token in tokens
    }

    if (
        quantifier.i not in selected
        or root.i not in selected
        or matrix.i in selected
    ):
        return None

    result = _iq_classify(
        root, matrix, marker
    )

    if result is None:
        return None

    role, kind, ambiguous, evidence = result

    interpretations = [
        "embedded_interrogative"
    ]

    if ambiguous:
        interpretations.append(
            "embedded_exclamative"
        )

    return {

        "interrogativeWord": marker.text,

        "interrogativeTokenIndex":
            marker.i - sent.start,

        "clauseType": kind,

        "clauseRole": role,

        "interrogativeRole": "M",

        "semanticType": "degree",

        "clauseText":
            sent.doc[
                tokens[0].i:tokens[-1].i + 1
            ].text,

        "clauseTokenIndices": [
            token.i - sent.start
            for token in tokens
        ],

        "clauseHead": root.text,

        "clauseHeadTokenIndex":
            root.i - sent.start,

        "governor": quantifier.text,

        "governorTokenIndex":
            quantifier.i - sent.start,

        "matrixPredicate": matrix.text,

        "matrixPredicateTokenIndex":
            matrix.i - sent.start,

        "matrixLemma": matrix.lemma_.lower(),

        "interrogativePhrase": {

            "text":
                sent.doc[
                    marker.i:quantifier.i + 1
                ].text,

            "tokenIndices": [
                marker.i - sent.start,
                quantifier.i - sent.start,
            ],

            "role": "M",

            "head": quantifier.text,

            "headTokenIndex":
                quantifier.i - sent.start,

            "type": "verbal_degree_phrase",

            "grammaticalFunction":
                "degree_modifier",

        },

        "modifiedWord": quantifier.text,

        "modifiedTokenIndex":
            quantifier.i - sent.start,

        "phraseGovernor": root.text,

        "phraseGovernorTokenIndex":
            root.i - sent.start,

        "degreePredicate": root.text,

        "degreePredicateTokenIndex":
            root.i - sent.start,

        "degreePredicateLemma": lemma,

        "degreeModifier": True,

        "phraseDependency": quantifier.dep_,

        "grammaticalFunction":
            "degree_modifier",

        "semanticTypePreferred": "degree",

        "semanticTypeCandidates": [
            "degree"
        ],

        "semanticAmbiguity":
            "single_candidate",

        "semanticResolved": False,

        "semanticEvidence": [
            "verbal_degree_candidate",
            "predicate_lemma:" + lemma,
            "adverbial_how_much",
        ],

        "interpretationCandidates":
            interpretations,

        "ambiguity":
            "possible" if ambiguous
            else "single_candidate",

        "certainty": "candidate",

        "evidence": [
            "wh_adverb",
            "verbal_degree",
            "degree_modifier",
            "finite_clause",
            "explicit_subject",
            quantifier.dep_,
            root.dep_,
        ] + evidence,

    }


def analyze_interrogatives(sent):

    records = _IQ_B3C3_BASE_ANALYZER(sent)

    existing_indices = {
        record["interrogativeTokenIndex"]
        for record in records
    }

    for marker in sent:

        index = marker.i - sent.start

        if index in existing_indices:
            continue

        record = _iq_b3c3_analyze_degree(
            marker, sent
        )

        if record is not None:

            records.append(record)
            existing_indices.add(index)

    return sorted(
        records,
        key=lambda record:
            record["interrogativeTokenIndex"]
    )


INTERROGATIVE_RULE_VERSION = "4.3.3e3b3c3"

# ============================================================
# 4.3.3e3b3c4: Change amount interrogatives
# ============================================================

_IQ_B3C4_BASE_ANALYZER = analyze_interrogatives

_IQ_B3C4_DIRECTIONS = {

    "increase": "increase",
    "rise": "increase",
    "grow": "increase",
    "expand": "increase",

    "decrease": "decrease",
    "fall": "decrease",
    "shrink": "decrease",
    "decline": "decrease",
    "reduce": "decrease",
    "drop": "decrease",

    "improve": "improvement",
    "worsen": "deterioration",

    "change": "unspecified",
    "vary": "unspecified",
    "fluctuate": "unspecified",

}


from types import FunctionType as _IQ_B3C4_FunctionType

_IQ_B3C4_PRIVATE_GLOBALS = dict(
    _iq_b3c3_analyze_degree.__globals__
)

_IQ_B3C4_PRIVATE_GLOBALS[
    "_IQ_B3C3_DEGREE_VERBS"
] = set(_IQ_B3C4_DIRECTIONS)

_IQ_B3C4_CHANGE_ANALYZER = (
    _IQ_B3C4_FunctionType(
        _iq_b3c3_analyze_degree.__code__,
        _IQ_B3C4_PRIVATE_GLOBALS,
        "_iq_b3c4_change_analyzer"
    )
)


def _iq_b3c4_analyze_change(marker, sent):

    record = _IQ_B3C4_CHANGE_ANALYZER(
        marker, sent
    )

    if record is None:
        return None

    lemma = record["degreePredicateLemma"]

    direction = _IQ_B3C4_DIRECTIONS.get(
        lemma
    )

    if direction is None:
        return None

    result = dict(record)

    phrase = dict(
        record["interrogativePhrase"]
    )

    phrase.update({

        "type": "change_amount_phrase",

        "grammaticalFunction":
            "change_amount_modifier",

    })

    result["interrogativePhrase"] = phrase

    for key in (
        "degreePredicate",
        "degreePredicateTokenIndex",
        "degreePredicateLemma",
        "degreeModifier",
    ):

        result.pop(key, None)

    result.update({

        "semanticType": "change_amount",

        "semanticTypePreferred":
            "change_amount",

        "semanticTypeCandidates": [
            "change_amount"
        ],

        "semanticAmbiguity":
            "single_candidate",

        "semanticResolved": False,

        "semanticEvidence": [
            "change_amount_candidate",
            "predicate_lemma:" + lemma,
            "change_direction:" + direction,
            "adverbial_how_much",
        ],

        "grammaticalFunction":
            "change_amount_modifier",

        "changeAmountModifier": True,

        "changeDirection": direction,

        "changePredicate":
            record["degreePredicate"],

        "changePredicateTokenIndex":
            record["degreePredicateTokenIndex"],

        "changePredicateLemma": lemma,

    })

    replacements = {
        "verbal_degree": "change_amount",
        "degree_modifier": "change_amount_modifier",
    }

    result["evidence"] = [
        replacements.get(item, item)
        for item in record["evidence"]
    ]

    return result


def analyze_interrogatives(sent):

    records = _IQ_B3C4_BASE_ANALYZER(sent)

    existing_indices = {
        record["interrogativeTokenIndex"]
        for record in records
    }

    for marker in sent:

        index = marker.i - sent.start

        if index in existing_indices:
            continue

        record = _iq_b3c4_analyze_change(
            marker, sent
        )

        if record is not None:

            records.append(record)

            existing_indices.add(index)

    return sorted(
        records,
        key=lambda record:
            record["interrogativeTokenIndex"]
    )


INTERROGATIVE_RULE_VERSION = "4.3.3e3b3c4"

# ============================================================
# 4.3.3e3b3c4a: Recover misparsed change amount modifiers
# ============================================================

_IQ_B3C4A_BASE_ANALYZER = analyze_interrogatives

_IQ_B3C4A_INTRANSITIVE_VERBS = {
    "rise",
    "fall",
    "fluctuate",
    "decline",
    "shrink",
    "grow",
}

_IQ_B3C4A_ALTERNATING_VERBS = {
    "increase",
    "decrease",
    "change",
    "expand",
    "drop",
    "vary",
    "improve",
    "worsen",
}

_IQ_B3C4A_SCALAR_SUBJECTS = {
    "price",
    "temperature",
    "pressure",
    "population",
    "level",
    "rate",
    "speed",
    "height",
    "width",
    "length",
    "weight",
    "cost",
    "value",
    "size",
    "volume",
    "amount",
    "number",
    "density",
    "frequency",
    "concentration",
    "percentage",
    "distance",
    "demand",
    "supply",
    "revenue",
    "profit",
    "sales",
}


def _iq_b3c4a_recover(marker, sent):

    if (
        marker.lower_ != "how"
        or marker.tag_ != "WRB"
        or marker.dep_ != "advmod"
    ):
        return None

    much = marker.head

    if (
        much.lower_ != "much"
        or much.i != marker.i + 1
        or much.dep_ not in {"dobj", "obj"}
        or much.pos_ != "ADV"
    ):
        return None

    root = much.head

    lemma = root.lemma_.lower()

    if lemma not in _IQ_B3C4_DIRECTIONS:
        return None

    subjects = _iq_subjects(root)

    if len(subjects) != 1:
        return None

    subject = subjects[0]

    if subject.dep_ != "nsubj":
        return None

    if any(
        child.dep_ in {"auxpass", "nsubjpass"}
        for child in root.children
    ):
        return None

    if any(
        child.dep_ in {"dobj", "obj"}
        and child.i != much.i
        for child in root.children
    ):
        return None

    if lemma in _IQ_B3C4A_INTRANSITIVE_VERBS:
        reason = "intransitive_change_candidate"

    elif (
        lemma in _IQ_B3C4A_ALTERNATING_VERBS
        and subject.lemma_.lower()
        in _IQ_B3C4A_SCALAR_SUBJECTS
    ):
        reason = "scalar_subject_change_candidate"

    else:
        return None

    # Use a copied document to preserve the original parse.

    copied_doc = sent.doc.copy()

    copied_doc[much.i].dep_ = "advmod"

    copied_sent = copied_doc[sent.start:sent.end]

    copied_marker = copied_doc[marker.i]

    record = _iq_b3c4_analyze_change(
        copied_marker,
        copied_sent
    )

    if record is None:
        return None

    result = dict(record)

    result["phraseDependency"] = much.dep_

    result["normalizedPhraseDependency"] = "advmod"

    result["dependencyRecovered"] = True

    result["dependencyRecoveryReason"] = reason

    result["evidence"] = list(
        record["evidence"]
    ) + [
        "dependency_recovery",
        "original_dependency:" + much.dep_,
        "normalized_dependency:advmod",
        reason,
    ]

    return result


def analyze_interrogatives(sent):

    records = _IQ_B3C4A_BASE_ANALYZER(sent)

    existing_indices = {
        record["interrogativeTokenIndex"]
        for record in records
    }

    for marker in sent:

        index = marker.i - sent.start

        if index in existing_indices:
            continue

        record = _iq_b3c4a_recover(
            marker, sent
        )

        if record is not None:

            records.append(record)

            existing_indices.add(index)

    return sorted(
        records,
        key=lambda record:
            record["interrogativeTokenIndex"]
    )


INTERROGATIVE_RULE_VERSION = "4.3.3e3b3c4a"

# ============================================================
# 4.3.3e3b3c5: Contextual quantity semantics
# ============================================================

_IQ_B3C5_BASE_ANALYZER = analyze_interrogatives

_IQ_B3C5_NOUN_TYPES = {

    "money": ("money",),
    "cash": ("money",),
    "income": ("money",),
    "revenue": ("money",),
    "profit": ("money",),

    "time": ("duration",),
    "weight": ("weight",),
    "mass": ("weight",),

    "water": ("volume", "quantity"),
    "milk": ("volume", "quantity"),
    "oil": ("volume", "quantity"),
    "fuel": ("volume", "quantity"),
    "liquid": ("volume", "quantity"),

    "energy": ("energy",),
    "electricity": ("energy", "quantity"),

    "information": ("information",),
    "data": ("information", "quantity"),

    "space": ("capacity", "quantity"),
    "storage": ("capacity", "quantity"),

    "distance": ("distance",),
    "food": ("quantity",),
    "material": ("quantity",),
}

_IQ_B3C5_CONTAINER_NOUNS = {

    "container",
    "tank",
    "bottle",
    "cup",
    "glass",
    "bucket",
    "box",
    "jar",
    "vessel",
    "reservoir",
    "bag",
    "can",
    "barrel",
}

_IQ_B3C5_STORAGE_NOUNS = {

    "disk",
    "drive",
    "memory",
    "device",
    "server",
}


def _iq_b3c5_enrich(record, sent):

    phrase = record.get(
        "interrogativePhrase", {}
    )

    if phrase.get("type") not in {
        "noun_phrase",
        "standalone_quantity_phrase",
    }:
        return record

    quantifier = record.get(
        "quantifier", ""
    ).lower()

    if quantifier not in {"many", "much"}:
        return record

    root = sent[
        record["clauseHeadTokenIndex"]
    ]

    lemma = root.lemma_.lower()

    noun_index = record.get(
        "quantifiedNounTokenIndex"
    )

    subjects = _iq_subjects(root)

    subject_lemmas = {
        subject.lemma_.lower()
        for subject in subjects
    }

    candidates = ["quantity"]

    preferred = "quantity"

    evidence = []

    source = "generic_quantity"

    if quantifier == "many":

        candidates = ["count"]

        preferred = "count"

        source = "quantifier"

        evidence.append("count_quantifier")

    elif noun_index is not None:

        noun = sent[noun_index]

        noun_lemma = noun.lemma_.lower()

        candidates = list(
            _IQ_B3C5_NOUN_TYPES.get(
                noun_lemma,
                ("quantity",)
            )
        )

        preferred = candidates[0]

        source = "explicit_noun"

        evidence.extend([
            "explicit_quantified_noun",
            "noun_lemma:" + noun_lemma,
        ])

    elif (
        phrase.get("role") == "O"
        and lemma in {"hold", "contain"}
        and subject_lemmas
        & _IQ_B3C5_CONTAINER_NOUNS
    ):

        if lemma == "hold":

            candidates = [
                "capacity",
                "content_amount",
                "quantity",
            ]

            preferred = "capacity"

        else:

            candidates = [
                "content_amount",
                "quantity",
            ]

            preferred = "content_amount"

        source = "predicate_subject"

        evidence.extend([
            "container_subject",
            "predicate_lemma:" + lemma,
        ])

    elif (
        phrase.get("role") == "O"
        and lemma in {"hold", "store", "contain"}
        and subject_lemmas
        & _IQ_B3C5_STORAGE_NOUNS
    ):

        candidates = [
            "capacity",
            "information",
            "quantity",
        ]

        preferred = "quantity"

        source = "predicate_subject"

        evidence.extend([
            "storage_subject",
            "predicate_lemma:" + lemma,
        ])

    elif record.get("financialQuantityCandidate"):

        candidates = list(
            record["semanticTypeCandidates"]
        )

        preferred = record[
            "semanticTypePreferred"
        ]

        source = "financial_predicate"

        evidence.extend([
            "existing_financial_candidates",
            "predicate_lemma:" + lemma,
        ])

    else:

        evidence.append("generic_quantity")

    result = dict(record)

    result.update({

        "contextSemanticTypePreferred":
            preferred,

        "contextSemanticTypeCandidates":
            candidates,

        "contextSemanticAmbiguity":
            "possible"
            if len(candidates) > 1
            else "single_candidate",

        "contextSemanticResolved":
            False,

        "contextSemanticSource":
            source,

        "contextSemanticEvidence":
            evidence,

        "contextQuantityEnriched":
            True,

    })

    return result


def analyze_interrogatives(sent):

    records = _IQ_B3C5_BASE_ANALYZER(sent)

    return [
        _iq_b3c5_enrich(record, sent)
        for record in records
    ]


INTERROGATIVE_RULE_VERSION = "4.3.3e3b3c5"

# ============================================================
# 4.3.3e3b3c6a: Context-sensitive dependency recovery
# ============================================================

_IQ_B3C6A_BASE_ANALYZER = analyze_interrogatives

_IQ_B3C6A_DEGREE_VERBS = {
    "suffer",
    "care",
    "matter",
    "disagree",
    "agree",
    "differ",
}

_IQ_B3C6A_PRONOUN_CHANGE_VERBS = {
    "increase",
    "decrease",
}


def _iq_b3c6a_recover(marker, sent, previous):

    if (
        marker.lower_ != "how"
        or marker.tag_ != "WRB"
        or marker.dep_ != "advmod"
    ):
        return None

    much = marker.head

    if (
        much.lower_ != "much"
        or much.i != marker.i + 1
        or much.dep_ not in {"dobj", "obj"}
        or much.pos_ not in {"ADV", "ADJ"}
    ):
        return None

    root = much.head

    lemma = root.lemma_.lower()

    if root.pos_ not in PREDICATE_POS:
        return None

    subjects = _iq_subjects(root)

    if len(subjects) != 1:
        return None

    subject = subjects[0]

    if subject.dep_ != "nsubj":
        return None

    if subject.i <= much.i:
        return None

    if any(
        child.dep_ in {"auxpass", "nsubjpass"}
        for child in root.children
    ):
        return None

    if any(
        child.dep_ in {"dobj", "obj", "dative"}
        and child.i != much.i
        for child in root.children
    ):
        return None

    if previous is not None:

        phrase = previous.get(
            "interrogativePhrase", {}
        )

        if (
            phrase.get("type")
            != "standalone_quantity_phrase"
            or phrase.get("role") != "O"
            or previous.get("quantifiedNoun") is not None
            or previous.get("financialQuantityCandidate")
        ):
            return None

    if (
        lemma in _IQ_B3C6A_DEGREE_VERBS
        and much.pos_ == "ADV"
        and previous is None
    ):

        analyzer = _iq_b3c3_analyze_degree

        reason = "verbal_degree_dependency_candidate"

    elif (
        lemma in _IQ_B3C6A_PRONOUN_CHANGE_VERBS
        and subject.lower_ == "it"
        and (
            previous is not None
            or much.pos_ == "ADV"
        )
    ):

        analyzer = _iq_b3c4_analyze_change

        reason = "pronoun_subject_change_candidate"

    else:

        return None

    copied_doc = sent.doc.copy()

    copied_doc[much.i].dep_ = "advmod"

    copied_sent = copied_doc[
        sent.start:sent.end
    ]

    record = analyzer(
        copied_doc[marker.i],
        copied_sent
    )

    if record is None:
        return None

    result = dict(record)

    result.update({

        "phraseDependency": much.dep_,

        "normalizedPhraseDependency": "advmod",

        "dependencyRecovered": True,

        "dependencyRecoveryReason": reason,

        "recoveryOriginalPOS": much.pos_,

        "recoveryOriginalTag": much.tag_,

        "recoveryResolved": False,

    })

    result["evidence"] = list(
        record["evidence"]
    ) + [
        "dependency_recovery",
        "original_dependency:" + much.dep_,
        "normalized_dependency:advmod",
        reason,
    ]

    if previous is not None:

        result["previousAnalysis"] = previous

        result["reclassifiedQuantity"] = True

        result["phraseRoleCandidates"] = [
            "M", "O"
        ]

        result["phraseRolePreferred"] = "M"

        result["phraseRoleResolved"] = False

    return result


def analyze_interrogatives(sent):

    records = _IQ_B3C6A_BASE_ANALYZER(sent)

    indexed = {
        record["interrogativeTokenIndex"]: record
        for record in records
    }

    for marker in sent:

        if marker.lower_ != "how":
            continue

        index = marker.i - sent.start

        previous = indexed.get(index)

        recovered = _iq_b3c6a_recover(
            marker,
            sent,
            previous
        )

        if recovered is not None:

            indexed[index] = recovered

    return sorted(
        indexed.values(),
        key=lambda record:
            record["interrogativeTokenIndex"]
    )


INTERROGATIVE_RULE_VERSION = "4.3.3e3b3c6a"

INTERROGATIVE_RULE_VERSION = "4.3.3e3b3c6b"

# ============================================================
# 4.3.3e3b3d1: Existential quantity interrogatives
# ============================================================

_IQ_B3D1_BASE_ANALYZER = analyze_interrogatives


def _iq_b3d1_analyze_existential(marker, sent):

    if (
        marker.lower_ != "how"
        or marker.tag_ != "WRB"
        or marker.dep_ != "advmod"
    ):
        return None

    quantifier = marker.head

    if (
        quantifier.lower_ not in {"many", "much"}
        or quantifier.i != marker.i + 1
    ):
        return None

    noun = None

    if (
        quantifier.dep_ in {"amod", "det", "nummod"}
        and quantifier.head.pos_ in {"NOUN", "PROPN"}
        and quantifier.head.i > quantifier.i
    ):

        noun = quantifier.head
        pivot = noun

        if pivot.dep_ not in {"attr", "nsubj"}:
            return None

        phrase_type = "noun_phrase"

    elif (
        quantifier.dep_ in {"attr", "acomp", "nsubj"}
        and quantifier.pos_ in {
            "ADJ", "PRON", "DET", "NUM", "ADV"
        }
    ):

        pivot = quantifier

        phrase_type = "standalone_quantity_phrase"

    else:

        return None

    root = pivot.head

    if (
        root.lemma_.lower() != "be"
        or root.pos_ not in PREDICATE_POS
        or root.dep_ not in {
            "ccomp", "csubj", "csubjpass"
        }
        or not _iq_finite(root)
    ):
        return None

    matrix = root.head

    if not (
        sent.start <= matrix.i < sent.end
        and matrix.i != root.i
    ):
        return None

    there_tokens = [
        child for child in root.children
        if (
            child.lower_ == "there"
            and child.dep_ == "expl"
            and child.tag_ == "EX"
        )
    ]

    if len(there_tokens) != 1:
        return None

    there = there_tokens[0]

    if any(
        child.dep_ in {"nsubj", "nsubjpass"}
        and child.i != pivot.i
        for child in root.children
    ):
        return None

    phrase_tokens = sorted(
        pivot.subtree,
        key=lambda t: t.i
    )

    pi = [t.i for t in phrase_tokens]

    if not pi or pi[0] != marker.i:
        return None

    if pi != list(range(pi[0], pi[-1] + 1)):
        return None

    if quantifier.i not in pi:
        return None

    if noun is None and pi != [
        marker.i, quantifier.i
    ]:
        return None

    if not (
        sent.start <= pi[0]
        and pi[-1] < there.i < root.i < sent.end
    ):
        return None

    if any(
        child.dep_ == "aux"
        and child.i < there.i
        for child in root.children
    ):
        return None

    clause_tokens = _iq_clause_tokens(
        root, sent, marker
    )

    if not clause_tokens:
        return None

    ci = [t.i for t in clause_tokens]

    if (
        not set(pi).issubset(ci)
        or there.i not in ci
        or root.i not in ci
        or matrix.i in ci
    ):
        return None

    classification = _iq_classify(
        root, matrix, marker
    )

    if classification is None:
        return None

    role, kind, ambiguous, evidence = classification

    def idx(token):

        return token.i - sent.start

    phrase_text = sent.doc[
        pi[0]:pi[-1] + 1
    ].text

    clause_text = sent.doc[
        ci[0]:ci[-1] + 1
    ].text

    semantic = (
        "count"
        if quantifier.lower_ == "many"
        else "quantity"
    )

    candidates = ["embedded_interrogative"]

    if ambiguous:

        candidates.append("embedded_exclamative")

    record = {

        "interrogativeWord": marker.text,
        "interrogativeTokenIndex": idx(marker),

        "clauseType": kind,
        "clauseRole": role,
        "interrogativeRole": "M",

        "semanticType": semantic,

        "clauseText": clause_text,

        "clauseTokenIndices": [
            i - sent.start for i in ci
        ],

        "clauseHead": root.text,
        "clauseHeadTokenIndex": idx(root),

        "governor": quantifier.text,
        "governorTokenIndex": idx(quantifier),

        "matrixPredicate": matrix.text,
        "matrixPredicateTokenIndex": idx(matrix),
        "matrixLemma": matrix.lemma_.lower(),

        "interrogativePhrase": {

            "text": phrase_text,

            "tokenIndices": [
                i - sent.start for i in pi
            ],

            "role": "S",

            "head": pivot.text,
            "headTokenIndex": idx(pivot),

            "type": phrase_type,

            "grammaticalFunction":
                "existential_pivot",

        },

        "modifiedWord": quantifier.text,
        "modifiedTokenIndex": idx(quantifier),

        "phraseGovernor": root.text,
        "phraseGovernorTokenIndex": idx(root),

        "quantifier": quantifier.text,
        "quantifierTokenIndex": idx(quantifier),

        "quantifiedNoun": (
            noun.text if noun is not None else None
        ),

        "quantifiedNounTokenIndex": (
            idx(noun) if noun is not None else None
        ),

        "explicitQuantifiedNoun": noun is not None,

        "quantityType": semantic,

        "phraseDependency": pivot.dep_,

        "grammaticalFunction":
            "existential_pivot",

        "existentialConstruction": True,

        "existentialThere": there.text,
        "existentialThereTokenIndex": idx(there),

        "existentialPredicate": root.text,
        "existentialPredicateTokenIndex": idx(root),

        "existentialPivot": phrase_text,

        "existentialPivotTokenIndices": [
            i - sent.start for i in pi
        ],

        "existentialPivotRole": "S",

        "existentialPivotHead": pivot.text,
        "existentialPivotHeadTokenIndex": idx(pivot),

        "existentialThereRole": "expletive",

        "existentialRoleConvention":
            "notional_subject",

        "interpretationCandidates": candidates,

        "ambiguity": (
            "possible"
            if ambiguous
            else "single_candidate"
        ),

        "certainty": "candidate",

        "evidence": [

            "wh_adverb",
            "quantity_interrogative",
            "existential_construction",
            "expletive_there",
            "existential_pivot",
            "finite_clause",
            "embedded_word_order",
            pivot.dep_,
            root.dep_,

        ] + list(evidence),

    }

    return _iq_b3c5_enrich(record, sent)


def analyze_interrogatives(sent):

    records = _IQ_B3D1_BASE_ANALYZER(sent)

    occupied = {
        r["interrogativeTokenIndex"]
        for r in records
    }

    for marker in sent:

        index = marker.i - sent.start

        if index in occupied:
            continue

        record = _iq_b3d1_analyze_existential(
            marker, sent
        )

        if record is not None:

            records.append(record)

            occupied.add(index)

    return sorted(
        records,
        key=lambda r:
            r["interrogativeTokenIndex"]
    )


INTERROGATIVE_RULE_VERSION = "4.3.3e3b3d1"

# ============================================================
# 4.3.3e3b3d1a4: Passive interrogative subject predicates
# ============================================================

_IQ_D1A4_BASE_SUBJECT_CONTEXT = _iq_subject_context

_IQ_D1A4_PASSIVE_PREDICATES = {

    "investigate",
    "examine",
    "verify",
    "confirm",
    "dispute",
    "debate",
    "discuss",
    "reveal",
    "discover",
    "clarify",

}


def _iq_subject_context(matrix):

    previous = _IQ_D1A4_BASE_SUBJECT_CONTEXT(
        matrix
    )

    if previous:

        return previous

    if matrix.lemma_.lower() not in (
        _IQ_D1A4_PASSIVE_PREDICATES
    ):

        return previous

    if matrix.pos_ != "VERB":

        return previous

    if matrix.tag_ != "VBN":

        return previous

    passive_auxiliaries = [

        child for child in matrix.children

        if (
            child.dep_ == "auxpass"
            and child.lemma_.lower() in {"be", "get"}
        )

    ]

    if not passive_auxiliaries:

        return previous

    subject_clauses = [

        child for child in matrix.children

        if (
            child.dep_ in {"csubj", "csubjpass"}
            and child.i < matrix.i
        )

    ]

    if len(subject_clauses) != 1:

        return previous

    subject = subject_clauses[0]

    tokens = sorted(
        subject.subtree,
        key=lambda t: t.i
    )

    if not tokens:

        return previous

    if tokens[0].lower_ not in {

        "how", "where", "when", "why",

    }:

        return previous

    if not _iq_finite(subject):

        return previous

    return True


INTERROGATIVE_RULE_VERSION = "4.3.3e3b3d1a4"

# ============================================================
# 4.3.3e3b3d1a5e: Subject interrogative context extension
# ============================================================

_IQ_D1A4_PASSIVE_PREDICATES.add("estimate")

INTERROGATIVE_RULE_VERSION = "4.3.3e3b3d1a5e"
