import re

TEXT_NORMALIZATION_RULE_VERSION = "4.3.3e3b3d1a6c"

_WHITESPACE = re.compile(r"[ \t\r\n]+")
_LINE_BREAK = re.compile(r"\r\n|\r|\n")


def normalize_text(text):

    if not isinstance(text, str):
        raise TypeError("text must be str")

    output = []
    char_map = []
    changes = []
    paragraph_breaks = []

    cursor = 0

    for match in _WHITESPACE.finditer(text):

        start, end = match.span()
        original = match.group()

        for i in range(cursor, start):

            output.append(text[i])
            char_map.append((i, i + 1))

        normalized_start = len(output)

        line_breaks = len(
            _LINE_BREAK.findall(original)
        )

        if "\r" in original or "\n" in original:

            replacement = " "

            if line_breaks >= 2:
                kind = "paragraph_break"
            else:
                kind = "line_break"

        elif "\t" in original:

            replacement = " "
            kind = "tab_whitespace"

        else:

            replacement = original
            kind = "unchanged"

        if replacement == original:

            for i in range(start, end):

                output.append(text[i])
                char_map.append((i, i + 1))

        else:

            output.append(replacement)
            char_map.append((start, end))

            changes.append({
                "type": kind,
                "originalStart": start,
                "originalEnd": end,
                "normalizedStart": normalized_start,
                "normalizedEnd": len(output),
                "originalText": original,
                "normalizedText": replacement,
                "lineBreakCount": line_breaks,
            })

        if line_breaks >= 2:

            paragraph_breaks.append({
                "originalStart": start,
                "originalEnd": end,
                "normalizedStart": normalized_start,
                "normalizedEnd": len(output),
                "lineBreakCount": line_breaks,
            })

        cursor = end

    for i in range(cursor, len(text)):

        output.append(text[i])
        char_map.append((i, i + 1))

    normalized = "".join(output)

    return {
        "ruleVersion": TEXT_NORMALIZATION_RULE_VERSION,
        "originalText": text,
        "normalizedText": normalized,
        "originalLength": len(text),
        "normalizedLength": len(normalized),
        "characterMap": char_map,
        "changeCount": len(changes),
        "changes": changes,
        "paragraphBreakCount": len(paragraph_breaks),
        "paragraphBreaks": paragraph_breaks,
        "hasLineBreaks": bool(
            _LINE_BREAK.search(text)
        ),
    }


def map_normalized_span(
    normalization,
    start,
    end,
):

    mapping = normalization["characterMap"]

    if not isinstance(start, int):
        raise TypeError("start must be int")

    if not isinstance(end, int):
        raise TypeError("end must be int")

    if not 0 <= start <= end <= len(mapping):
        raise ValueError("Invalid normalized span")

    if start == end:

        if start == len(mapping):

            original_start = normalization[
                "originalLength"
            ]

        else:

            original_start = mapping[start][0]

        original_end = original_start

    else:

        original_start = mapping[start][0]
        original_end = mapping[end - 1][1]

    return {
        "normalizedStart": start,
        "normalizedEnd": end,
        "originalStart": original_start,
        "originalEnd": original_end,
        "normalizedText": normalization[
            "normalizedText"
        ][start:end],
        "originalText": normalization[
            "originalText"
        ][original_start:original_end],
    }


def map_original_span(
    normalization,
    start,
    end,
):

    original_length = normalization[
        "originalLength"
    ]

    if not isinstance(start, int):
        raise TypeError("start must be int")

    if not isinstance(end, int):
        raise TypeError("end must be int")

    if not 0 <= start <= end <= original_length:
        raise ValueError("Invalid original span")

    mapping = normalization["characterMap"]

    if start == end:

        normalized_start = len(mapping)

        for i, (a, b) in enumerate(mapping):

            if a <= start < b:

                normalized_start = i
                break

        normalized_end = normalized_start

    else:

        indices = [
            i
            for i, (a, b) in enumerate(mapping)
            if a < end and start < b
        ]

        if not indices:
            raise ValueError("Unmapped original span")

        normalized_start = indices[0]
        normalized_end = indices[-1] + 1

    return {
        "originalStart": start,
        "originalEnd": end,
        "normalizedStart": normalized_start,
        "normalizedEnd": normalized_end,
        "originalText": normalization[
            "originalText"
        ][start:end],
        "normalizedText": normalization[
            "normalizedText"
        ][normalized_start:normalized_end],
    }


def map_token(normalization, token):

    start = token.idx
    end = start + len(token.text)

    result = map_normalized_span(
        normalization,
        start,
        end,
    )

    if result["normalizedText"] != token.text:
        raise ValueError("Token alignment mismatch")

    result["tokenIndex"] = token.i

    return result


def map_sentence(normalization, sentence):

    result = map_normalized_span(
        normalization,
        sentence.start_char,
        sentence.end_char,
    )

    result["startTokenIndex"] = sentence.start
    result["endTokenIndex"] = sentence.end

    return result


def crosses_paragraph_break(
    normalization,
    start,
    end,
):

    if not (
        0 <= start <= end
        <= normalization["normalizedLength"]
    ):
        raise ValueError("Invalid normalized span")

    return any(
        start < item["normalizedStart"]
        and item["normalizedEnd"] < end
        for item in normalization["paragraphBreaks"]
    )


def validate_normalization(result):

    original = result["originalText"]
    normalized = result["normalizedText"]
    mapping = result["characterMap"]

    if len(normalized) != len(mapping):
        return False

    if len(original) != result["originalLength"]:
        return False

    if len(normalized) != result["normalizedLength"]:
        return False

    if "\r" in normalized or "\n" in normalized:
        return False

    if "\t" in normalized:
        return False

    cursor = 0

    for i, (start, end) in enumerate(mapping):

        if start != cursor:
            return False

        if not 0 <= start < end <= len(original):
            return False

        fragment = original[start:end]

        if normalized[i] != fragment:

            if normalized[i] != " ":
                return False

            if not all(
                c in " \t\r\n"
                for c in fragment
            ):
                return False

        cursor = end

    if cursor != len(original):
        return False

    if result["changeCount"] != len(result["changes"]):
        return False

    if result["paragraphBreakCount"] != len(
        result["paragraphBreaks"]
    ):
        return False

    for item in result["changes"]:

        mapped = map_normalized_span(
            result,
            item["normalizedStart"],
            item["normalizedEnd"],
        )

        if mapped["originalStart"] != item["originalStart"]:
            return False

        if mapped["originalEnd"] != item["originalEnd"]:
            return False

        if mapped["originalText"] != item["originalText"]:
            return False

        if mapped["normalizedText"] != item["normalizedText"]:
            return False

    return True

# ============================================================
# 4.3.3e3b3d1a6c1
# Whitespace-only input protection
# ============================================================

def has_analyzable_text(text):

    if not isinstance(text, str):
        raise TypeError("text must be str")

    return bool(text.strip())


def safe_parse_normalized(nlp, normalization):

    if not validate_normalization(normalization):
        raise ValueError("Invalid normalization")

    text = normalization["normalizedText"]

    if not has_analyzable_text(text):

        return None, {
            "analysisPerformed": False,
            "skipReason": "empty_or_whitespace_only",
            "tokenCount": 0,
            "sentenceCount": 0,
        }

    doc = nlp(text)

    if doc.text != text:
        raise ValueError("Parsed text mismatch")

    return doc, {
        "analysisPerformed": True,
        "skipReason": None,
        "tokenCount": len(doc),
        "sentenceCount": len(list(doc.sents)),
    }


TEXT_NORMALIZATION_RULE_VERSION = "4.3.3e3b3d1a6c1"
