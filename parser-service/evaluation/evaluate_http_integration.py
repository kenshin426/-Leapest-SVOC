import io
import json
import time
import uuid
import urllib.request
import urllib.error

from collections import Counter

import fitz

from PIL import Image, ImageDraw, ImageFont


VERSION = "4.3.3e3b3d1a7c"
BASE = "http://127.0.0.1:7860"
ANALYSIS_VERSION = "4.3.3e3b3d1a7b"


def request(path, fields=None, files=None):

    headers = {}
    body = None

    if fields is not None or files is not None:

        boundary = uuid.uuid4().hex
        chunks = []

        for key, value in (fields or {}).items():

            chunks.append(
                (
                    "--" + boundary + "\r\n"
                    + 'Content-Disposition: form-data; '
                    + 'name="' + key + '"\r\n\r\n'
                    + value + "\r\n"
                ).encode("utf-8")
            )

        for key, item in (files or {}).items():

            filename, content_type, data = item

            chunks.append(
                (
                    "--" + boundary + "\r\n"
                    + 'Content-Disposition: form-data; '
                    + 'name="' + key + '"; '
                    + 'filename="' + filename + '"\r\n'
                    + "Content-Type: " + content_type
                    + "\r\n\r\n"
                ).encode("utf-8")
            )

            chunks.append(data)
            chunks.append(b"\r\n")

        chunks.append(
            ("--" + boundary + "--\r\n").encode("ascii")
        )

        body = b"".join(chunks)

        headers["Content-Type"] = (
            "multipart/form-data; boundary=" + boundary
        )

    req = urllib.request.Request(
        BASE + path,
        data=body,
        headers=headers,
        method="POST" if body is not None else "GET",
    )

    try:

        with urllib.request.urlopen(
            req, timeout=180
        ) as response:

            return (
                response.status,
                json.loads(response.read()),
            )

    except urllib.error.HTTPError as exc:

        return exc.code, json.loads(exc.read())


def wait_for_server():

    for _ in range(180):

        try:

            status, data = request("/health")

            if status == 200 and data["ok"]:
                return

        except Exception:
            pass

        time.sleep(2)

    raise RuntimeError("Server startup timeout")


def make_pdf(pages):

    doc = fitz.open()

    try:

        for text in pages:

            page = doc.new_page()

            page.insert_text(
                (72, 72),
                text,
                fontsize=14,
                fontname="helv",
            )

        return doc.tobytes()

    finally:
        doc.close()


def make_image(text):

    # Render using a PDF font so that no system
    # font package is required.

    doc = fitz.open()

    try:

        page = doc.new_page(
            width=900,
            height=180,
        )

        page.insert_text(
            (30, 85),
            text,
            fontsize=26,
            fontname="helv",
        )

        pix = page.get_pixmap(
            matrix=fitz.Matrix(2, 2),
            alpha=False,
        )

        return pix.tobytes("png")

    finally:
        doc.close()


def canonical(text):

    return " ".join(text.split())


def target_count(data):

    count = 0

    for sentence in data["sentences"]:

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

                count += 1

    return count


def verify_analysis(data, original):

    assert data["analysisVersion"] == ANALYSIS_VERSION
    assert data["analysisPerformed"] is True
    assert data["analysisComplete"] is True

    assert data["extractedText"] == original

    assert isinstance(data["warnings"], list)

    assert data["returnedSentenceCount"] == len(
        data["sentences"]
    )

    assert data["returnedSentenceCount"] == min(
        data["totalSentenceCount"], 10
    )

    assert data["truncated"] == (
        data["totalSentenceCount"] > 10
    )

    document = data["documentAnalysis"]
    normalized = document["normalizedText"]

    assert "characterMap" not in document["normalization"]
    assert "sentences" not in document

    assert document["dependencyTreeValid"] is True

    for index, sentence in enumerate(data["sentences"]):

        assert sentence["sentenceIndex"] == index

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
            "sourceLocation",
            "tokenLocations",
            "interrogativeAnalysis",
        ]:

            assert key in sentence, "Missing field: " + key

        locations = (
            [sentence["sourceLocation"]]
            + sentence["tokenLocations"]
        )

        for loc in locations:

            a = loc["originalStart"]
            b = loc["originalEnd"]
            x = loc["normalizedStart"]
            y = loc["normalizedEnd"]

            assert 0 <= a <= b <= len(original)
            assert 0 <= x <= y <= len(normalized)

            assert original[a:b] == loc["originalText"]
            assert normalized[x:y] == loc["normalizedText"]

        assert sentence["original"] == (
            sentence["sourceLocation"]["normalizedText"]
        )

        assert "warning" not in sentence

    json.dumps(data, allow_nan=False)


legacy = [
    "Birds fly.",
    "She is happy.",
    "I study English.",
    "He gave me a book.",
    "They elected him president.",
    "I found the book interesting.",
    "She enjoys reading books.",
    "I want to study abroad.",
    "It is important to study.",
    "The girl standing there is my sister.",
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
]

ocr_texts = [
    "I study English.",
    "She enjoys reading books.",
    "How much there was is not known.",
    "How much the price increased is disputed.",
]

passed = Counter()
totals = Counter()
errors = []
stats = Counter()


def run(group, name, test):

    totals[group] += 1

    case = sum(totals.values())

    print("=" * 65)
    print("CASE:", case)
    print("GROUP:", group)
    print("NAME:", name)

    try:

        test()

        passed[group] += 1

        print("RESULT: PASS")

    except Exception as exc:

        message = (
            type(exc).__name__ + ": " + str(exc)
        )

        errors.append((case, group, name, message))

        print("RESULT: FAIL")
        print("ERROR:", message)


def health_test():

    status, data = request("/health")

    assert status == 200
    assert data["ok"] is True
    assert data["version"] == "0.7.0"
    assert data["model"] == "en_core_web_trf"

    assert data["analysisVersion"] == ANALYSIS_VERSION
    assert data["adapterVersion"] == ANALYSIS_VERSION

    assert data["limits"]["maxInputCharacters"] == 6000
    assert data["limits"]["maxReturnedSentences"] == 10


def features_test():

    status, data = request("/health")

    assert status == 200

    for key in [
        "paragraphAnalysis",
        "textNormalization",
        "sentenceBoundaryRecovery",
        "dependencyRecovery",
        "interrogativeAnalysis",
        "sourceLocations",
        "imageExtraction",
        "pdfExtraction",
    ]:

        assert data["features"][key] is True


def openapi_test():

    status, data = request("/openapi.json")

    assert status == 200
    assert data["info"]["version"] == "0.7.0"

    assert "get" in data["paths"]["/health"]
    assert "post" in data["paths"]["/extract"]
    assert "post" in data["paths"]["/analyze"]


def analyze_text(text, expected=None):

    status, data = request(
        "/analyze",
        fields={"text": text},
    )

    assert status == 200, str(data)

    verify_analysis(data, text)

    if expected is not None:

        found = target_count(data)

        assert found == expected, (
            "Target count: " + str(found)
        )

        stats["expected_targets"] += expected
        stats["detected_targets"] += found

    stats["sentences_checked"] += len(
        data["sentences"]
    )

    return data


def legacy_test(text, pattern):

    data = analyze_text(text)

    assert len(data["sentences"]) == 1

    assert pattern in data["sentences"][0]["pattern"]


def multiple_test(i):

    words = targets[i].split()

    wrapped = (
        " ".join(words[:3])
        + ["\n", "\r\n", "\r", "\t"][i % 4]
        + " ".join(words[3:])
    )

    text = (
        "I read the report."
        + "\n\n"
        + wrapped
        + " "
        + targets[(i + 5) % 15]
    )

    data = analyze_text(text, expected=2)

    assert data["documentAnalysis"]["paragraphCount"] == 2
    assert data["totalSentenceCount"] == 3


def limit_test(count):

    text = " ".join(
        ["I study English."] * count
    )

    data = analyze_text(text)

    assert data["totalSentenceCount"] == count
    assert len(data["sentences"]) == min(count, 10)


def invalid_text(text):

    status, data = request(
        "/analyze",
        fields={"text": text},
    )

    assert status == 400, str(data)
    assert "detail" in data


def invalid_file(filename, content_type, content):

    status, data = request(
        "/extract",
        files={
            "file": (
                filename,
                content_type,
                content,
            )
        },
    )

    assert status == 400, str(data)
    assert "detail" in data


def missing_file():

    status, data = request(
        "/extract",
        fields={},
    )

    assert status == 422, str(data)


def extraction_test(text, kind):

    if kind == "pdf":

        filename = "test.pdf"
        content_type = "application/pdf"
        content = make_pdf([text])

    else:

        filename = "test.png"
        content_type = "image/png"
        content = make_image(text)

    status, data = request(
        "/extract",
        files={
            "file": (
                filename,
                content_type,
                content,
            )
        },
    )

    assert status == 200, str(data)

    assert isinstance(data["warnings"], list)

    extracted = data["extractedText"]

    assert canonical(extracted) == canonical(text), (
        "Extraction mismatch: " + repr(extracted)
    )

    expected = 1 if text.startswith("How much") else 0

    analyze_text(extracted, expected=expected)

    stats[kind + "_extractions"] += 1


def direct_upload(kind):

    text = "How much the price increased is disputed."

    if kind == "pdf":

        item = (
            "test.pdf",
            "application/pdf",
            make_pdf([text]),
        )

    else:

        item = (
            "test.png",
            "image/png",
            make_image(text),
        )

    status, data = request(
        "/analyze",
        fields={"text": ""},
        files={"file": item},
    )

    assert status == 200, str(data)

    original = data["extractedText"]

    assert canonical(original) == text

    verify_analysis(data, original)

    assert target_count(data) == 1

    stats["direct_uploads"] += 1


wait_for_server()

run("health", "health endpoint", health_test)
run("health", "feature flags", features_test)
run("health", "OpenAPI schema", openapi_test)

patterns = [
    "(SV)",
    "(SVC)",
    "(SVO)",
    "(SVOO)",
    "(SVOC)",
    "(SVOC)",
    "(SVO)",
    "(SVO)",
    "(SVC)",
    "(SVC)",
]

for text, pattern in zip(legacy, patterns):

    run(
        "legacy",
        text,
        lambda t=text, p=pattern: legacy_test(t, p),
    )

for text in targets:

    run(
        "interrogative",
        text,
        lambda t=text: analyze_text(t, expected=1),
    )

for i in range(10):

    run(
        "multiple",
        str(i),
        lambda i=i: multiple_test(i),
    )

for count in [9, 10, 11, 20]:

    run(
        "limit",
        str(count),
        lambda c=count: limit_test(c),
    )

for text in ["", " ", "\r\n", "\u3000", "A" * 6001]:

    run(
        "invalid",
        repr(text[:40]),
        lambda t=text: invalid_text(t),
    )

run(
    "invalid",
    "unsupported file",
    lambda: invalid_file(
        "test.txt",
        "text/plain",
        b"Unsupported file",
    ),
)

run(
    "invalid",
    "corrupt PDF",
    lambda: invalid_file(
        "test.pdf",
        "application/pdf",
        b"Not a valid PDF",
    ),
)

run(
    "invalid",
    "missing file",
    missing_file,
)

for kind in ["pdf", "image"]:

    for text in ocr_texts:

        run(
            kind,
            text,
            lambda t=text, k=kind: extraction_test(t, k),
        )

for kind in ["pdf", "image"]:

    run(
        "direct_upload",
        kind,
        lambda k=kind: direct_upload(k),
    )

total = sum(totals.values())
success_count = sum(passed.values())

assert total == 60

print("=" * 65)
print("VERSION:", VERSION)
print("TOTAL:", str(success_count) + "/" + str(total))

for group in totals:

    print(
        group.upper() + ":",
        str(passed[group]) + "/" + str(totals[group]),
    )

for key in [
    "expected_targets",
    "detected_targets",
    "sentences_checked",
    "pdf_extractions",
    "image_extractions",
    "direct_uploads",
]:

    print(key.upper() + ":", stats[key])

print("ERROR COUNT:", len(errors))

for error in errors:
    print("FAILED CASE:", error)

success = (
    success_count == 60
    and not errors
    and stats["expected_targets"] == 39
    and stats["detected_targets"] == 39
    and stats["pdf_extractions"] == 4
    and stats["image_extractions"] == 4
    and stats["direct_uploads"] == 2
)

print("EVALUATION:", "PASS" if success else "FAIL")

raise SystemExit(0 if success else 1)
