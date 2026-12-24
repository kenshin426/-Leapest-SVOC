# ============================================================
# Sentence boundary analysis
# 4.3.3e3b3d1a3
# ============================================================

SENTENCE_BOUNDARY_RULE_VERSION = "4.3.3e3b3d1a3"

_WH_WORDS = {
    "how", "where", "when", "why",
    "what", "who", "whom", "which", "whose",
}

_TERMINATORS = {".", "?", "!", ";", ":"}

_SUBJECT_DEPS = {
    "nsubj", "nsubjpass",
    "csubj", "csubjpass",
    "expl",
}

_FINITE_TAGS = {
    "VBD", "VBP", "VBZ", "MD",
}


def _sb_finite(token):

    return (
        token.tag_ in _FINITE_TAGS
        or any(
            c.dep_ in {"aux", "auxpass", "cop"}
            and c.tag_ in _FINITE_TAGS
            for c in token.children
        )
    )


def _sb_candidate(left, right):

    if not len(left) or not len(right):
        return False

    if left[0].lower_ not in _WH_WORDS:
        return False

    if left[-1].text in _TERMINATORS:
        return False

    if left[-1].is_punct:
        return False

    gap = left.doc.text[
        left[-1].idx + len(left[-1].text):
        right[0].idx
    ]

    if "\n" in gap or "\r" in gap:
        return False

    if right[0].pos_ not in {"AUX", "VERB"}:
        return False

    if right.root.pos_ not in {
        "AUX", "VERB", "ADJ"
    }:
        return False

    if not _sb_finite(left.root):
        return False

    if not _sb_finite(right.root):
        return False

    if any(
        c.dep_ in _SUBJECT_DEPS
        for c in right.root.children
    ):
        return False

    return True


def _sb_reparse(nlp, doc, starts):

    fresh = nlp.make_doc(doc.text)

    if [
        (t.text, t.idx) for t in fresh
    ] != [
        (t.text, t.idx) for t in doc
    ]:
        return None

    for t in fresh:

        t.is_sent_start = t.i in starts

    parsed = nlp(fresh)

    actual = {
        s.start for s in parsed.sents
    }

    if actual != starts:
        return None

    return parsed


def _sb_validate(parsed, left, right):

    merged = next(
        (
            s for s in parsed.sents
            if s.start == left.start
        ),
        None
    )

    if merged is None:
        return False

    if merged.end != right.end:
        return False

    if merged.root.i < right.start:
        return False

    if not _sb_finite(merged.root):
        return False

    for token in merged:

        if token.dep_ not in {
            "csubj", "csubjpass"
        }:
            continue

        if token.head.i != merged.root.i:
            continue

        if not (
            left.start <= token.i < left.end
        ):
            continue

        subtree = {
            t.i for t in token.subtree
        }

        if subtree != set(
            range(left.start, left.end)
        ):
            continue

        if not _sb_finite(token):
            continue

        return True

    return False


def analyze_sentence_boundaries(nlp, text):

    original = nlp(text)

    current = original

    repairs = []
    rejected = []

    sentences = list(current.sents)

    index = 0

    while index < len(sentences) - 1:

        left = sentences[index]
        right = sentences[index + 1]

        if not _sb_candidate(left, right):

            index += 1
            continue

        starts = {
            s.start for s in sentences
        }

        starts.remove(right.start)

        metadata = {

            "constructionType":
                "subject_clause_boundary_recovery",

            "removedBoundaryTokenIndex":
                right.start,

            "leftText": left.text,

            "rightText": right.text,

            "mergedText": current[
                left.start:right.end
            ].text,

        }

        try:

            candidate = _sb_reparse(
                nlp, current, starts
            )

        except Exception as exc:

            metadata["reason"] = (
                "reanalysis_error:" + type(exc).__name__
            )

            rejected.append(metadata)

            index += 1
            continue

        if candidate is None:

            metadata["reason"] = (
                "boundary_or_tokenization_mismatch"
            )

            rejected.append(metadata)

            index += 1
            continue

        if not _sb_validate(
            candidate, left, right
        ):

            metadata["reason"] = (
                "subject_clause_not_validated"
            )

            rejected.append(metadata)

            index += 1
            continue

        metadata["accepted"] = True

        metadata["evidence"] = [

            "wh_initial_fragment",
            "no_sentence_terminator",
            "subjectless_following_predicate",
            "preserved_tokenization",
            "preserved_other_boundaries",
            "validated_subject_clause",

        ]

        repairs.append(metadata)

        current = candidate

        sentences = list(current.sents)

        index += 1

    return current, {

        "ruleVersion":
            SENTENCE_BOUNDARY_RULE_VERSION,

        "originalSentenceCount":
            len(list(original.sents)),

        "finalSentenceCount":
            len(list(current.sents)),

        "repairCount": len(repairs),

        "rejectedCount": len(rejected),

        "repairs": repairs,

        "rejected": rejected,

    }
