from copy import deepcopy

from document.text_normalization import (
    normalize_text,
    validate_normalization,
    has_analyzable_text,
    map_normalized_span,
    map_token,
    map_sentence,
    crosses_paragraph_break,
)

from document.sentence_boundary_analysis import (
    analyze_sentence_boundaries,
)

from document.document_recovery import (
    recover_document_dependencies,
    _doc_validate_tree,
)

from analysis.interrogative_analysis import (
    analyze_interrogatives,
)


NORMALIZED_DOCUMENT_RULE_VERSION = (
    "4.3.3e3b3d1a6d"
)


def _token_group_location(
    normalization,
    sent,
    indices,
):

    indices = sorted(set(indices))

    if not indices:
        return None

    if any(
        not isinstance(i, int)
        or not 0 <= i < len(sent)
        for i in indices
    ):
        raise ValueError(
            "Sentence-relative index out of range"
        )

    tokens = [sent[i] for i in indices]

    start = tokens[0].idx
    end = tokens[-1].idx + len(tokens[-1].text)

    result = map_normalized_span(
        normalization,
        start,
        end,
    )

    result["sentenceTokenIndices"] = indices

    result["documentTokenIndices"] = [
        t.i for t in tokens
    ]

    result["contiguous"] = (
        indices == list(
            range(indices[0], indices[-1] + 1)
        )
    )

    result["tokenLocations"] = [
        map_token(normalization, t)
        for t in tokens
    ]

    result["crossesParagraphBreak"] = (
        crosses_paragraph_break(
            normalization,
            start,
            end,
        )
    )

    return result


def _record_locations(
    normalization,
    sent,
    record,
):

    locations = {
        "indexScope": "document",
        "sourceIndexScope": "sentence",
        "characterOffsetUnit": "unicode_codepoint",
        "endOffsetExclusive": True,
    }

    index_fields = {
        "interrogative": "interrogativeTokenIndex",
        "clauseHead": "clauseHeadTokenIndex",
        "matrixPredicate": "matrixPredicateTokenIndex",
        "governor": "governorTokenIndex",
        "existentialThere": "existentialThereTokenIndex",
        "existentialPredicate": "existentialPredicateTokenIndex",
        "existentialPivotHead": "existentialPivotHeadTokenIndex",
    }

    for name, field in index_fields.items():

        index = record.get(field)

        if index is None:
            continue

        locations[name] = _token_group_location(
            normalization,
            sent,
            [index],
        )

    indices = record.get("clauseTokenIndices")

    if indices:

        locations["clause"] = (
            _token_group_location(
                normalization,
                sent,
                indices,
            )
        )

    phrase = record.get(
        "interrogativePhrase"
    )

    if isinstance(phrase, dict):

        indices = phrase.get("tokenIndices")

        if indices:

            locations["interrogativePhrase"] = (
                _token_group_location(
                    normalization,
                    sent,
                    indices,
                )
            )

    indices = record.get(
        "existentialPivotTokenIndices"
    )

    if indices:

        locations["existentialPivot"] = (
            _token_group_location(
                normalization,
                sent,
                indices,
            )
        )

    return locations


def _map_repair_locations(
    normalization,
    doc,
    metadata,
):

    result = deepcopy(metadata)

    for repair in result.get("repairs", []):

        offset = repair.get(
            "sentenceTokenOffset"
        )

        if offset is not None:

            if not 0 <= offset < len(doc):
                raise ValueError(
                    "Invalid repair token offset"
                )

            repair["sentenceOriginalStartChar"] = (
                map_token(
                    normalization,
                    doc[offset],
                )["originalStart"]
            )

        for change in repair.get("changes", []):

            index = change.get("tokenIndex")

            if index is None:
                continue

            if not 0 <= index < len(doc):
                raise ValueError(
                    "Invalid changed token index"
                )

            change["sourceLocation"] = map_token(
                normalization,
                doc[index],
            )

        index = repair.get(
            "removedBoundaryTokenIndex"
        )

        if index is not None:

            if not 0 <= index < len(doc):
                raise ValueError(
                    "Invalid boundary token index"
                )

            repair["removedBoundaryLocation"] = (
                map_token(
                    normalization,
                    doc[index],
                )
            )

    return result


def analyze_normalized_document(nlp, text):

    normalization = normalize_text(text)

    if not validate_normalization(normalization):

        raise ValueError(
            "Invalid normalization"
        )

    normalized = normalization["normalizedText"]

    result = {
        "ruleVersion": NORMALIZED_DOCUMENT_RULE_VERSION,
        "originalText": text,
        "normalizedText": normalized,
        "normalization": normalization,
        "analysisPerformed": False,
        "skipReason": None,
        "tokenCount": 0,
        "sentenceCount": 0,
        "sentences": [],
        "sentenceBoundaryRecovery": None,
        "documentRecovery": None,
        "dependencyTreeValid": None,
        "warnings": [],
    }

    # Never send whitespace-only text to the model.

    if not has_analyzable_text(normalized):

        result["skipReason"] = (
            "empty_or_whitespace_only"
        )

        return None, result

    # Paragraph protection is implemented separately.
    # Do not silently analyze across paragraph breaks.

    if normalization["paragraphBreakCount"]:

        result["skipReason"] = (
            "paragraph_protection_pending"
        )

        result["warnings"].append(
            "paragraph_aware_analysis_not_implemented"
        )

        return None, result

    # Boundary analysis already invokes the model.
    # Avoid an unnecessary preliminary nlp() call.

    doc, boundary_meta = (
        analyze_sentence_boundaries(
            nlp,
            normalized,
        )
    )

    recovered, recovery_meta = (
        recover_document_dependencies(
            nlp,
            doc,
        )
    )

    if recovered.text != normalized:

        raise ValueError(
            "Recovered text mismatch"
        )

    tree_valid = _doc_validate_tree(
        recovered
    )

    result["dependencyTreeValid"] = tree_valid

    if not tree_valid:

        result["skipReason"] = (
            "invalid_dependency_tree"
        )

        result["warnings"].append(
            "dependency_validation_failed"
        )

        result["sentenceBoundaryRecovery"] = (
            boundary_meta
        )

        result["documentRecovery"] = (
            recovery_meta
        )

        return recovered, result

    sentences = []

    for sentence_index, sent in enumerate(
        recovered.sents
    ):

        records = analyze_interrogatives(sent)

        enriched = []

        for record in records:

            item = deepcopy(record)

            item["sourceLocations"] = (
                _record_locations(
                    normalization,
                    sent,
                    record,
                )
            )

            enriched.append(item)

        sentences.append({
            "sentenceIndex": sentence_index,
            "normalizedText": sent.text,
            "sourceLocation": map_sentence(
                normalization,
                sent,
            ),
            "tokenLocations": [
                map_token(
                    normalization,
                    token,
                )
                for token in sent
            ],
            "interrogativeAnalysis": enriched,
        })

    result["analysisPerformed"] = True

    result["tokenCount"] = len(recovered)

    result["sentenceCount"] = len(sentences)

    result["sentences"] = sentences

    result["sentenceBoundaryRecovery"] = (
        boundary_meta
    )

    result["documentRecovery"] = (
        _map_repair_locations(
            normalization,
            recovered,
            recovery_meta,
        )
    )

    return recovered, result
