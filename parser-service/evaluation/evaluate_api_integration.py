import asyncio
import json

from collections import Counter
from unittest.mock import patch

from fastapi import HTTPException

import main

from main import nlp, analyze_sentence

from document.paragraph_document_analysis import (
    analyze_paragraph_document,
)

from document.document_api_adapter import (
    analyze_api_document,
    DOCUMENT_API_ADAPTER_VERSION,
)

assert DOCUMENT_API_ADAPTER_VERSION == (
    "4.3.3e3b3d1a7a"
)

groups = {}

groups["legacy"] = [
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

groups["recovery"] = targets

prefixes = [
    "I read the report.",
    "The results were surprising.",
    "We need more information.",
    "The experiment was completed.",
    "The researchers collected the data.",
]

groups["multiple"] = [
    prefixes[i % 5]
    + " "
    + targets[i]
    + "\n\n"
    + targets[(i + 7) % 20]
    for i in range(15)
]

groups["newline"] = []

for i in range(10):

    words = targets[i].split()

    sep = [
        "\n",
        "\r\n",
        "\r",
        "\t",
        " \n ",
    ][i % 5]

    groups["newline"].append(
        " ".join(words[:3])
        + sep
        + " ".join(words[3:])
    )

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

groups["limit"] = [
    " ".join(
        ["I study English."] * count
    )
    for count in [9, 10, 11, 15, 20]
]

assert sum(map(len, groups.values())) == 80

passed = Counter()
errors = Counter()
stats = Counter()

case_id = 0

expected_keys = {
    "extractedText",
    "warnings",
    "sentences",
}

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

            if group == "invalid":

                try:

                    asyncio.run(
                        main.analyze(
                            text=text,
                            file=None,
                        )
                    )

                    fail(
                        "validation",
                        "invalid input was accepted",
                    )

                except HTTPException as exc:

                    if exc.status_code != 400:

                        fail(
                            "validation",
                            "unexpected status code",
                        )

                    else:

                        stats["rejected_inputs"] += 1

            else:

                # Verify that the endpoint actually
                # invokes the new adapter.

                with patch.object(
                    main,
                    "analyze_api_document",
                    wraps=analyze_api_document,
                ) as spy:

                    response = asyncio.run(
                        main.analyze(
                            text=text,
                            file=None,
                        )
                    )

                    if spy.call_count != 1:

                        fail(
                            "integration",
                            "adapter call count mismatch",
                        )

                    else:

                        stats["adapter_calls"] += 1

                if set(response) != expected_keys:

                    fail(
                        "schema",
                        "legacy response keys changed",
                    )

                if response["extractedText"] != text:

                    fail(
                        "original",
                        "original text changed",
                    )

                if not isinstance(
                    response["warnings"], list
                ):

                    fail(
                        "schema",
                        "warnings must be list",
                    )

                docs, metadata = (
                    analyze_paragraph_document(
                        nlp, text
                    )
                )

                if not metadata["analysisComplete"]:

                    fail(
                        "coverage",
                        "incomplete document analysis",
                    )

                expected = []

                for doc in docs:

                    for sent in doc.sents:

                        expected.append(
                            analyze_sentence(sent)
                        )

                total = len(expected)

                expected = expected[:10]

                expected = [
                    {
                        k: v
                        for k, v in item.items()
                        if k != "warning"
                    }
                    for item in expected
                ]

                actual = response["sentences"]

                if actual != expected:

                    fail(
                        "consistency",
                        "API differs from document engine",
                    )

                if len(actual) != min(total, 10):

                    fail(
                        "limit",
                        "returned sentence count mismatch",
                    )

                if group == "legacy":

                    baseline = [
                        analyze_sentence(sent)
                        for sent in nlp(text).sents
                    ]

                    baseline = [
                        {
                            k: v
                            for k, v in item.items()
                            if k != "warning"
                        }
                        for item in baseline
                    ]

                    if actual != baseline:

                        fail(
                            "legacy",
                            "legacy SVOC result changed",
                        )

                    stats["legacy_checked"] += 1

                if group in (
                    "recovery",
                    "newline",
                    "multiple",
                ):

                    found = 0

                    for sentence in metadata["sentences"]:

                        for record in sentence[
                            "interrogativeAnalysis"
                        ]:

                            if (
                                record.get("clauseRole") == "S"
                                and (
                                    record.get(
                                        "existentialConstruction"
                                    )
                                    or record.get(
                                        "interrogativePhrase", {}
                                    ).get("type")
                                    == "change_amount_phrase"
                                )
                            ):

                                found += 1

                    expected_count = (
                        2 if group == "multiple" else 1
                    )

                    if found != expected_count:

                        fail(
                            "detection",
                            "target count mismatch",
                        )

                    stats["expected_targets"] += (
                        expected_count
                    )

                    stats["detected_targets"] += found

                if group == "limit":

                    warning_text = (
                        f"\u8868\u793a\u306f\u5148\u982d"
                        f"10\u6587\u307e\u3067\u3067\u3059\u3002"
                    )

                    has_warning = (
                        warning_text in response["warnings"]
                    )

                    if has_warning != (total > 10):

                        fail(
                            "limit",
                            "truncation warning mismatch",
                        )

                    stats["limit_checked"] += 1

                for item in actual:

                    for key in [
                        "original",
                        "pattern",
                        "translation",
                        "parts",
                        "specialConstructions",
                        "constructionCandidates",
                        "mainClauseCandidates",
                        "clauses",
                        "infinitiveSemantics",
                        "gerundAnalysis",
                        "participleAnalysis",
                        "hierarchy",
                        "modifierGraph",
                        "explanation",
                        "notes",
                    ]:

                        if key not in item:

                            fail(
                                "schema",
                                "missing field: " + key,
                            )

                    if "warning" in item:

                        fail(
                            "schema",
                            "internal warning leaked",
                        )

                    stats["sentences_checked"] += 1

                json.dumps(
                    response,
                    ensure_ascii=True,
                    allow_nan=False,
                )

        except Exception as exc:

            fail(
                "runtime",
                type(exc).__name__ + ": " + str(exc),
            )

        passed[group] += int(not failures)

        print("=" * 60)
        print("CASE:", case_id)
        print("GROUP:", group)
        print("ORIGINAL:", repr(text[:200]))
        print("RESULT:", "FAIL" if failures else "PASS")

        if failures:
            print("ERRORS:", failures)

total = sum(passed.values())

print("=" * 60)
print("VERSION:", DOCUMENT_API_ADAPTER_VERSION)
print("TOTAL:", str(total) + "/80")

for group, cases in groups.items():

    print(
        group.upper() + ":",
        str(passed[group]) + "/" + str(len(cases)),
    )

for key in [
    "adapter_calls",
    "rejected_inputs",
    "legacy_checked",
    "sentences_checked",
    "expected_targets",
    "detected_targets",
    "limit_checked",
]:

    print(key.upper() + ":", stats[key])

for category in [
    "integration",
    "schema",
    "original",
    "coverage",
    "consistency",
    "legacy",
    "detection",
    "validation",
    "limit",
    "runtime",
]:

    print(
        category.upper() + " ERRORS:",
        errors[category],
    )

success = (
    total == 80
    and not any(errors.values())
    and stats["adapter_calls"] == 70
    and stats["rejected_inputs"] == 10
    and stats["legacy_checked"] == 20
    and stats["expected_targets"] == 60
    and stats["detected_targets"] == 60
    and stats["limit_checked"] == 5
)

print(
    "EVALUATION:",
    "PASS" if success else "FAIL",
)

raise SystemExit(0 if success else 1)
