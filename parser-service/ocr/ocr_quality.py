import re
import statistics

import pytesseract

from PIL import Image, ImageOps


OCR_QUALITY_VERSION = "4.3.3e3b3d1a7c1"

MAX_PIXELS = 18_000_000

_SUSPICIOUS_BAR = re.compile(
    r"(?<!\S)\|(?!\S)"
)


def prepare_image(image):

    image = ImageOps.exif_transpose(image)

    w, h = image.size

    if w * h > MAX_PIXELS:
        raise ValueError(
            "\u753b\u50cf\u306e\u89e3\u50cf\u5ea6\u304c"
            "\u9ad8\u3059\u304e\u307e\u3059\u3002"
        )

    if (
        image.mode in ("RGBA", "LA")
        or "transparency" in image.info
    ):

        rgba = image.convert("RGBA")

        background = Image.new(
            "RGBA",
            rgba.size,
            (255, 255, 255, 255),
        )

        background.alpha_composite(rgba)

        image = background.convert("RGB")

    else:

        image = image.convert("RGB")

    if w < 1100:

        ratio = min(
            2.0,
            1100 / max(w, 1),
            (MAX_PIXELS / max(w * h, 1)) ** 0.5,
        )

        if ratio > 1:

            image = image.resize(
                (
                    max(1, int(w * ratio)),
                    max(1, int(h * ratio)),
                ),
                Image.Resampling.LANCZOS,
            )

    image = ImageOps.autocontrast(
        ImageOps.grayscale(image)
    )

    w, h = image.size

    if (w + 40) * (h + 40) <= MAX_PIXELS:

        image = ImageOps.expand(
            image,
            border=20,
            fill=255,
        )

    return image


def recognize_candidate(image, psm):

    result = pytesseract.image_to_data(
        image,
        lang="eng",
        config="--psm " + str(psm),
        output_type=pytesseract.Output.DICT,
    )

    lines = {}
    confidences = []
    words = []

    for i, value in enumerate(result["text"]):

        word = value.strip()

        if not word:
            continue

        key = (
            result["page_num"][i],
            result["block_num"][i],
            result["par_num"][i],
            result["line_num"][i],
        )

        lines.setdefault(key, []).append(word)

        words.append(word)

        try:

            score = float(result["conf"][i])

            if 0 <= score <= 100:
                confidences.append(score)

        except (ValueError, TypeError):

            pass

    text_lines = []
    previous_paragraph = None

    for key, line_words in lines.items():

        paragraph = key[:3]

        if (
            previous_paragraph is not None
            and paragraph != previous_paragraph
        ):

            text_lines.append("")

        text_lines.append(
            " ".join(line_words)
        )

        previous_paragraph = paragraph

    text = "\n".join(text_lines).strip()

    confidence = (
        round(statistics.mean(confidences), 1)
        if confidences
        else None
    )

    return {
        "text": text,
        "confidence": confidence,
        "psm": psm,
        "lineCount": len(lines),
        "wordCount": len(words),
        "characterCount": len(
            "".join(text.split())
        ),
        "suspiciousBarCount": len(
            _SUSPICIOUS_BAR.findall(text)
        ),
    }


def _canonical(text):

    return " ".join(text.split())


def _score(candidate):

    confidence = candidate["confidence"]

    if confidence is None:
        return -100.0

    return confidence


def _coverage(candidate, baseline):

    old_count = baseline["characterCount"]
    new_count = candidate["characterCount"]

    if not old_count:
        return bool(new_count)

    return (
        0.85 <= new_count / old_count <= 1.15
    )


def select_candidate(baseline, candidates):

    selected = baseline

    for candidate in candidates:

        if not candidate["text"]:
            continue

        if not baseline["text"]:

            if _score(candidate) > _score(selected):
                selected = candidate

            continue

        if not _coverage(candidate, baseline):
            continue

        if (
            baseline["lineCount"] > 1
            and candidate["psm"] == 7
        ):

            continue

        if (
            candidate["suspiciousBarCount"]
            > baseline["suspiciousBarCount"]
        ):

            continue

        if _score(candidate) >= _score(selected) + 3:

            selected = candidate

    return selected


def recognize_image(image):

    prepared = prepare_image(image)

    baseline = recognize_candidate(
        prepared,
        3,
    )

    candidates = [baseline]

    confidence = baseline["confidence"]

    needs_retry = (
        not baseline["text"]
        or confidence is None
        or confidence < 85
        or baseline["suspiciousBarCount"] > 0
    )

    if needs_retry:

        candidates.append(
            recognize_candidate(prepared, 6)
        )

        if (
            baseline["lineCount"] <= 1
            and prepared.width >= prepared.height * 2
        ):

            candidates.append(
                recognize_candidate(prepared, 7)
            )

    selected = select_candidate(
        baseline,
        candidates[1:],
    )

    warnings = []

    if len({
        _canonical(candidate["text"])
        for candidate in candidates
        if candidate["text"]
    }) > 1:

        warnings.append(
            "ocr_candidates_disagree"
        )

    if selected["suspiciousBarCount"]:

        warnings.append(
            "ocr_ambiguous_vertical_bar"
        )

    return {
        "text": selected["text"],
        "confidence": selected["confidence"],
        "selectedPSM": selected["psm"],
        "candidates": candidates,
        "warnings": warnings,
        "ruleVersion": OCR_QUALITY_VERSION,
    }
