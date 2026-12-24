"""Conservative dependency recovery for interrogative subjects."""

from spacy.tokens import Doc

from analysis.interrogative_analysis import (
    analyze_interrogatives,
)

DEPENDENCY_RECOVERY_RULE_VERSION = "4.3.3e3b3d1a5b"

_FINITE_TAGS = {"VBD", "VBP", "VBZ", "MD"}

_PASSIVE_PREDICATES = {
    "know",
    "determine",
    "establish",
    "ascertain",
    "understand",
    "explain",
    "resolve",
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

_AUX_START = {
    "is", "are", "was", "were",
    "has", "have", "had",
    "will", "would",
    "can", "could",
    "may", "might",
    "must", "should", "shall",
}


def _finite(root):

    return (
        root.tag_ in _FINITE_TAGS
        or any(
            t.dep_ in {"aux", "auxpass", "cop"}
            and t.tag_ in _FINITE_TAGS
            for t in root.children
        )
    )


def _single_root(doc):

    roots = [
        t for t in doc
        if t.dep_ == "ROOT"
    ]

    if len(list(doc.sents)) != 1:
        return None

    if len(roots) != 1:
        return None

    return roots[0]


def _records(doc):

    return [
        r
        for sent in doc.sents
        for r in analyze_interrogatives(sent)
    ]


def _eligible(doc):

    if not 6 <= len(doc) <= 40:
        return False

    if "\n" in doc.text or "\r" in doc.text:
        return False

    if doc[0].lower_ != "how":
        return False

    if doc[1].lower_ not in {"many", "much"}:
        return False

    if doc[-1].text != ".":
        return False

    if any(
        t.is_punct or t.is_space
        for t in doc[:-1]
    ):
        return False

    if _records(doc):
        return False

    return True


def _existential_left(doc, root):

    if root.lemma_.lower() != "be":
        return False

    if root.pos_ not in {"VERB", "AUX"}:
        return False

    if not _finite(root):
        return False

    if root.i != len(doc) - 1:
        return False

    marker = doc[0]
    quantifier = doc[1]

    if (
        marker.tag_ != "WRB"
        or marker.dep_ != "advmod"
        or marker.head.i != quantifier.i
    ):
        return False

    there_tokens = [
        t for t in doc
        if t.lower_ == "there"
    ]

    if len(there_tokens) != 1:
        return False

    there = there_tokens[0]

    if (
        there.dep_ != "expl"
        or there.tag_ != "EX"
        or there.head.i != root.i
    ):
        return False

    if not quantifier.i < there.i < root.i:
        return False

    if any(
        t.dep_ in {"nsubj", "nsubjpass"}
        for t in root.children
    ):
        return False

    if any(
        t.dep_ in {"aux", "auxpass"}
        and t.i < there.i
        for t in root.children
    ):
        return False

    if there.i == 2:

        pivot = quantifier

        if pivot.dep_ not in {
            "attr", "acomp", "nsubj"
        }:
            return False

    else:

        pivot = quantifier.head

        if quantifier.dep_ not in {
            "amod", "det", "nummod"
        }:
            return False

        if pivot.pos_ not in {"NOUN", "PROPN"}:
            return False

        if pivot.dep_ not in {"attr", "nsubj"}:
            return False

    if pivot.head.i != root.i:
        return False

    phrase_indices = sorted(
        t.i for t in pivot.subtree
    )

    if phrase_indices != list(range(there.i)):
        return False

    return True


def _passive_right(doc, root):

    if root.lemma_.lower() not in _PASSIVE_PREDICATES:
        return False

    if root.pos_ != "VERB" or root.tag_ != "VBN":
        return False

    if root.i != len(doc) - 2:
        return False

    if not _finite(root):
        return False

    if doc[0].lower_ not in _AUX_START:
        return False

    if not any(
        t.dep_ == "auxpass"
        and t.lemma_.lower() == "be"
        for t in root.children
    ):
        return False

    if any(
        t.dep_ not in {
            "aux", "auxpass", "neg", "punct"
        }
        or t.head.i != root.i
        for t in doc
        if t.i != root.i
    ):
        return False

    return True


def _rebuild(original, left, right, left_root, right_root):

    offset = len(left)

    tokens = list(left) + list(right)

    if [t.text for t in tokens] != [
        t.text for t in original
    ]:
        return None

    matrix_index = offset + right_root.i

    heads = (
        [t.head.i for t in left]
        + [offset + t.head.i for t in right]
    )

    deps = [t.dep_ for t in tokens]

    heads[left_root.i] = matrix_index
    deps[left_root.i] = "csubj"

    heads[matrix_index] = matrix_index
    deps[matrix_index] = "ROOT"

    candidate = Doc(
        original.vocab,
        words=[t.text for t in original],
        spaces=[bool(t.whitespace_) for t in original],
        pos=[t.pos_ for t in tokens],
        tags=[t.tag_ for t in tokens],
        lemmas=[t.lemma_ for t in tokens],
        morphs=[str(t.morph) for t in tokens],
        heads=heads,
        deps=deps,
        sent_starts=[
            i == 0 for i in range(len(original))
        ],
    )

    if candidate.text != original.text:
        return None

    if [t.idx for t in candidate] != [
        t.idx for t in original
    ]:
        return None

    if len(list(candidate.sents)) != 1:
        return None

    if candidate[left_root.i].head.i != matrix_index:
        return None

    if sorted(
        t.i for t in candidate[left_root.i].subtree
    ) != list(range(offset)):
        return None

    return candidate


def recover_dependencies(nlp, doc):

    metadata = {
        "ruleVersion": DEPENDENCY_RECOVERY_RULE_VERSION,
        "repairCount": 0,
        "repairs": [],
        "rejectedCount": 0,
        "rejected": [],
    }

    if not _eligible(doc):
        return doc, metadata

    candidates = []

    for split in range(3, len(doc) - 2):

        if doc[split].lower_ not in _AUX_START:
            continue

        left_text = doc[:split].text
        right_text = doc[split:].text

        if "there" not in {
            t.lower_ for t in doc[:split]
        }:
            continue

        left = nlp(left_text)
        right = nlp(right_text)

        left_root = _single_root(left)
        right_root = _single_root(right)

        if left_root is None or right_root is None:
            continue

        if not _existential_left(left, left_root):
            continue

        if not _passive_right(right, right_root):
            continue

        candidate = _rebuild(
            doc, left, right, left_root, right_root
        )

        if candidate is None:
            continue

        records = _records(candidate)

        if len(records) != 1:
            continue

        record = records[0]

        if not (
            record.get("clauseRole") == "S"
            and record.get("existentialConstruction")
            and record.get("interrogativeTokenIndex") == 0
            and record.get("clauseTokenIndices")
                == list(range(split))
            and record.get("clauseHeadTokenIndex")
                == left_root.i
            and record.get("matrixPredicateTokenIndex")
                == split + right_root.i
        ):
            continue

        candidates.append((
            candidate,
            {
                "constructionType":
                    "existential_subject_dependency_recovery",
                "splitTokenIndex": split,
                "leftText": left_text,
                "rightText": right_text,
                "subjectRootTokenIndex": left_root.i,
                "matrixRootTokenIndex": split + right_root.i,
                "originalSentenceCount": len(list(doc.sents)),
                "finalSentenceCount": 1,
                "normalizedDependency": "csubj",
                "validation": "interrogative_subject_detected",
                "changes": [
                    {
                        "tokenIndex": old.i,
                        "text": old.text,
                        "originalHead": old.head.i,
                        "recoveredHead": new.head.i,
                        "originalDependency": old.dep_,
                        "recoveredDependency": new.dep_,
                        "originalPOS": old.pos_,
                        "recoveredPOS": new.pos_,
                        "originalTag": old.tag_,
                        "recoveredTag": new.tag_,
                        "originalLemma": old.lemma_,
                        "recoveredLemma": new.lemma_,
                    }
                    for old, new in zip(doc, candidate)
                    if (
                        old.head.i != new.head.i
                        or old.dep_ != new.dep_
                        or old.pos_ != new.pos_
                        or old.tag_ != new.tag_
                        or old.lemma_ != new.lemma_
                    )
                ],
            }
        ))

    if len(candidates) != 1:

        metadata["rejectedCount"] = 1

        metadata["rejected"].append({
            "reason": (
                "ambiguous_candidates"
                if candidates
                else "no_validated_candidate"
            ),
            "candidateCount": len(candidates),
        })

        return doc, metadata

    recovered, repair = candidates[0]

    metadata["repairCount"] = 1
    metadata["repairs"].append(repair)

    return recovered, metadata

# ============================================================
# 4.3.3e3b3d1a5c: Change amount dependency recovery
# ============================================================

_DR_CHANGE_BASE_RECOVERY = recover_dependencies

_DR_CHANGE_INTRANSITIVE = {
    "rise",
    "fall",
    "grow",
    "decline",
    "shrink",
    "fluctuate",
}

_DR_CHANGE_ALTERNATING = {
    "increase",
    "decrease",
    "change",
    "expand",
    "drop",
    "vary",
    "improve",
    "worsen",
}

_DR_CHANGE_SCALAR_SUBJECTS = {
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


def _dr_change_left(doc, root):

    if len(doc) < 4:
        return False

    if doc[0].lower_ != "how":
        return False

    if doc[1].lower_ != "much":
        return False

    if root.pos_ != "VERB":
        return False

    if not _finite(root):
        return False

    if root.i != len(doc) - 1:
        return False

    lemma = root.lemma_.lower()

    if lemma not in (
        _DR_CHANGE_INTRANSITIVE
        | _DR_CHANGE_ALTERNATING
    ):
        return False

    marker = doc[0]
    much = doc[1]

    if (
        marker.tag_ != "WRB"
        or marker.dep_ != "advmod"
        or marker.head.i != much.i
    ):
        return False

    if much.head.i != root.i:
        return False

    if much.dep_ not in {
        "advmod",
        "npadvmod",
        "dobj",
        "obj",
    }:
        return False

    if much.pos_ not in {
        "ADV",
        "ADJ",
        "PRON",
        "DET",
        "NUM",
    }:
        return False

    if sorted(
        t.i for t in much.subtree
    ) != [0, 1]:
        return False

    subjects = [
        t for t in root.children
        if t.dep_ == "nsubj"
    ]

    if len(subjects) != 1:
        return False

    subject = subjects[0]

    if not 1 < subject.i < root.i:
        return False

    if any(
        t.dep_ in {
            "nsubjpass",
            "auxpass",
            "expl",
            "iobj",
            "dative",
        }
        for t in root.children
    ):
        return False

    if any(
        t.dep_ in {"dobj", "obj"}
        and t.i != much.i
        for t in root.children
    ):
        return False

    subject_lemma = subject.lemma_.lower()

    if lemma in _DR_CHANGE_ALTERNATING:

        scalar_subject = (
            subject_lemma in _DR_CHANGE_SCALAR_SUBJECTS
            or (
                subject_lemma == "sale"
                and subject.lower_ == "sales"
            )
        )

        if not scalar_subject:
            return False

    if (
        much.dep_ in {"dobj", "obj"}
        and much.pos_ != "ADV"
    ):
        return False

    if any(
        t.lower_ == "there"
        for t in doc
    ):
        return False

    return True


def _dr_change_records(doc):

    return [
        r
        for r in _records(doc)
        if (
            r.get("clauseRole") == "S"
            and r.get(
                "interrogativePhrase", {}
            ).get("type") == "change_amount_phrase"
        )
    ]


def _dr_change_metadata(
    original,
    candidate,
    split,
    left_root,
    right_root,
    normalized_much,
):

    changes = []

    for old, new in zip(original, candidate):

        old_state = (
            old.head.i,
            old.dep_,
            old.pos_,
            old.tag_,
            old.lemma_,
            str(old.morph),
        )

        new_state = (
            new.head.i,
            new.dep_,
            new.pos_,
            new.tag_,
            new.lemma_,
            str(new.morph),
        )

        if old_state == new_state:
            continue

        changes.append({

            "tokenIndex": old.i,
            "text": old.text,

            "originalHead": old.head.i,
            "recoveredHead": new.head.i,

            "originalDependency": old.dep_,
            "recoveredDependency": new.dep_,

            "originalPOS": old.pos_,
            "recoveredPOS": new.pos_,

            "originalTag": old.tag_,
            "recoveredTag": new.tag_,

            "originalLemma": old.lemma_,
            "recoveredLemma": new.lemma_,

            "originalMorph": str(old.morph),
            "recoveredMorph": str(new.morph),

        })

    return {

        "constructionType":
            "change_amount_subject_dependency_recovery",

        "splitTokenIndex": split,

        "leftText": original[:split].text,
        "rightText": original[split:].text,

        "subjectRootTokenIndex": left_root.i,

        "matrixRootTokenIndex":
            split + right_root.i,

        "originalSentenceCount":
            len(list(original.sents)),

        "finalSentenceCount": 1,

        "normalizedDependency": "csubj",

        "quantityDependencyNormalized":
            normalized_much,

        "validation":
            "change_amount_subject_detected",

        "semanticResolved": False,

        "changes": changes,

    }


def recover_dependencies(nlp, doc):

    recovered, metadata = (
        _DR_CHANGE_BASE_RECOVERY(nlp, doc)
    )

    metadata["ruleVersion"] = (
        DEPENDENCY_RECOVERY_RULE_VERSION
    )

    if metadata["repairCount"]:
        return recovered, metadata

    if not _eligible(doc):
        return recovered, metadata

    if doc[1].lower_ != "much":
        return recovered, metadata

    if any(t.lower_ == "there" for t in doc):
        return recovered, metadata

    candidates = []

    for split in range(4, len(doc) - 2):

        if doc[split].lower_ not in _AUX_START:
            continue

        left = nlp(doc[:split].text)
        right = nlp(doc[split:].text)

        left_root = _single_root(left)
        right_root = _single_root(right)

        if left_root is None or right_root is None:
            continue

        if not _dr_change_left(left, left_root):
            continue

        if not _passive_right(right, right_root):
            continue

        candidate = _rebuild(
            doc,
            left,
            right,
            left_root,
            right_root,
        )

        if candidate is None:
            continue

        normalized_much = False

        if candidate[1].dep_ in {"dobj", "obj"}:

            candidate[1].dep_ = "advmod"

            normalized_much = True

        records = _records(candidate)

        if len(records) != 1:
            continue

        subjects = _dr_change_records(candidate)

        if len(subjects) != 1:
            continue

        record = subjects[0]

        phrase = record.get(
            "interrogativePhrase", {}
        )

        if not (

            record.get("interrogativeTokenIndex") == 0

            and record.get("clauseTokenIndices")
                == list(range(split))

            and record.get("clauseHeadTokenIndex")
                == left_root.i

            and record.get("matrixPredicateTokenIndex")
                == split + right_root.i

            and phrase.get("role") == "M"

            and phrase.get("tokenIndices") == [0, 1]

        ):
            continue

        candidates.append((

            candidate,

            _dr_change_metadata(
                doc,
                candidate,
                split,
                left_root,
                right_root,
                normalized_much,
            ),

        ))

    if len(candidates) != 1:

        metadata["rejectedCount"] = 1

        metadata["rejected"] = [{

            "reason": (
                "ambiguous_change_candidates"
                if candidates
                else "no_validated_change_candidate"
            ),

            "candidateCount": len(candidates),

        }]

        return recovered, metadata

    candidate, repair = candidates[0]

    metadata["repairCount"] = 1
    metadata["repairs"] = [repair]

    metadata["rejectedCount"] = 0
    metadata["rejected"] = []

    return candidate, metadata


DEPENDENCY_RECOVERY_RULE_VERSION = "4.3.3e3b3d1a5c"

# ============================================================
# 4.3.3e3b3d1a5e: Matrix predicate extension
# ============================================================

_PASSIVE_PREDICATES.add("estimate")

DEPENDENCY_RECOVERY_RULE_VERSION = "4.3.3e3b3d1a5e"

# ============================================================
# 4.3.3e3b3d1a5f
# Scalar noun / change amount ambiguity recovery
# ============================================================

_DR_D1A5F_BASE_RECOVERY = recover_dependencies

_DR_D1A5F_VERBS = {
    "increase",
    "decrease",
    "rise",
    "fall",
    "grow",
    "decline",
}

_DR_D1A5F_MODIFIERS = {
    "annual",
    "monthly",
    "weekly",
    "daily",
    "quarterly",
    "yearly",
    "total",
    "overall",
    "net",
    "gross",
}


def _dr_d1a5f_left(left):

    root = _single_root(left)

    if root is None:
        return None

    if (
        root.pos_ != "VERB"
        or root.lemma_ not in _DR_D1A5F_VERBS
        or not _finite(root)
        or root.i != len(left) - 1
    ):
        return None

    if len(left) < 4:
        return None

    how, much = left[0], left[1]

    if (
        how.lower_ != "how"
        or how.tag_ != "WRB"
        or how.dep_ != "advmod"
        or how.head.i != much.i
        or much.lower_ != "much"
    ):
        return None

    subjects = [
        t for t in root.children
        if t.dep_ == "nsubj"
    ]

    if len(subjects) != 1:
        return None

    subject = subjects[0]

    if (
        subject.lower_ != "sales"
        or subject.lemma_ not in {"sale", "sales"}
        or subject.pos_ != "NOUN"
        or subject.i <= much.i
    ):
        return None

    if any(
        t.dep_ in {
            "dobj", "obj", "iobj",
            "dative", "nsubjpass",
            "auxpass", "expl",
        }
        and t.i != much.i
        for t in root.children
    ):
        return None

    nominal_attachment = (
        much.head.i == subject.i
        and much.dep_ in {"amod", "det", "nummod"}
    )

    verbal_attachment = (
        much.head.i == root.i
        and much.dep_ in {
            "advmod", "npadvmod", "dobj", "obj"
        }
    )

    if not (
        nominal_attachment or verbal_attachment
    ):
        return None

    # Restrict the subject phrase to sales and
    # explicitly supported modifiers.

    for t in left[2:subject.i]:

        if (
            t.lower_ not in _DR_D1A5F_MODIFIERS
            or t.head.i != subject.i
            or t.dep_ not in {"amod", "compound"}
        ):
            return None

    for t in left[subject.i + 1:root.i]:

        if (
            t.head.i != root.i
            or t.dep_ not in {"aux", "neg"}
        ):
            return None

    allowed = {
        how.i,
        much.i,
        subject.i,
        root.i,
    }

    allowed.update(
        t.i for t in left[2:subject.i]
    )

    allowed.update(
        t.i for t in left[subject.i + 1:root.i]
    )

    if allowed != set(range(len(left))):
        return None

    normalized = left.copy()

    normalized[1].head = normalized[root.i]
    normalized[1].dep_ = "advmod"
    normalized[1].pos_ = "ADV"
    normalized[1].tag_ = "RB"
    normalized[1].set_morph("")

    return normalized, root.i, nominal_attachment


def _dr_d1a5f_eligible(doc, previous):

    if not 6 <= len(doc) <= 40:
        return False

    if "\n" in doc.text or "\r" in doc.text:
        return False

    if (
        doc[0].lower_ != "how"
        or doc[1].lower_ != "much"
        or doc[-1].text != "."
    ):
        return False

    if any(
        t.is_punct or t.is_space
        for t in doc[:-1]
    ):
        return False

    if not any(
        t.lower_ == "sales"
        for t in doc
    ):
        return False

    if not previous:
        return True

    if len(previous) != 1:
        return False

    r = previous[0]
    phrase = r.get("interrogativePhrase", {})

    return (
        r.get("clauseRole") == "S"
        and r.get("interrogativeTokenIndex") == 0
        and not r.get("existentialConstruction")
        and phrase.get("type") == "noun_phrase"
        and phrase.get("role") == "S"
        and str(
            r.get("quantifiedNoun", "")
        ).lower() == "sales"
    )


def _dr_d1a5f_signature(doc):

    return tuple(
        (
            t.text,
            t.idx,
            t.pos_,
            t.tag_,
            t.lemma_,
            str(t.morph),
            t.dep_,
            t.head.i,
            t.is_sent_start,
        )
        for t in doc
    )


def recover_dependencies(nlp, doc):

    recovered, meta = _DR_D1A5F_BASE_RECOVERY(
        nlp, doc
    )

    if meta["repairCount"]:
        return recovered, meta

    previous = _records(doc)

    if not _dr_d1a5f_eligible(doc, previous):
        return recovered, meta

    candidates = {}

    for split in range(4, len(doc) - 2):

        if doc[split].lower_ not in _AUX_START:
            continue

        left = nlp(doc[:split].text)
        right = nlp(doc[split:].text)

        right_root = _single_root(right)

        if right_root is None:
            continue

        if not _passive_right(right, right_root):
            continue

        left_result = _dr_d1a5f_left(left)

        if left_result is None:
            continue

        normalized, left_root_i, nominal = left_result

        candidate = _rebuild(
            doc,
            normalized,
            right,
            normalized[left_root_i],
            right_root,
        )

        if candidate is None:
            continue

        if candidate.text != doc.text:
            continue

        if [
            (t.text, t.idx, t.whitespace_)
            for t in candidate
        ] != [
            (t.text, t.idx, t.whitespace_)
            for t in doc
        ]:
            continue

        records = _records(candidate)

        if len(records) != 1:
            continue

        r = records[0]
        phrase = r.get("interrogativePhrase", {})

        if not (
            r.get("clauseRole") == "S"
            and r.get("semanticType") == "change_amount"
            and r.get("interrogativeTokenIndex") == 0
            and r.get("clauseTokenIndices")
                == list(range(split))
            and r.get("clauseHeadTokenIndex")
                == left_root_i
            and r.get("matrixPredicateTokenIndex")
                == split + right_root.i
            and phrase.get("type")
                == "change_amount_phrase"
            and phrase.get("role") == "M"
            and phrase.get("tokenIndices") == [0, 1]
        ):
            continue

        root = candidate[left_root_i]
        matrix = candidate[split + right_root.i]

        if not (
            root.dep_ == "csubj"
            and root.head.i == matrix.i
            and matrix.dep_ == "ROOT"
            and sorted(t.i for t in root.subtree)
                == list(range(split))
        ):
            continue

        changes = []

        for old, new in zip(doc, candidate):

            old_state = (
                old.head.i,
                old.dep_,
                old.pos_,
                old.tag_,
                old.lemma_,
                str(old.morph),
            )

            new_state = (
                new.head.i,
                new.dep_,
                new.pos_,
                new.tag_,
                new.lemma_,
                str(new.morph),
            )

            if old_state != new_state:

                changes.append({
                    "tokenIndex": old.i,
                    "text": old.text,
                    "originalHead": old.head.i,
                    "recoveredHead": new.head.i,
                    "originalDependency": old.dep_,
                    "recoveredDependency": new.dep_,
                    "originalPOS": old.pos_,
                    "recoveredPOS": new.pos_,
                    "originalTag": old.tag_,
                    "recoveredTag": new.tag_,
                    "originalLemma": old.lemma_,
                    "recoveredLemma": new.lemma_,
                    "originalMorph": str(old.morph),
                    "recoveredMorph": str(new.morph),
                })

        repair = {
            "constructionType":
                "scalar_noun_change_ambiguity_recovery",
            "splitTokenIndex": split,
            "leftText": doc[:split].text,
            "rightText": doc[split:].text,
            "subjectRootTokenIndex": left_root_i,
            "matrixRootTokenIndex": matrix.i,
            "originalSentenceCount":
                len(list(doc.sents)),
            "finalSentenceCount": 1,
            "normalizedDependency": "csubj",
            "quantityDependencyNormalized": True,
            "validation":
                "change_amount_subject_detected",
            "previousAnalysis": previous,
            "interpretationCandidates": [
                "change_amount_modifier",
                "quantified_subject",
            ],
            "interpretationPreferred":
                "change_amount_modifier",
            "interpretationResolved": False,
            "semanticResolved": False,
            "fragmentNominalAttachment": nominal,
            "originalMuchDependency": doc[1].dep_,
            "originalMuchHeadTokenIndex": doc[1].head.i,
            "changes": changes,
        }

        candidates[
            _dr_d1a5f_signature(candidate)
        ] = (candidate, repair)

    if len(candidates) != 1:
        return recovered, meta

    candidate, repair = next(
        iter(candidates.values())
    )

    return candidate, {
        "ruleVersion":
            DEPENDENCY_RECOVERY_RULE_VERSION,
        "repairCount": 1,
        "repairs": [repair],
        "rejectedCount": 0,
        "rejected": [],
    }


DEPENDENCY_RECOVERY_RULE_VERSION = "4.3.3e3b3d1a5f"
