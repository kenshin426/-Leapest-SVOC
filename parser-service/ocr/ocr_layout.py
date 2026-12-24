import math
import statistics

VERSION = "4.3.3e3b3d1a7c3a"


def normalize_regions(result):

    regions = []

    for box, text, confidence in result or []:

        text = str(text).strip()

        if not text:
            continue

        xs = [float(p[0]) for p in box]
        ys = [float(p[1]) for p in box]

        x0, x1 = min(xs), max(xs)
        y0, y1 = min(ys), max(ys)

        values = [x0, x1, y0, y1, float(confidence)]

        if not all(math.isfinite(v) for v in values):
            continue

        if x1 <= x0 or y1 <= y0:
            continue

        regions.append({
            "text": text,
            "confidence": float(confidence),
            "x0": x0,
            "x1": x1,
            "y0": y0,
            "y1": y1,
            "height": y1 - y0,
            "width": x1 - x0,
            "cy": (y0 + y1) / 2,
        })

    return regions


def group_lines(regions):

    lines = []

    for region in sorted(
        regions,
        key=lambda r: (r["cy"], r["x0"])
    ):

        candidates = []

        for line in lines:

            cy = statistics.median(
                r["cy"] for r in line
            )

            height = statistics.median(
                r["height"] for r in line
            )

            tolerance = 0.45 * min(
                height,
                region["height"]
            )

            distance = abs(region["cy"] - cy)

            if distance <= tolerance:
                candidates.append((distance, line))

        if candidates:
            min(
                candidates,
                key=lambda item: item[0]
            )[1].append(region)
        else:
            lines.append([region])

    lines.sort(
        key=lambda line: statistics.median(
            r["cy"] for r in line
        )
    )

    return [
        sorted(line, key=lambda r: r["x0"])
        for line in lines
    ]


def reconstruct_line(line):

    return " ".join(r["text"] for r in line)


def reconstruct_layout(result):

    regions = normalize_regions(result)

    if not regions:
        return {
            "text": "",
            "confidence": None,
            "lineCount": 0,
            "paragraphCount": 0,
            "regionCount": 0,
            "lines": [],
            "ruleVersion": VERSION,
        }

    lines = group_lines(regions)

    line_data = []

    for line in lines:

        line_data.append({
            "text": reconstruct_line(line),
            "x0": min(r["x0"] for r in line),
            "x1": max(r["x1"] for r in line),
            "y0": min(r["y0"] for r in line),
            "y1": max(r["y1"] for r in line),
            "cy": statistics.median(
                r["cy"] for r in line
            ),
            "regionCount": len(line),
        })

    height = statistics.median(
        r["height"] for r in regions
    )

    distances = [
        current["cy"] - previous["cy"]
        for previous, current in zip(
            line_data, line_data[1:]
        )
    ]

    ordinary = [
        d for d in distances
        if 0.8 * height <= d <= 1.9 * height
    ]

    typical = (
        statistics.median(ordinary)
        if ordinary
        else 1.4 * height
    )

    paragraph_threshold = max(
        2.0 * height,
        1.6 * typical
    )

    parts = []
    paragraph_count = 1

    for index, line in enumerate(line_data):

        if index:

            distance = (
                line["cy"]
                - line_data[index - 1]["cy"]
            )

            if distance > paragraph_threshold:
                parts.append("\n\n")
                paragraph_count += 1
            else:
                parts.append("\n")

        parts.append(line["text"])

    return {
        "text": "".join(parts),
        "confidence": round(
            statistics.mean(
                r["confidence"] for r in regions
            ) * 100,
            1
        ),
        "lineCount": len(lines),
        "paragraphCount": paragraph_count,
        "regionCount": len(regions),
        "lines": line_data,
        "ruleVersion": VERSION,
    }
