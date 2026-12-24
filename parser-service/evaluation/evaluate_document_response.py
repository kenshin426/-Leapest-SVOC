import asyncio
import json

from copy import deepcopy
from collections import Counter
from unittest.mock import patch

from fastapi import HTTPException

import main
import document.paragraph_document_analysis as paragraph_module

from main import nlp, analyze_sentence

from document.document_api_adapter import (
    analyze_api_document,
    DOCUMENT_API_ADAPTER_VERSION,
)

from document.document_response import (
    build_document_response,
    DOCUMENT_RESPONSE_RULE_VERSION,
)

from document.normalized_document_analysis import (
    analyze_normalized_document,
)

from document.text_normalization import (
    normalize_text,
    map_original_span,
    crosses_paragraph_break,
)

assert DOCUMENT_API_ADAPTER_VERSION == (
    "4.3.3e3b3d1a7b"
)

assert DOCUMENT_RESPONSE_RULE_VERSION == (
    "4.3.3e3b3d1a7b"
)

legacy = [
    "I study English.",
    "She is happy.",
    "Birds fly.",
    "He gave me a book.",
    "They elected him president.",
    "I found the book interesting.",
    "She enjoys reading books.",
    "To study English is important.",
    "Reading books is fun.",
    "I want to study abroad.",
    "He stopped to rest.",
    "He stopped smoking.",
    "It is important to study.",
    "I found it difficult to answer.",
    "The book written by him is famous.",
    "The girl standing there is my sister.",
    "I know where he lives.",
    "I remember the day when we met.",
    "Had I known it, I would have helped.",
    "He is too tired to walk.",
]

targets = [
    "How much there was is not known.",
    "How much money there was has been established.",
    "How many seats there are must be clarified.",
    "How much water there is must be verified.",
    "How many people there are must be estimated.",
    "How much the temperature fell must be confirmed.",
    "How much the price increased is disputed.",
    "How much the population grew will be investigated.",
    "How much the pressure decreased must be confirmed.",
    "How much the pressure will rise must be estimated.",
    "How much sales increased is disputed.",
    "How much annual sales increased must be determined.",
    "How much monthly sales rose has been established.",
    "How much the sales increased must be verified.",
    "How much total sales decreased will be examined.",
    "How much the price has increased must be estimated.",
    "How much fuel there was has been estimated.",
    "How much the volume decreased must be estimated.",
    "How many books there are will be investigated.",
    "How much the sales have increased must be estimated.",
]

prefixes = [
    "I read the report.",
    "The results were surprising.",
    "We need more information.",
    "The experiment was completed.",
    "The researchers collected the data.",
]

groups = {}

groups["legacy"] = legacy
groups["interrogative"] = targets

groups["multiple"] = [
    prefixes[i % 5]
    + " "
    + targets[i]
    + ["\n\n", "\r\n\r\n", "\n \n"][i % 3]
    + targets[(i + 7) % 20]
    for i in range(20)
]

groups["location"] = []

for i in range(15):

    words = targets[i].split()

    sep = [
        "\n",
        "\r\n",
        "\r",
        "\t",
        " \n ",
    ][i % 5]

    wrapped = (
        " ".join(words[:3])
        + sep
        + " ".join(words[3:])
    )

    groups["location"].append(
        prefixes[i % 5]
        + "\n\n"
        + wrapped
    )

groups["limit"] = [
    " ".join(
        ["I study English."] * count
    )
    for count in [
        1, 5, 9, 10, 11,
        12, 15, 20, 25, 30,
    ]
]

groups["invalid"] = [
    "",
    " ",
    "\n",
    "\r\n",
    "\t",
    "\n\n",
    "\u3000",
    "\u00a0",
    " \t\r\n ",
    "A" * 6001,
]

failure_marker = (
    "The simulated paragraph was rejected."
)

groups["partial"] = [
    failure_marker + "\n\n" + targets[0],
    targets[1] + "\n\n" + failure_marker,
    targets[2] + "\n\n" + failure_marker
        + "\n\n" + targets[3],
    failure_marker + "\n\n" + failure_marker
        + "\n\n" + targets[4],
    failure_marker,
]

assert sum(map(len, groups.values())) == 100

sentence_fields = {
    "sentenceIndex",
    "paragraphIndex",
    "paragraphSentenceIndex",
    "sourceLocation",
    "tokenLocations",
    "interrogativeAnalysis",
}

response_fields = {
    "extractedText",
    "warnings",
    "sentences",
    "analysisVersion",
    "analysisPerformed",
    "analysisComplete",
    "totalSentenceCount",
    "returnedSentenceCount",
    "truncated",
    "documentAnalysis",
}


def injected_analysis(model, text):

    if text == failure_marker:

        return None, {
            "normalizedText": text,
            "analysisPerformed": False,
            "skipReason": "invalid_dependency_tree",
            "dependencyTreeValid": False,
            "warnings": [
                "simulated_dependency_failure"
            ],
            "sentenceBoundaryRecovery": None,
            "documentRecovery": None,
        }

    return analyze_normalized_document(
        model, text
    )


def is_target(record):

    return (
        record.get("clauseRole") == "S"
        and (
            record.get("existentialConstruction")
            or record.get(
                "interrogativePhrase", {}
            ).get("type") == "change_amount_phrase"
        )
    )


passed = Counter()
errors = Counter()
stats = Counter()

case_id = 0

for group, cases in groups.items():

    for text in cases:

        case_id += 1
        failures = []

        def fail(category, message):

            errors[category] += 1

            failures.append(
                category + ": " + message
            )

        try:

            all_failed = (
                group == "partial"
                and text == failure_marker
            )

            if group == "invalid" or all_failed:

                expected_status = (
                    422 if all_failed else 400
                )

                try:

                    if all_failed:

                        with patch.object(
                            paragraph_module,
                            "analyze_normalized_document",
                            side_effect=injected_analysis,
                        ):

                            asyncio.run(
                                main.analyze(
                                    text=text,
                                    file=None,
                                )
                            )

                    else:

                        asyncio.run(
                            main.analyze(
                                text=text,
                                file=None,
                            )
                        )

                    fail(
                        "validation",
                        "invalid input accepted",
                    )

                except HTTPException as exc:

                    if exc.status_code != expected_status:

                        fail(
                            "validation",
                            "unexpected status code",
                        )

                    else:

                        stats["rejected_inputs"] += 1

                if all_failed:
                    stats["all_failed_cases"] += 1

            else:

                if group == "partial":

                    with patch.object(
                        paragraph_module,
                        "analyze_normalized_document",
                        side_effect=injected_analysis,
                    ):

                        internal = analyze_api_document(
                            nlp,
                            text,
                            analyze_sentence,
                        )

                        response = asyncio.run(
                            main.analyze(
                                text=text,
                                file=None,
                            )
                        )

                else:

                    internal = analyze_api_document(
                        nlp,
                        text,
                        analyze_sentence,
                    )

                    response = asyncio.run(
                        main.analyze(
                            text=text,
                            file=None,
                        )
                    )

                metadata = internal[
                    "documentAnalysis"
                ]

                public = response[
                    "documentAnalysis"
                ]

                if set(response) != response_fields:

                    fail(
                        "schema",
                        "response field mismatch",
                    )

                if response["analysisVersion"] != (
                    DOCUMENT_RESPONSE_RULE_VERSION
                ):

                    fail(
                        "schema",
                        "incorrect version",
                    )

                if response["extractedText"] != text:

                    fail(
                        "original",
                        "original text changed",
                    )

                if "characterMap" in public["normalization"]:

                    fail(
                        "schema",
                        "internal character map leaked",
                    )

                if "sentences" in public:

                    fail(
                        "schema",
                        "duplicate sentence data",
                    )

                if "originalText" in public:

                    fail(
                        "schema",
                        "duplicate original text",
                    )

                for key in [
                    "analysisPerformed",
                    "analysisComplete",
                    "totalSentenceCount",
                    "returnedSentenceCount",
                    "truncated",
                ]:

                    if response[key] != internal[key]:

                        fail(
                            "metadata",
                            "field mismatch: " + key,
                        )

                norm = normalize_text(text)
                normalized = norm["normalizedText"]

                if public["normalizedText"] != normalized:

                    fail(
                        "normalization",
                        "normalized text mismatch",
                    )

                for key, value in (
                    public["normalization"].items()
                ):

                    if value != norm[key]:

                        fail(
                            "normalization",
                            "normalization metadata mismatch",
                        )

                if public["paragraphCount"] != len(
                    public["paragraphs"]
                ):

                    fail(
                        "metadata",
                        "paragraph count mismatch",
                    )

                returned_count = len(
                    response["sentences"]
                )

                total_count = metadata[
                    "sentenceCount"
                ]

                if returned_count != min(total_count, 10):

                    fail(
                        "limit",
                        "returned count mismatch",
                    )

                if response["truncated"] != (
                    total_count > 10
                ):

                    fail(
                        "limit",
                        "incorrect truncation flag",
                    )

                if response["returnedSentenceCount"] != (
                    returned_count
                ):

                    fail(
                        "metadata",
                        "incorrect returned count",
                    )

                if response["totalSentenceCount"] != (
                    total_count
                ):

                    fail(
                        "metadata",
                        "incorrect total count",
                    )

                conventions = public[
                    "indexConventions"
                ]

                if conventions != {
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
                }:

                    fail(
                        "index",
                        "index conventions mismatch",
                    )

                def check_location(loc, paragraph_range):

                    a = loc["originalStart"]
                    b = loc["originalEnd"]

                    x = loc["normalizedStart"]
                    y = loc["normalizedEnd"]

                    if not 0 <= a <= b <= len(text):

                        fail(
                            "index",
                            "invalid original range",
                        )

                        return

                    if not 0 <= x <= y <= len(normalized):

                        fail(
                            "index",
                            "invalid normalized range",
                        )

                        return

                    if text[a:b] != loc["originalText"]:

                        fail(
                            "mapping",
                            "original slice mismatch",
                        )

                    if normalized[x:y] != loc["normalizedText"]:

                        fail(
                            "mapping",
                            "normalized slice mismatch",
                        )

                    reverse = map_original_span(
                        norm, a, b
                    )

                    if (
                        reverse["normalizedStart"] != x
                        or reverse["normalizedEnd"] != y
                    ):

                        fail(
                            "mapping",
                            "roundtrip mismatch",
                        )

                    pa, pb = paragraph_range

                    if not pa <= x <= y <= pb:

                        fail(
                            "crossing",
                            "location outside paragraph",
                        )

                    if crosses_paragraph_break(
                        norm, x, y
                    ):

                        fail(
                            "crossing",
                            "location crosses paragraph",
                        )

                    stats["locations_checked"] += 1

                all_returned_indices = []

                for pi, paragraph in enumerate(
                    public["paragraphs"]
                ):

                    ref = metadata["paragraphs"][pi]

                    expected = [
                        i
                        for i in ref["sentenceIndices"]
                        if i < returned_count
                    ]

                    if paragraph["returnedSentenceIndices"] != expected:

                        fail(
                            "limit",
                            "paragraph visibility mismatch",
                        )

                    if paragraph["returnedSentenceCount"] != len(expected):

                        fail(
                            "metadata",
                            "paragraph returned count mismatch",
                        )

                    all_returned_indices.extend(
                        expected
                    )

                    original_fields = {
                        key: value
                        for key, value in paragraph.items()
                        if key not in {
                            "returnedSentenceIndices",
                            "returnedSentenceCount",
                        }
                    }

                    if original_fields != ref:

                        fail(
                            "metadata",
                            "paragraph metadata changed",
                        )

                    loc = paragraph[
                        "sourceLocation"
                    ]

                    check_location(
                        loc,
                        (
                            loc["normalizedStart"],
                            loc["normalizedEnd"],
                        ),
                    )

                    stats["paragraphs_checked"] += 1

                if all_returned_indices != list(
                    range(returned_count)
                ):

                    fail(
                        "index",
                        "returned sentence indices mismatch",
                    )

                found = 0

                for si, item in enumerate(
                    response["sentences"]
                ):

                    ref = metadata["sentences"][si]

                    old_item = {
                        key: value
                        for key, value in item.items()
                        if key not in sentence_fields
                    }

                    old_reference = {
                        key: value
                        for key, value in (
                            internal["sentences"][si].items()
                        )
                        if key != "warning"
                    }

                    if old_item != old_reference:

                        fail(
                            "legacy",
                            "legacy sentence fields changed",
                        )

                    for key in sentence_fields:

                        if item[key] != ref[key]:

                            fail(
                                "consistency",
                                "sentence field mismatch: "
                                + key,
                            )

                    if item["sentenceIndex"] != si:

                        fail(
                            "index",
                            "incorrect sentence index",
                        )

                    paragraph = public["paragraphs"][
                        item["paragraphIndex"]
                    ]

                    ploc = paragraph["sourceLocation"]

                    paragraph_range = (
                        ploc["normalizedStart"],
                        ploc["normalizedEnd"],
                    )

                    check_location(
                        item["sourceLocation"],
                        paragraph_range,
                    )

                    if item["original"] != (
                        item["sourceLocation"]["normalizedText"]
                    ):

                        fail(
                            "mapping",
                            "sentence text mismatch",
                        )

                    token_locations = item[
                        "tokenLocations"
                    ]

                    token_ids = [
                        loc["tokenIndex"]
                        for loc in token_locations
                    ]

                    if token_ids != list(
                        range(
                            item["sourceLocation"][
                                "startTokenIndex"
                            ],
                            item["sourceLocation"][
                                "endTokenIndex"
                            ],
                        )
                    ):

                        fail(
                            "index",
                            "sentence token range mismatch",
                        )

                    for loc in token_locations:

                        check_location(
                            loc,
                            paragraph_range,
                        )

                        if loc["tokenIndex"] != (
                            paragraph["documentTokenOffset"]
                            + loc["paragraphTokenIndex"]
                        ):

                            fail(
                                "index",
                                "global token offset mismatch",
                            )

                        stats["tokens_checked"] += 1

                    for record in item[
                        "interrogativeAnalysis"
                    ]:

                        if is_target(record):
                            found += 1

                        locations = record[
                            "sourceLocations"
                        ]

                        for key, loc in locations.items():

                            if not isinstance(loc, dict):
                                continue

                            check_location(
                                loc,
                                paragraph_range,
                            )

                            indices = loc[
                                "sentenceTokenIndices"
                            ]

                            if any(
                                not 0 <= i < len(token_ids)
                                for i in indices
                            ):

                                fail(
                                    "index",
                                    "record index out of range",
                                )

                                continue

                            expected_ids = [
                                token_ids[i]
                                for i in indices
                            ]

                            if loc["documentTokenIndices"] != expected_ids:

                                fail(
                                    "index",
                                    "record token indices mismatch",
                                )

                            for token_loc in loc[
                                "tokenLocations"
                            ]:

                                check_location(
                                    token_loc,
                                    paragraph_range,
                                )

                                if token_loc["tokenIndex"] not in expected_ids:

                                    fail(
                                        "index",
                                        "record token outside group",
                                    )

                        stats["records_checked"] += 1

                    stats["sentences_checked"] += 1

                if group == "legacy":

                    baseline = [
                        {
                            key: value
                            for key, value in (
                                analyze_sentence(sent).items()
                            )
                            if key != "warning"
                        }
                        for sent in nlp(text).sents
                    ]

                    actual = [
                        {
                            key: value
                            for key, value in item.items()
                            if key not in sentence_fields
                        }
                        for item in response["sentences"]
                    ]

                    if actual != baseline:

                        fail(
                            "legacy",
                            "raw spaCy baseline changed",
                        )

                    stats["legacy_checked"] += 1

                expected_targets = {
                    "interrogative": 1,
                    "multiple": 2,
                    "location": 1,
                }.get(group)

                if group == "partial":

                    expected_targets = sum(
                        part in targets
                        for part in text.split("\n\n")
                    )

                    expected_failed = text.count(
                        failure_marker
                    )

                    if public["failedParagraphCount"] != expected_failed:

                        fail(
                            "partial",
                            "failed paragraph count mismatch",
                        )

                    if response["analysisComplete"]:

                        fail(
                            "partial",
                            "partial analysis marked complete",
                        )

                    if not response["analysisPerformed"]:

                        fail(
                            "partial",
                            "successful paragraphs missing",
                        )

                    if not internal["warnings"]:

                        fail(
                            "partial",
                            "missing partial warning",
                        )

                    stats["partial_cases"] += 1

                elif not response["analysisComplete"]:

                    fail(
                        "coverage",
                        "unexpected incomplete analysis",
                    )

                if expected_targets is not None:

                    if found != expected_targets:

                        fail(
                            "detection",
                            "target count mismatch",
                        )

                    stats["expected_targets"] += (
                        expected_targets
                    )

                    stats["detected_targets"] += found

                if group == "limit":

                    stats["limit_cases"] += 1

                    if total_count > 10:
                        stats["truncated_cases"] += 1

                # Verify that public response data
                # does not share mutable objects with
                # the internal analysis result.

                before = deepcopy(internal)

                isolated = build_document_response(
                    text,
                    response["warnings"],
                    internal,
                )

                if isolated != response:

                    fail(
                        "consistency",
                        "response builder mismatch",
                    )

                isolated["sentences"][0][
                    "tokenLocations"
                ].clear()

                isolated["documentAnalysis"][
                    "paragraphs"
                ].clear()

                isolated["warnings"].append(
                    "mutation_test"
                )

                if internal != before:

                    fail(
                        "mutation",
                        "internal result was mutated",
                    )

                stats["mutation_checks"] += 1

                json.dumps(
                    response,
                    ensure_ascii=True,
                    allow_nan=False,
                )

                stats["serialized_responses"] += 1

        except Exception as exc:

            fail(
                "runtime",
                type(exc).__name__ + ": " + str(exc),
            )

        passed[group] += int(not failures)

        print("=" * 65)
        print("CASE:", case_id)
        print("GROUP:", group)
        print("ORIGINAL:", repr(text[:200]))
        print("RESULT:", "FAIL" if failures else "PASS")

        if failures:
            print("ERRORS:", failures)

total = sum(passed.values())

print("=" * 65)
print("VERSION:", DOCUMENT_RESPONSE_RULE_VERSION)
print("TOTAL:", str(total) + "/100")

for group, cases in groups.items():

    print(
        group.upper() + ":",
        str(passed[group]) + "/" + str(len(cases)),
    )

for key in [
    "legacy_checked",
    "paragraphs_checked",
    "sentences_checked",
    "tokens_checked",
    "records_checked",
    "locations_checked",
    "expected_targets",
    "detected_targets",
    "rejected_inputs",
    "limit_cases",
    "truncated_cases",
    "partial_cases",
    "all_failed_cases",
    "mutation_checks",
    "serialized_responses",
]:

    print(
        key.upper() + ":",
        stats[key],
    )

for category in [
    "schema",
    "original",
    "normalization",
    "metadata",
    "legacy",
    "consistency",
    "index",
    "mapping",
    "crossing",
    "detection",
    "limit",
    "validation",
    "partial",
    "coverage",
    "mutation",
    "runtime",
]:

    print(
        category.upper() + " ERRORS:",
        errors[category],
    )

success = (
    total == 100
    and not any(errors.values())
    and stats["legacy_checked"] == 20
    and stats["expected_targets"] == 80
    and stats["detected_targets"] == 80
    and stats["rejected_inputs"] == 11
    and stats["limit_cases"] == 10
    and stats["truncated_cases"] == 6
    and stats["partial_cases"] == 4
    and stats["all_failed_cases"] == 1
    and stats["mutation_checks"] == 89
    and stats["serialized_responses"] == 89
)

print(
    "EVALUATION:",
    "PASS" if success else "FAIL",
)

raise SystemExit(0 if success else 1)
