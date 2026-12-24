from copy import deepcopy


DOCUMENT_RESPONSE_RULE_VERSION = (
    "4.3.3e3b3d1a7b"
)


_SENTENCE_FIELDS = (
    "sentenceIndex",
    "paragraphIndex",
    "paragraphSentenceIndex",
    "sourceLocation",
    "tokenLocations",
    "interrogativeAnalysis",
)


def _public_normalization(normalization):

    fields = (
        "ruleVersion",
        "originalLength",
        "normalizedLength",
        "changeCount",
        "changes",
        "paragraphBreakCount",
        "paragraphBreaks",
        "hasLineBreaks",
    )

    return {
        key: deepcopy(normalization[key])
        for key in fields
    }


def _public_paragraph(paragraph, returned_count):

    result = deepcopy(paragraph)

    result["returnedSentenceIndices"] = [
        i
        for i in paragraph["sentenceIndices"]
        if i < returned_count
    ]

    result["returnedSentenceCount"] = len(
        result["returnedSentenceIndices"]
    )

    return result


def _public_document(metadata, returned_count):

    fields = (
        "ruleVersion",
        "normalizedText",
        "analysisPerformed",
        "analysisComplete",
        "skipReason",
        "paragraphCount",
        "analyzedParagraphCount",
        "failedParagraphCount",
        "sentenceCount",
        "tokenCount",
        "warnings",
        "dependencyTreeValid",
        "tokenIndexConvention",
    )

    result = {
        key: deepcopy(metadata[key])
        for key in fields
    }

    result["normalization"] = (
        _public_normalization(
            metadata["normalization"]
        )
    )

    result["paragraphs"] = [
        _public_paragraph(
            paragraph,
            returned_count,
        )
        for paragraph in metadata["paragraphs"]
    ]

    result["indexConventions"] = {
        "sentenceIndex": "document",
        "paragraphIndex": "document",
        "paragraphSentenceIndex": "paragraph",
        "tokenIndex": "document",
        "paragraphTokenIndex": "paragraph",
        "interrogativeRecordIndices": "sentence",
        "recoveryIndices": "paragraph",
        "characterOffsetUnit": "unicode_codepoint",
        "endOffsetExclusive": True,
        "indexBase": 0,
    }

    return result


def build_document_response(
    extracted,
    warnings,
    document_result,
):

    metadata = document_result["documentAnalysis"]

    if metadata["originalText"] != extracted:

        raise ValueError(
            "Original document mismatch"
        )

    items = document_result["sentences"]
    source_items = metadata["sentences"]

    returned_count = document_result[
        "returnedSentenceCount"
    ]

    total_count = document_result[
        "totalSentenceCount"
    ]

    if len(items) != returned_count:

        raise ValueError(
            "Returned sentence count mismatch"
        )

    if len(source_items) != total_count:

        raise ValueError(
            "Total sentence count mismatch"
        )

    if returned_count > total_count:

        raise ValueError(
            "Invalid returned sentence count"
        )

    if document_result["truncated"] != (
        returned_count < total_count
    ):

        raise ValueError(
            "Invalid truncation flag"
        )

    sentences = []

    for index, item in enumerate(items):

        source = source_items[index]

        if source["sentenceIndex"] != index:

            raise ValueError(
                "Sentence index mismatch"
            )

        if item["original"] != source["normalizedText"]:

            raise ValueError(
                "Sentence alignment mismatch"
            )

        public_item = {
            key: deepcopy(value)
            for key, value in item.items()
            if key != "warning"
        }

        for key in _SENTENCE_FIELDS:

            if key in public_item:

                raise ValueError(
                    "Existing sentence field collision: "
                    + key
                )

            public_item[key] = deepcopy(
                source[key]
            )

        sentences.append(public_item)

    return {
        "extractedText": extracted,
        "warnings": deepcopy(warnings),
        "sentences": sentences,
        "analysisVersion": DOCUMENT_RESPONSE_RULE_VERSION,
        "analysisPerformed": document_result[
            "analysisPerformed"
        ],
        "analysisComplete": document_result[
            "analysisComplete"
        ],
        "totalSentenceCount": total_count,
        "returnedSentenceCount": returned_count,
        "truncated": document_result["truncated"],
        "documentAnalysis": _public_document(
            metadata,
            returned_count,
        ),
    }
