from copy import deepcopy

from spacy.tokens import Doc

from analysis.dependency_recovery import recover_dependencies

DOCUMENT_RECOVERY_RULE_VERSION = "4.3.3e3b3d1a6a"


def _doc_alignment(doc):

    return [
        (t.text, t.idx, t.whitespace_)
        for t in doc
    ]


def _doc_state(token):

    return (
        token.text,
        token.pos_,
        token.tag_,
        token.lemma_,
        str(token.morph),
        token.dep_,
        token.head.i,
        token.is_sent_start,
        token.ent_iob_,
        token.ent_type_,
    )


def _doc_validate_tree(doc):

    if not len(doc):
        return True

    if not doc.has_annotation("DEP"):
        return False

    for sent in doc.sents:

        roots = [
            t for t in sent
            if t.dep_ == "ROOT"
        ]

        if len(roots) != 1:
            return False

        root = roots[0]

        if root.head.i != root.i:
            return False

        for token in sent:

            current = token
            visited = set()

            while current.i != root.i:

                if current.i in visited:
                    return False

                visited.add(current.i)

                head = current.head

                if not (
                    sent.start <= head.i < sent.end
                ):
                    return False

                if head.i == current.i:
                    return False

                current = head

    return True


def _doc_local_alignment(doc):

    return [
        (t.text, t.whitespace_)
        for t in doc
    ]


def _doc_offset_metadata(
    repair,
    sentence_index,
    offset,
    sentence_start_char,
):

    result = deepcopy(repair)

    result["sentenceIndex"] = sentence_index
    result["sentenceTokenOffset"] = offset
    result["sentenceStartChar"] = sentence_start_char
    result["indexScope"] = "document"
    result["previousAnalysisIndexScope"] = "sentence"

    index_fields = {
        "splitTokenIndex",
        "subjectRootTokenIndex",
        "matrixRootTokenIndex",
        "originalMuchHeadTokenIndex",
    }

    for field in index_fields:

        if isinstance(result.get(field), int):
            result[field] += offset

    for change in result.get("changes", []):

        for field in (
            "tokenIndex",
            "originalHead",
            "recoveredHead",
        ):

            if isinstance(change.get(field), int):
                change[field] += offset

    return result


def recover_document_dependencies(nlp, doc):

    meta = {
        "ruleVersion": DOCUMENT_RECOVERY_RULE_VERSION,
        "originalSentenceCount": 0,
        "finalSentenceCount": 0,
        "repairCount": 0,
        "repairedSentenceCount": 0,
        "repairs": [],
        "rejectedCount": 0,
        "rejected": [],
    }

    if not len(doc):
        return doc, meta

    sentences = list(doc.sents)

    meta["originalSentenceCount"] = len(sentences)
    meta["finalSentenceCount"] = len(sentences)

    if not _doc_validate_tree(doc):

        meta["rejectedCount"] = 1
        meta["rejected"].append({
            "reason": "invalid_original_tree",
        })

        return doc, meta

    # Preserve the current conservative newline policy.

    if "\n" in doc.text or "\r" in doc.text:
        return doc, meta

    selected = {}
    repairs = []

    for sentence_index, sent in enumerate(sentences):

        if len(sent) < 6:
            continue

        if sent[0].lower_ != "how":
            continue

        if sent[1].lower_ not in {"many", "much"}:
            continue

        local = sent.as_doc()

        if _doc_local_alignment(local) != [
            (t.text, t.whitespace_)
            for t in sent
        ]:
            continue

        recovered, local_meta = recover_dependencies(
            nlp, local
        )

        if not local_meta["repairCount"]:
            continue

        if (
            recovered.text != local.text
            or _doc_alignment(recovered)
                != _doc_alignment(local)
            or len(list(recovered.sents)) != 1
            or not _doc_validate_tree(recovered)
        ):

            meta["rejected"].append({
                "sentenceIndex": sentence_index,
                "reason": "invalid_local_recovery",
            })

            continue

        selected[sentence_index] = recovered

        for repair in local_meta["repairs"]:

            repairs.append(
                _doc_offset_metadata(
                    repair,
                    sentence_index,
                    sent.start,
                    sent.start_char,
                )
            )

    meta["rejectedCount"] = len(meta["rejected"])

    if not selected:
        return doc, meta

    # Start from a copy of the original document.
    # Keep all untouched tokens and annotations.

    result = doc.copy()

    for sentence_index, recovered in selected.items():

        sent = sentences[sentence_index]
        offset = sent.start

        for local_token in recovered:

            target = result[offset + local_token.i]

            target.pos_ = local_token.pos_
            target.tag_ = local_token.tag_
            target.lemma_ = local_token.lemma_
            target.set_morph(str(local_token.morph))

        for local_token in recovered:

            target = result[offset + local_token.i]

            target.head = result[
                offset + local_token.head.i
            ]

            target.dep_ = local_token.dep_

    # Validate document-wide invariants.

    valid = (
        result.text == doc.text
        and _doc_alignment(result)
            == _doc_alignment(doc)
        and _doc_validate_tree(result)
        and [
            (s.start, s.end)
            for s in result.sents
        ] == [
            (s.start, s.end)
            for s in sentences
        ]
    )

    if valid:

        for sentence_index, sent in enumerate(sentences):

            if sentence_index in selected:
                continue

            for i in range(sent.start, sent.end):

                if _doc_state(result[i]) != _doc_state(doc[i]):
                    valid = False
                    break

            if not valid:
                break

    if not valid:

        meta["rejected"].append({
            "reason": "document_validation_failed",
        })

        meta["rejectedCount"] = len(meta["rejected"])

        return doc, meta

    meta["repairCount"] = len(repairs)
    meta["repairedSentenceCount"] = len(selected)
    meta["repairs"] = repairs

    return result, meta

# ============================================================
# 4.3.3e3b3d1a6b
# Cooperative sentence boundary and dependency recovery
# ============================================================

from spacy.attrs import HEAD, DEP, SENT_START
from analysis.interrogative_analysis import analyze_interrogatives
from analysis.dependency_recovery import (
    _single_root,
    _passive_right,
)

_DOC_A6B_BASE_RECOVERY = recover_document_dependencies

_DOC_A6B_AUX_START = {
    "is", "are", "was", "were",
    "has", "have", "had",
    "will", "would", "can", "could",
    "may", "might", "must", "should", "shall",
}


def _doc_a6b_pair(left, right):

    if len(left) < 3 or len(right) < 3:
        return False

    if left[0].lower_ != "how":
        return False

    if left[1].lower_ not in {"many", "much"}:
        return False

    if left[-1].is_punct:
        return False

    if right[0].lower_ not in _DOC_A6B_AUX_START:
        return False

    if right[-1].text != ".":
        return False

    if len(left) + len(right) > 40:
        return False

    if any(
        t.is_space or t.is_punct
        for t in left
    ):
        return False

    if any(
        t.is_space or t.is_punct
        for t in right[:-1]
    ):
        return False

    return True


def _doc_a6b_candidate(nlp, doc, left, right):

    span = doc[left.start:right.end]

    if "\n" in span.text or "\r" in span.text:
        return None

    right_doc = nlp(right.text)
    right_root = _single_root(right_doc)

    if right_root is None:
        return None

    if not _passive_right(right_doc, right_root):
        return None

    local = span.as_doc()

    recovered, meta = recover_dependencies(
        nlp, local
    )

    if meta["repairCount"] != 1:
        return None

    if recovered.text != local.text:
        return None

    if _doc_alignment(recovered) != _doc_alignment(local):
        return None

    if len(list(recovered.sents)) != 1:
        return None

    if not _doc_validate_tree(recovered):
        return None

    records = analyze_interrogatives(
        list(recovered.sents)[0]
    )

    if len(records) != 1:
        return None

    record = records[0]

    split = left.end - left.start

    if not (
        record.get("clauseRole") == "S"
        and record.get("interrogativeTokenIndex") == 0
        and record.get("clauseTokenIndices")
            == list(range(split))
    ):
        return None

    phrase = record.get("interrogativePhrase", {})

    if not (
        record.get("existentialConstruction")
        or phrase.get("type") == "change_amount_phrase"
    ):
        return None

    root_i = record["clauseHeadTokenIndex"]
    matrix_i = record["matrixPredicateTokenIndex"]

    if not (
        0 <= root_i < split
        and split <= matrix_i < len(recovered)
    ):
        return None

    root = recovered[root_i]
    matrix = recovered[matrix_i]

    if not (
        root.dep_ == "csubj"
        and root.head.i == matrix.i
        and matrix.dep_ == "ROOT"
        and sorted(t.i for t in root.subtree)
            == list(range(split))
    ):
        return None

    return recovered, meta


def _doc_a6b_merge(nlp, doc):

    sentences = list(doc.sents)
    candidates = []

    for i in range(len(sentences) - 1):

        left = sentences[i]
        right = sentences[i + 1]

        if not _doc_a6b_pair(left, right):
            continue

        candidate = _doc_a6b_candidate(
            nlp, doc, left, right
        )

        if candidate is None:
            continue

        recovered, local_meta = candidate

        candidates.append({
            "leftSentenceIndex": i,
            "rightSentenceIndex": i + 1,
            "start": left.start,
            "end": right.end,
            "removedBoundaryTokenIndex": right.start,
            "recovered": recovered,
            "localMeta": local_meta,
        })

    if not candidates:
        return doc, [], []

    # Reject overlapping merge candidates.

    for a, b in zip(candidates, candidates[1:]):

        if a["end"] > b["start"]:

            return doc, [], [{
                "reason": "overlapping_merge_candidates",
            }]

    result = doc.copy()

    # Update dependency attributes atomically.
    # HEAD values are relative token offsets.

    attrs = result.to_array([
        HEAD, DEP, SENT_START
    ])

    selected_indices = set()
    removed_boundaries = set()

    for item in candidates:

        start = item["start"]
        end = item["end"]

        recovered = item["recovered"]

        attrs[start:end] = recovered.to_array([
            HEAD, DEP, SENT_START
        ])

        selected_indices.update(range(start, end))

        removed_boundaries.add(
            item["removedBoundaryTokenIndex"]
        )

        for token in recovered:

            target = result[start + token.i]

            target.pos_ = token.pos_
            target.tag_ = token.tag_
            target.lemma_ = token.lemma_
            target.set_morph(str(token.morph))

    result.from_array(
        [HEAD, DEP, SENT_START],
        attrs,
    )

    expected_starts = [
        sent.start
        for sent in sentences
        if sent.start not in removed_boundaries
    ]

    valid = (
        result.text == doc.text
        and _doc_alignment(result)
            == _doc_alignment(doc)
        and _doc_validate_tree(result)
        and [s.start for s in result.sents]
            == expected_starts
    )

    if valid:

        for i in range(len(doc)):

            if i in selected_indices:
                continue

            if _doc_state(result[i]) != _doc_state(doc[i]):
                valid = False
                break

    if not valid:

        return doc, [], [{
            "reason": "merged_document_validation_failed",
        }]

    repairs = []

    final_sentences = list(result.sents)

    for item in candidates:

        start = item["start"]

        sentence_index = next(
            i for i, sent in enumerate(final_sentences)
            if sent.start == start
        )

        for repair in item["localMeta"]["repairs"]:

            adjusted = _doc_offset_metadata(
                repair,
                sentence_index,
                start,
                result[start].idx,
            )

            adjusted["boundaryRecovered"] = True

            adjusted["removedBoundaryTokenIndex"] = (
                item["removedBoundaryTokenIndex"]
            )

            adjusted["originalSentenceIndices"] = [
                item["leftSentenceIndex"],
                item["rightSentenceIndex"],
            ]

            adjusted["boundaryRecoveryType"] = (
                "cooperative_subject_clause_recovery"
            )

            repairs.append(adjusted)

    return result, repairs, []


def recover_document_dependencies(nlp, doc):

    # Keep the newline policy unchanged in this stage.

    if (
        not len(doc)
        or "\n" in doc.text
        or "\r" in doc.text
        or not _doc_validate_tree(doc)
    ):

        result, meta = _DOC_A6B_BASE_RECOVERY(
            nlp, doc
        )

        meta["ruleVersion"] = (
            DOCUMENT_RECOVERY_RULE_VERSION
        )

        meta["boundaryRepairCount"] = 0

        return result, meta

    original_count = len(list(doc.sents))

    merged, boundary_repairs, rejected = (
        _doc_a6b_merge(nlp, doc)
    )

    result, meta = _DOC_A6B_BASE_RECOVERY(
        nlp, merged
    )

    meta["ruleVersion"] = (
        DOCUMENT_RECOVERY_RULE_VERSION
    )

    meta["originalSentenceCount"] = original_count

    meta["finalSentenceCount"] = len(
        list(result.sents)
    )

    meta["boundaryRepairCount"] = len(
        boundary_repairs
    )

    meta["repairs"] = sorted(
        boundary_repairs + meta["repairs"],
        key=lambda r: r["sentenceTokenOffset"],
    )

    meta["repairCount"] = len(meta["repairs"])

    meta["repairedSentenceCount"] = len({
        r["sentenceIndex"]
        for r in meta["repairs"]
    })

    meta["rejected"].extend(rejected)

    meta["rejectedCount"] = len(
        meta["rejected"]
    )

    return result, meta


DOCUMENT_RECOVERY_RULE_VERSION = "4.3.3e3b3d1a6b"
