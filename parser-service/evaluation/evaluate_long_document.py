import json
from copy import deepcopy
from collections import Counter
from unittest.mock import patch

from main import nlp

import document.paragraph_document_analysis as paragraph_module

from document.paragraph_document_analysis import (
    analyze_paragraph_document,
    PARAGRAPH_DOCUMENT_RULE_VERSION,
)

from document.normalized_document_analysis import (
    analyze_normalized_document,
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

from analysis.implicit_relative_analysis import (
    analyze_implicit_relatives,
)

from document.text_normalization import (
    normalize_text,
    validate_normalization,
    map_original_span,
    crosses_paragraph_break,
)

EVALUATION_VERSION = "4.3.3e3b3d1a6-3"

assert PARAGRAPH_DOCUMENT_RULE_VERSION == (
    "4.3.3e3b3d1a6e"
)

# ============================================================
# 1. Dataset
# ============================================================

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

suffixes = [
    "We will investigate further.",
    "The answer is still unknown.",
    "They published the results.",
    "More research is necessary.",
    "The data will be reviewed.",
]

negatives = [
    "How much did the price increase? Nobody knows.",
    "How many seats are there? They must be counted.",
    "The price increased. It must be estimated.",
    "Sales increased. It is disputed.",
    "How much water evaporated is unknown. We will check.",
    "How many books were sold is unknown. They will ask.",
    "I wonder how much he earns. She knows.",
    "Where he lives is unknown. We will ask.",
    "How much sales increased the cost is unknown. We will check.",
    "How much sales increased will be painted. We know.",
]

groups = {
    "historical": [],
    "long_document": [],
    "ocr_layout": [],
    "legacy": [],
    "protected": [],
    "edge": [],
}


def add(
    group,
    parts,
    expected_sentences=None,
    expected_targets=None,
    separator="\n\n",
    mode="normal",
    failed_parts=None,
):

    text = separator.join(parts)

    groups[group].append({
        "text": text,
        "parts": parts,
        "expectedSentences": expected_sentences,
        "expectedTargets": expected_targets or [],
        "mode": mode,
        "failedParts": failed_parts or [],
    })


def wrap(text, sep, position):

    words = text.split(" ")

    return (
        " ".join(words[:position])
        + sep
        + " ".join(words[position:])
    )


# ------------------------------------------------------------
# Historical 100 cases
# ------------------------------------------------------------

for t in targets:

    add(
        "historical",
        [t],
        [t],
        [t],
    )

for i in range(15):

    t = targets[i]
    p = prefixes[i % 5]

    add(
        "historical",
        [p + " " + t],
        [p, t],
        [t],
    )

for i in range(15):

    t = targets[i]
    s = suffixes[i % 5]

    add(
        "historical",
        [t + " " + s],
        [t, s],
        [t],
    )

for i in range(15):

    t = targets[i]
    p = prefixes[i % 5]
    s = suffixes[i % 5]

    add(
        "historical",
        [p + " " + t + " " + s],
        [p, t, s],
        [t],
    )

for i in range(15):

    a = targets[i]
    b = targets[(i + 7) % 20]
    p = prefixes[i % 5]

    add(
        "historical",
        [a + " " + p + " " + b],
        [a, p, b],
        [a, b],
    )

for text in negatives:

    add(
        "historical",
        [text],
        mode="negative",
    )

historical_newlines = [
    (
        "How much the price increased\nis disputed.",
        [targets[6]],
        [targets[6]],
    ),
    (
        "How much sales increased\r\nis disputed.",
        [targets[10]],
        [targets[10]],
    ),
    (
        "How much money there was\nis not known.",
        ["How much money there was is not known."],
        ["How much money there was is not known."],
    ),
    (
        "How many seats there are\r\nmust be clarified.",
        [targets[2]],
        [targets[2]],
    ),
    (
        "How much annual sales increased\nmust be determined.",
        [targets[11]],
        [targets[11]],
    ),
    (
        "The price increased.\nIt must be estimated.",
        ["The price increased.", "It must be estimated."],
        [],
    ),
    (
        "How much did sales increase?\nNobody knows.",
        ["How much did sales increase?", "Nobody knows."],
        [],
    ),
    (
        "I read the report.\n" + targets[0],
        ["I read the report.", targets[0]],
        [targets[0]],
    ),
    (
        targets[5] + "\nWe will check.",
        [targets[5], "We will check."],
        [targets[5]],
    ),
]

for text, sentences, expected in historical_newlines:

    add(
        "historical",
        [text],
        sentences,
        expected,
    )

add(
    "historical",
    [targets[1], targets[6]],
    [targets[1], targets[6]],
    [targets[1], targets[6]],
)

assert len(groups["historical"]) == 100

# ------------------------------------------------------------
# Long documents: 60 cases
# ------------------------------------------------------------

for i in range(60):

    a = targets[i % 20]
    b = targets[(i + 7) % 20]

    p = prefixes[i % 5]
    s = suffixes[(i + 1) % 5]

    blocks = [
        [p, a, s],
        [b, prefixes[(i + 2) % 5]],
    ]

    if i >= 20:

        c = targets[(i + 13) % 20]

        blocks.append([
            suffixes[(i + 3) % 5],
            c,
        ])

    if i >= 40:

        blocks.append([
            "The study continued for several years.",
            "The findings were published last month.",
        ])

    sentences = [
        sentence
        for block in blocks
        for sentence in block
    ]

    expected = [
        sentence
        for sentence in sentences
        if sentence in targets
    ]

    add(
        "long_document",
        [" ".join(block) for block in blocks],
        sentences,
        expected,
        separator=[
            "\n\n",
            "\r\n\r\n",
            "\n \n",
        ][i % 3],
    )

# ------------------------------------------------------------
# PDF / OCR layout: 40 cases
# ------------------------------------------------------------

for i in range(40):

    t = targets[i % 20]
    p = prefixes[i % 5]
    s = suffixes[i % 5]

    sep = [
        "\n",
        "\r\n",
        "\r",
        "\t\r\n\t",
        " \n  ",
    ][i % 5]

    wrapped = wrap(
        t,
        sep,
        2 + i % 3,
    )

    if i < 20:

        parts = [
            p + "\n" + wrapped + "\r\n" + s
        ]

    else:

        parts = [
            p + "\n" + wrapped,
            s,
        ]

    add(
        "ocr_layout",
        parts,
        [p, t, s],
        [t],
    )

# ------------------------------------------------------------
# Legacy constructions: 40 cases
# ------------------------------------------------------------

legacy = [
    "I wonder where he lives.",
    "I know when she arrived.",
    "I understand why he left.",
    "She explained how the machine worked.",
    "Where he lives is unknown.",
    "When she arrived is unclear.",
    "Why he left remains a mystery.",
    "How she solved the problem is unknown.",
    "I wonder how much he earns.",
    "She asked how many books he had.",
    "I know how tall he is.",
    "I wonder how quickly she can run.",
    "This is where he lives.",
    "That is when it happened.",
    "This is why I left.",
    "This is how the machine works.",
    "I remember the day when we met.",
    "This is the place where we stayed.",
    "I know the reason why she left.",
    "He put the book where I could find it.",
]

for i, sentence in enumerate(legacy):

    add(
        "legacy",
        [sentence],
        [sentence],
        mode="legacy",
    )

    add(
        "legacy",
        [
            prefixes[i % 5] + " " + sentence,
            suffixes[i % 5],
        ],
        [
            prefixes[i % 5],
            sentence,
            suffixes[i % 5],
        ],
        mode="legacy",
    )

# ------------------------------------------------------------
# Protected constructions: 40 cases
# ------------------------------------------------------------

fragment_pairs = [
    ("How much there was", "is not known."),
    ("How much money there was", "has been established."),
    ("How many seats there are", "must be clarified."),
    ("How much water there is", "must be verified."),
    ("How many people there are", "must be estimated."),
    ("How much the temperature fell", "must be confirmed."),
    ("How much the price increased", "is disputed."),
    ("How much the population grew", "will be investigated."),
    ("How much sales increased", "is disputed."),
    ("How much annual sales increased", "must be determined."),
]

for a, b in fragment_pairs:

    for separator in ["\n\n", "\r\n\r\n"]:

        add(
            "protected",
            [a, b],
            mode="protected",
            separator=separator,
        )

for text in negatives:

    add(
        "protected",
        [text],
        mode="negative",
    )

    add(
        "protected",
        [text, "We need more information."],
        mode="negative",
    )

# ------------------------------------------------------------
# Edge and partial analysis: 20 cases
# ------------------------------------------------------------

empty_inputs = [
    "",
    " ",
    "\n",
    "\r\n",
    "\n\n",
    "\t",
    "\u3000",
    "\u00a0",
    " \t\r\n ",
    "\r\n\r\n",
]

for text in empty_inputs:

    groups["edge"].append({
        "text": text,
        "parts": [],
        "expectedSentences": [],
        "expectedTargets": [],
        "mode": "empty",
        "failedParts": [],
    })

# Inject a controlled paragraph rejection.
# This tests partial-result handling independently
# of the statistical parser.

failure_marker = "The simulated paragraph was rejected."

for i in range(10):

    t = targets[i]
    p = prefixes[i % 5]

    if i < 3:

        parts = [failure_marker, t, p]

    elif i < 6:

        parts = [t, failure_marker, p]

    elif i < 9:

        parts = [p, t, failure_marker]

    else:

        parts = [failure_marker]

    valid = [
        part for part in parts
        if part != failure_marker
    ]

    add(
        "edge",
        parts,
        valid,
        [t] if t in valid else [],
        mode="partial",
        failed_parts=[failure_marker],
    )

assert {
    k: len(v) for k, v in groups.items()
} == {
    "historical": 100,
    "long_document": 60,
    "ocr_layout": 40,
    "legacy": 40,
    "protected": 40,
    "edge": 20,
}

assert sum(map(len, groups.values())) == 300

# ============================================================
# 2. Evaluation helpers
# ============================================================

def snapshot(doc):

    return [
        (
            t.text,
            t.idx,
            t.whitespace_,
            t.pos_,
            t.tag_,
            t.lemma_,
            str(t.morph),
            t.dep_,
            t.head.i,
            t.is_sent_start,
            t.ent_iob_,
            t.ent_type_,
        )
        for t in doc
    ]


def strip_locations(records):

    result = deepcopy(records)

    for record in result:
        record.pop("sourceLocations", None)

    return result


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


reference_cache = {}


def reference(text):

    if text not in reference_cache:

        reference_cache[text] = (
            analyze_normalized_document(nlp, text)
        )

    return reference_cache[text]


def injected_analysis(model, text):

    if text == failure_marker:

        return None, {
            "normalizedText": text,
            "analysisPerformed": False,
            "skipReason": "invalid_dependency_tree",
            "dependencyTreeValid": False,
            "warnings": [
                "simulated_dependency_validation_failure"
            ],
            "sentenceBoundaryRecovery": None,
            "documentRecovery": None,
        }

    return analyze_normalized_document(model, text)


# ============================================================
# 3. Evaluation
# ============================================================

passed = Counter()
errors = Counter()
stats = Counter()

case_id = 0

for group, cases in groups.items():

    for case in cases:

        case_id += 1

        text = case["text"]
        parts = case["parts"]
        mode = case["mode"]

        failures = []

        def fail(category, message):

            errors[category] += 1

            failures.append(
                category + ": " + message
            )

        try:

            if mode == "partial":

                with patch.object(
                    paragraph_module,
                    "analyze_normalized_document",
                    side_effect=injected_analysis,
                ):

                    docs, result = (
                        analyze_paragraph_document(
                            nlp, text
                        )
                    )

            else:

                docs, result = (
                    analyze_paragraph_document(
                        nlp, text
                    )
                )

            norm = result["normalization"]
            normalized = result["normalizedText"]

            if not validate_normalization(norm):

                fail(
                    "normalization",
                    "invalid normalization",
                )

            if result["originalText"] != text:

                fail("original", "original text changed")

            if normalized != normalize_text(text)["normalizedText"]:

                fail("normalization", "unexpected normalized text")

            paragraphs = result["paragraphs"]
            sentences = result["sentences"]

            if result["paragraphCount"] != len(parts):

                fail("paragraph", "paragraph count mismatch")

            if [
                p["sourceLocation"]["originalText"]
                for p in paragraphs
            ] != parts:

                fail("paragraph", "paragraph source mismatch")

            expected_failed = sum(
                part in case["failedParts"]
                for part in parts
            )

            expected_analyzed = (
                len(parts) - expected_failed
            )

            if result["failedParagraphCount"] != expected_failed:

                fail("partial", "failed paragraph count mismatch")

            if result["analyzedParagraphCount"] != expected_analyzed:

                fail("coverage", "analyzed paragraph count mismatch")

            if len(docs) != expected_analyzed:

                fail("coverage", "missing or extra documents")

            if result["analysisPerformed"] != bool(expected_analyzed):

                fail("coverage", "incorrect analysis flag")

            expected_complete = (
                bool(parts) and expected_failed == 0
            )

            if result["analysisComplete"] != expected_complete:

                fail("coverage", "incorrect completion flag")

            if mode == "empty":

                if result["skipReason"] != (
                    "empty_or_whitespace_only"
                ):

                    fail("skip", "incorrect empty skip reason")

                if result["dependencyTreeValid"] is not None:

                    fail("metadata", "unexpected empty tree flag")

                stats["empty_cases"] += 1

            elif mode == "partial":

                if result["dependencyTreeValid"] is not False:

                    fail("partial", "incorrect partial tree flag")

                if expected_analyzed:

                    if "partial_document_analysis" not in result["warnings"]:

                        fail("partial", "missing partial warning")

                    if result["skipReason"] is not None:

                        fail("partial", "unexpected document skip")

                else:

                    if result["skipReason"] != (
                        "no_analyzable_paragraph"
                    ):

                        fail("partial", "missing all-failed reason")

                stats["partial_cases"] += 1

            else:

                if result["dependencyTreeValid"] is not True:

                    fail("dependency", "invalid document tree flag")

                if result["skipReason"] is not None:

                    fail("skip", "unexpected skip reason")

            if result["sentenceCount"] != len(sentences):

                fail("metadata", "sentence count mismatch")

            if result["tokenCount"] != sum(map(len, docs)):

                fail("metadata", "token count mismatch")

            expected_sentences = case["expectedSentences"]

            if expected_sentences is not None:

                actual_sentences = [
                    s["normalizedText"]
                    for s in sentences
                ]

                if actual_sentences != expected_sentences:

                    fail(
                        "boundary",
                        "unexpected sentence segmentation: "
                        + repr(actual_sentences),
                    )

            def check_location(loc, paragraph_range):

                a = loc["originalStart"]
                b = loc["originalEnd"]

                x = loc["normalizedStart"]
                y = loc["normalizedEnd"]

                if not 0 <= a <= b <= len(text):

                    fail("index", "original offset out of range")
                    return

                if not 0 <= x <= y <= len(normalized):

                    fail("index", "normalized offset out of range")
                    return

                if text[a:b] != loc["originalText"]:

                    fail("mapping", "original slice mismatch")

                if normalized[x:y] != loc["normalizedText"]:

                    fail("mapping", "normalized slice mismatch")

                reverse = map_original_span(norm, a, b)

                if (
                    reverse["normalizedStart"] != x
                    or reverse["normalizedEnd"] != y
                ):

                    fail("mapping", "roundtrip mismatch")

                pa, pb = paragraph_range

                if not pa <= x <= y <= pb:

                    fail("crossing", "location outside paragraph")

                if crosses_paragraph_break(norm, x, y):

                    fail("crossing", "location crosses paragraph")

                stats["locations_checked"] += 1

            token_offset = 0
            sentence_offset = 0
            doc_index = 0

            all_token_indices = []
            found_targets = []

            for pi, paragraph in enumerate(paragraphs):

                stats["paragraphs_checked"] += 1

                ploc = paragraph["sourceLocation"]

                paragraph_range = (
                    ploc["normalizedStart"],
                    ploc["normalizedEnd"],
                )

                check_location(ploc, paragraph_range)

                if paragraph["paragraphIndex"] != pi:

                    fail("index", "paragraph index mismatch")

                if paragraph["documentTokenOffset"] != token_offset:

                    fail("index", "paragraph token offset mismatch")

                if paragraph["documentSentenceOffset"] != sentence_offset:

                    fail("index", "paragraph sentence offset mismatch")

                part = ploc["originalText"]

                if not paragraph["analysisPerformed"]:

                    if part not in case["failedParts"]:

                        fail("coverage", "unexpected failed paragraph")

                    if (
                        paragraph["tokenCount"]
                        or paragraph["sentenceCount"]
                        or paragraph["sentenceIndices"]
                    ):

                        fail("partial", "failed paragraph has output")

                    continue

                if part in case["failedParts"]:

                    fail("partial", "rejected paragraph was analyzed")

                doc = docs[doc_index]
                doc_index += 1

                if not _doc_validate_tree(doc):

                    fail("dependency", "invalid paragraph tree")

                if doc.text != ploc["normalizedText"]:

                    fail("text", "paragraph text mismatch")

                ref_doc, ref_result = reference(part)

                if ref_doc is None:

                    fail("consistency", "missing reference document")
                    continue

                if snapshot(doc) != snapshot(ref_doc):

                    fail("consistency", "independent parse differs")

                local_sentences = list(doc.sents)

                if paragraph["tokenCount"] != len(doc):

                    fail("metadata", "paragraph token count mismatch")

                if paragraph["sentenceCount"] != len(local_sentences):

                    fail("metadata", "paragraph sentence count mismatch")

                expected_indices = list(
                    range(
                        sentence_offset,
                        sentence_offset + len(local_sentences),
                    )
                )

                if paragraph["sentenceIndices"] != expected_indices:

                    fail("index", "paragraph sentence indices mismatch")

                for si, sent in enumerate(local_sentences):

                    global_si = sentence_offset + si

                    item = sentences[global_si]

                    if item["sentenceIndex"] != global_si:

                        fail("index", "global sentence index mismatch")

                    if item["paragraphIndex"] != pi:

                        fail("index", "sentence paragraph mismatch")

                    if item["paragraphSentenceIndex"] != si:

                        fail("index", "local sentence index mismatch")

                    check_location(
                        item["sourceLocation"],
                        paragraph_range,
                    )

                    if item["normalizedText"] != sent.text:

                        fail("text", "sentence text mismatch")

                    if len(item["tokenLocations"]) != len(sent):

                        fail("metadata", "token location count mismatch")

                    for token, loc in zip(
                        sent,
                        item["tokenLocations"],
                    ):

                        check_location(loc, paragraph_range)

                        if loc["normalizedText"] != token.text:

                            fail("mapping", "token text mismatch")

                        if loc["tokenIndex"] != token_offset + token.i:

                            fail("index", "global token index mismatch")

                        if loc["paragraphTokenIndex"] != token.i:

                            fail("index", "local token index mismatch")

                        if loc["normalizedStart"] != (
                            paragraph_range[0] + token.idx
                        ):

                            fail("index", "token character offset mismatch")

                        if not sent.start <= token.head.i < sent.end:

                            fail("dependency", "head outside sentence")

                        all_token_indices.append(
                            loc["tokenIndex"]
                        )

                        stats["tokens_checked"] += 1

                    records = item["interrogativeAnalysis"]

                    ref_records = ref_result["sentences"][si][
                        "interrogativeAnalysis"
                    ]

                    if strip_locations(records) != (
                        strip_locations(ref_records)
                    ):

                        fail("legacy", "interrogative records changed")

                    if strip_locations(records) != (
                        analyze_interrogatives(sent)
                    ):

                        fail("legacy", "direct analyzer differs")

                    # Verify implicit relative analysis
                    # on the same independently parsed sentence.

                    if mode == "legacy":

                        reference_sent = list(
                            ref_doc.sents
                        )[si]

                        if analyze_implicit_relatives(sent) != (
                            analyze_implicit_relatives(reference_sent)
                        ):

                            fail(
                                "legacy",
                                "implicit relative records changed",
                            )

                        stats["implicit_sentences_checked"] += 1

                    for record in records:

                        if is_target(record):

                            if mode == "protected":

                                fail(
                                    "crossing",
                                    "protected subject clause detected",
                                )

                            found_targets.append(sent.text)

                        locations = record["sourceLocations"]

                        for key, loc in locations.items():

                            if not isinstance(loc, dict):
                                continue

                            check_location(
                                loc,
                                paragraph_range,
                            )

                            local_indices = loc[
                                "sentenceTokenIndices"
                            ]

                            if any(
                                not 0 <= i < len(sent)
                                for i in local_indices
                            ):

                                fail("index", "invalid sentence index")
                                continue

                            expected_local = [
                                sent[i].i
                                for i in local_indices
                            ]

                            expected_global = [
                                token_offset + i
                                for i in expected_local
                            ]

                            if loc["paragraphTokenIndices"] != expected_local:

                                fail("index", "paragraph indices mismatch")

                            if loc["documentTokenIndices"] != expected_global:

                                fail("index", "document indices mismatch")

                            for token_loc in loc["tokenLocations"]:

                                check_location(
                                    token_loc,
                                    paragraph_range,
                                )

                                if token_loc["tokenIndex"] not in expected_global:

                                    fail("index", "record token mismatch")

                        stats["records_checked"] += 1

                    stats["sentences_checked"] += 1

                # Recovery metadata is intentionally paragraph-local.

                for key in [
                    "sentenceBoundaryRecovery",
                    "documentRecovery",
                ]:

                    if paragraph[key] != ref_result[key]:

                        fail("metadata", "local recovery metadata changed")

                recovery = paragraph["documentRecovery"] or {}

                stats["dependency_repairs"] += recovery.get(
                    "repairCount", 0
                )

                stats["boundary_repairs"] += recovery.get(
                    "boundaryRepairCount", 0
                )

                if mode == "protected":

                    if recovery.get("boundaryRepairCount", 0):

                        fail("crossing", "protected boundary recovered")

                # Recovery locations must remain inside the
                # local paragraph document.

                for repair in recovery.get("repairs", []):

                    for change in repair.get("changes", []):

                        index = change["tokenIndex"]

                        if not 0 <= index < len(doc):

                            fail("index", "repair index out of range")
                            continue

                        loc = change["sourceLocation"]

                        if loc["tokenIndex"] != index:

                            fail("index", "repair location mismatch")

                        if loc["normalizedText"] != doc[index].text:

                            fail("mapping", "repair text mismatch")

                        stats["repair_locations_checked"] += 1

                token_offset += len(doc)
                sentence_offset += len(local_sentences)

            if all_token_indices != list(range(token_offset)):

                fail("index", "global token sequence mismatch")

            if token_offset != result["tokenCount"]:

                fail("metadata", "global token count mismatch")

            if sentence_offset != result["sentenceCount"]:

                fail("metadata", "global sentence count mismatch")

            if mode not in ("negative", "legacy"):

                if Counter(found_targets) != Counter(
                    case["expectedTargets"]
                ):

                    fail(
                        "detection",
                        "target mismatch: "
                        + repr(found_targets),
                    )

                stats["expected_targets"] += len(
                    case["expectedTargets"]
                )

                stats["detected_targets"] += len(
                    found_targets
                )

            # Negative cases preserve the established baseline.
            # They are not assumed to have no interrogative records.

            if mode == "negative":

                stats["negative_cases"] += 1

            if mode == "protected":

                stats["protected_cases"] += 1

            # Reproducibility on selected cases.

            if (
                case_id % 15 == 0
                and mode not in ("partial", "empty")
            ):

                docs2, result2 = (
                    analyze_paragraph_document(
                        nlp, text
                    )
                )

                if result2 != result:

                    fail("reproducibility", "repeated result differs")

                if [
                    snapshot(d) for d in docs2
                ] != [
                    snapshot(d) for d in docs
                ]:

                    fail("reproducibility", "repeated tree differs")

                stats["repeated_cases"] += 1

            # Ensure that result metadata is serializable.

            json.dumps(
                result,
                ensure_ascii=True,
            )

        except Exception as exc:

            fail(
                "runtime",
                type(exc).__name__ + ": " + str(exc),
            )

        passed[group] += int(not failures)

        print("=" * 70)
        print("CASE:", case_id)
        print("GROUP:", group)
        print("MODE:", mode)
        print("ORIGINAL:", repr(text))
        print("RESULT:", "FAIL" if failures else "PASS")

        if failures:

            print("ERRORS:", failures)

# ============================================================
# 4. Summary
# ============================================================

total = sum(passed.values())

print("=" * 70)
print("VERSION:", EVALUATION_VERSION)
print("TOTAL:", str(total) + "/300")

for group, cases in groups.items():

    print(
        group.upper() + ":",
        str(passed[group]) + "/" + str(len(cases)),
    )

for key in [
    "paragraphs_checked",
    "sentences_checked",
    "tokens_checked",
    "records_checked",
    "locations_checked",
    "repair_locations_checked",
    "dependency_repairs",
    "boundary_repairs",
    "expected_targets",
    "detected_targets",
    "implicit_sentences_checked",
    "negative_cases",
    "protected_cases",
    "empty_cases",
    "partial_cases",
    "repeated_cases",
]:

    print(key.upper() + ":", stats[key])

for category in [
    "normalization",
    "original",
    "paragraph",
    "partial",
    "coverage",
    "skip",
    "dependency",
    "metadata",
    "boundary",
    "index",
    "mapping",
    "crossing",
    "text",
    "consistency",
    "legacy",
    "detection",
    "reproducibility",
    "runtime",
]:

    print(
        category.upper() + " ERRORS:",
        errors[category],
    )

success = (
    total == 300
    and not any(errors.values())
    and stats["expected_targets"] == stats["detected_targets"]
    and stats["protected_cases"] == 20
    and stats["negative_cases"] == 30
    and stats["empty_cases"] == 10
    and stats["partial_cases"] == 10
)

print(
    "EVALUATION:",
    "PASS" if success else "FAIL",
)

raise SystemExit(0 if success else 1)
