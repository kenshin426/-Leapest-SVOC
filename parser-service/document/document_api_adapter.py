from document.paragraph_document_analysis import (
    analyze_paragraph_document,
)


DOCUMENT_API_ADAPTER_VERSION = (
    "4.3.3e3b3d1a7b"
)


def analyze_api_document(
    nlp,
    text,
    sentence_analyzer,
    max_sentences=10,
):

    if not isinstance(text, str):
        raise TypeError("text must be str")

    if (
        not isinstance(max_sentences, int)
        or isinstance(max_sentences, bool)
        or max_sentences < 1
    ):
        raise ValueError(
            "max_sentences must be a positive integer"
        )

    documents, metadata = (
        analyze_paragraph_document(nlp, text)
    )

    sentences = []

    total_sentences = sum(
        len(list(doc.sents))
        for doc in documents
    )

    if total_sentences != metadata["sentenceCount"]:
        raise ValueError(
            "Document sentence count mismatch"
        )

    for doc in documents:

        for sent in doc.sents:

            if len(sentences) >= max_sentences:
                break

            item = sentence_analyzer(sent)

            if not isinstance(item, dict):
                raise TypeError(
                    "Sentence analyzer must return dict"
                )

            if item.get("original") != sent.text:
                raise ValueError(
                    "Sentence text mismatch"
                )

            sentences.append(item)

        if len(sentences) >= max_sentences:
            break

    warnings = []

    if metadata["failedParagraphCount"]:

        warnings.append(
            "\u4e00\u90e8\u306e\u6bb5\u843d\u3092"
            "\u5b89\u5168\u306b\u89e3\u6790\u3067"
            "\u304d\u306a\u304b\u3063\u305f\u305f"
            "\u3081\u3001\u89e3\u6790\u7d50\u679c"
            "\u304b\u3089\u9664\u5916\u3057\u307e"
            "\u3057\u305f\u3002"
        )

    truncated = total_sentences > max_sentences

    if truncated:

        warnings.append(
            f"\u8868\u793a\u306f\u5148\u982d"
            f"{max_sentences}\u6587\u307e\u3067"
            "\u3067\u3059\u3002"
        )

    return {
        "ruleVersion": DOCUMENT_API_ADAPTER_VERSION,
        "analysisPerformed": metadata["analysisPerformed"],
        "analysisComplete": metadata["analysisComplete"],
        "sentences": sentences,
        "warnings": warnings,
        "totalSentenceCount": total_sentences,
        "returnedSentenceCount": len(sentences),
        "truncated": truncated,
        "documentAnalysis": metadata,
    }
