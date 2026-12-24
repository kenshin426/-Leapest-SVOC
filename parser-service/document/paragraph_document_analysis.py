from copy import deepcopy

from document.text_normalization import (
    normalize_text,
    validate_normalization,
    has_analyzable_text,
    map_normalized_span,
)

from document.normalized_document_analysis import (
    analyze_normalized_document,
)


PARAGRAPH_DOCUMENT_RULE_VERSION = (
    "4.3.3e3b3d1a6e"
)


def _paragraph_ranges(normalization):

    length = normalization["normalizedLength"]

    ranges = []
    cursor = 0

    for item in normalization["paragraphBreaks"]:

        start = item["normalizedStart"]
        end = item["normalizedEnd"]

        if not cursor <= start < end <= length:
            raise ValueError(
                "Invalid paragraph boundary"
            )

        if cursor < start:
            ranges.append((cursor, start))

        cursor = end

    if cursor < length:
        ranges.append((cursor, length))

    return ranges


def _global_location(
    location,
    normalization,
    char_offset,
    token_offset,
):

    result = deepcopy(location)

    start = char_offset + location["normalizedStart"]
    end = char_offset + location["normalizedEnd"]

    mapped = map_normalized_span(
        normalization,
        start,
        end,
    )

    if mapped["normalizedText"] != location["normalizedText"]:
        raise ValueError(
            "Global normalized text mismatch"
        )

    if mapped["originalText"] != location["originalText"]:
        raise ValueError(
            "Global original text mismatch"
        )

    result.update(mapped)

    if "tokenIndex" in location:

        result["paragraphTokenIndex"] = (
            location["tokenIndex"]
        )

        result["tokenIndex"] = (
            token_offset + location["tokenIndex"]
        )

    if "startTokenIndex" in location:

        result["paragraphStartTokenIndex"] = (
            location["startTokenIndex"]
        )

        result["startTokenIndex"] = (
            token_offset + location["startTokenIndex"]
        )

    if "endTokenIndex" in location:

        result["paragraphEndTokenIndex"] = (
            location["endTokenIndex"]
        )

        result["endTokenIndex"] = (
            token_offset + location["endTokenIndex"]
        )

    if "documentTokenIndices" in location:

        result["paragraphTokenIndices"] = list(
            location["documentTokenIndices"]
        )

        result["documentTokenIndices"] = [
            token_offset + i
            for i in location["documentTokenIndices"]
        ]

    if "tokenLocations" in location:

        result["tokenLocations"] = [
            _global_location(
                loc,
                normalization,
                char_offset,
                token_offset,
            )
            for loc in location["tokenLocations"]
        ]

    return result


def _global_record(
    record,
    normalization,
    char_offset,
    token_offset,
):

    result = deepcopy(record)

    locations = result.get("sourceLocations", {})

    for key, location in list(locations.items()):

        if isinstance(location, dict):

            locations[key] = _global_location(
                location,
                normalization,
                char_offset,
                token_offset,
            )

    return result


def _global_sentence(
    sentence,
    normalization,
    paragraph_index,
    char_offset,
    token_offset,
    sentence_offset,
):

    result = deepcopy(sentence)

    result["paragraphIndex"] = paragraph_index

    result["paragraphSentenceIndex"] = (
        sentence["sentenceIndex"]
    )

    result["sentenceIndex"] = (
        sentence_offset + sentence["sentenceIndex"]
    )

    result["sourceLocation"] = _global_location(
        sentence["sourceLocation"],
        normalization,
        char_offset,
        token_offset,
    )

    result["tokenLocations"] = [
        _global_location(
            loc,
            normalization,
            char_offset,
            token_offset,
        )
        for loc in sentence["tokenLocations"]
    ]

    result["interrogativeAnalysis"] = [
        _global_record(
            record,
            normalization,
            char_offset,
            token_offset,
        )
        for record in sentence["interrogativeAnalysis"]
    ]

    return result


def analyze_paragraph_document(nlp, text):

    normalization = normalize_text(text)

    if not validate_normalization(normalization):
        raise ValueError("Invalid normalization")

    normalized = normalization["normalizedText"]

    result = {
        "ruleVersion": PARAGRAPH_DOCUMENT_RULE_VERSION,
        "originalText": text,
        "normalizedText": normalized,
        "normalization": normalization,
        "analysisPerformed": False,
        "analysisComplete": False,
        "skipReason": None,
        "paragraphCount": 0,
        "analyzedParagraphCount": 0,
        "failedParagraphCount": 0,
        "sentenceCount": 0,
        "tokenCount": 0,
        "paragraphs": [],
        "sentences": [],
        "warnings": [],
        "dependencyTreeValid": None,
        "tokenIndexConvention": (
            "concatenated_analyzed_paragraphs"
        ),
    }

    if not has_analyzable_text(normalized):

        result["skipReason"] = (
            "empty_or_whitespace_only"
        )

        return [], result

    documents = []

    token_offset = 0
    sentence_offset = 0

    for start, end in _paragraph_ranges(normalization):

        location = map_normalized_span(
            normalization,
            start,
            end,
        )

        original_part = location["originalText"]

        if not has_analyzable_text(original_part):
            continue

        paragraph_index = len(result["paragraphs"])

        doc, local = analyze_normalized_document(
            nlp,
            original_part,
        )

        if local["normalizedText"] != (
            normalized[start:end]
        ):
            raise ValueError(
                "Paragraph normalization mismatch"
            )

        paragraph = {
            "paragraphIndex": paragraph_index,
            "sourceLocation": location,
            "documentTokenOffset": token_offset,
            "documentSentenceOffset": sentence_offset,
            "analysisPerformed": local["analysisPerformed"],
            "skipReason": local["skipReason"],
            "dependencyTreeValid": local["dependencyTreeValid"],
            "tokenCount": 0,
            "sentenceCount": 0,
            "sentenceIndices": [],
            "warnings": deepcopy(local["warnings"]),
            "recoveryIndexScope": "paragraph",
            "sentenceBoundaryRecovery": deepcopy(
                local["sentenceBoundaryRecovery"]
            ),
            "documentRecovery": deepcopy(
                local["documentRecovery"]
            ),
        }

        result["paragraphs"].append(paragraph)

        if not local["analysisPerformed"]:

            result["failedParagraphCount"] += 1

            result["warnings"].append({
                "paragraphIndex": paragraph_index,
                "reason": local["skipReason"],
            })

            continue

        if doc is None:
            raise ValueError(
                "Missing paragraph document"
            )

        if local["dependencyTreeValid"] is not True:
            raise ValueError(
                "Invalid analyzed paragraph tree"
            )

        documents.append(doc)

        sentences = [
            _global_sentence(
                sentence,
                normalization,
                paragraph_index,
                start,
                token_offset,
                sentence_offset,
            )
            for sentence in local["sentences"]
        ]

        paragraph["tokenCount"] = len(doc)

        paragraph["sentenceCount"] = len(sentences)

        paragraph["sentenceIndices"] = [
            s["sentenceIndex"]
            for s in sentences
        ]

        result["sentences"].extend(sentences)

        result["analyzedParagraphCount"] += 1

        token_offset += len(doc)
        sentence_offset += len(sentences)

    result["paragraphCount"] = len(
        result["paragraphs"]
    )

    result["tokenCount"] = token_offset

    result["sentenceCount"] = sentence_offset

    result["analysisPerformed"] = bool(
        documents
    )

    result["analysisComplete"] = (
        result["paragraphCount"] > 0
        and result["failedParagraphCount"] == 0
    )

    result["dependencyTreeValid"] = (
        result["failedParagraphCount"] == 0
    )

    if not documents:

        result["skipReason"] = (
            "no_analyzable_paragraph"
        )

    elif result["failedParagraphCount"]:

        result["warnings"].append(
            "partial_document_analysis"
        )

    return documents, result
