"""Conservative OCR/text extraction with explicit quality warnings.

Never infer or silently repair uncertain source text. Users correct extraction
before sending it to the grammar parser.
"""
import io
import statistics
import fitz
import pytesseract
from PIL import Image, ImageOps, UnidentifiedImageError

MAX_BYTES = 8 * 1024 * 1024
MAX_PAGES = 10
MAX_CHARS = 6000
MAX_PIXELS = 18_000_000
IMAGE_TYPES = {"image/jpeg", "image/png", "image/webp"}


def _validate(data, mime, name):
    if not data:
        raise ValueError("ファイルが空です。")
    if len(data) > MAX_BYTES:
        raise ValueError("ファイルは8MB以下にしてください。")
    if mime not in IMAGE_TYPES | {"application/pdf"}:
        raise ValueError("PNG・JPEG・WebP・PDFのみ対応しています。")


def _ocr_image(image):
    # Work on a copy to avoid modification of the original.
    Image.MAX_IMAGE_PIXELS = MAX_PIXELS
    image = ImageOps.exif_transpose(image)
    w, h = image.size
    if w * h > MAX_PIXELS:
        raise ValueError("画像の解像度が高すぎます。")
    if w < 1100:
        ratio = min(2.0, 1100 / max(w, 1))
        image = image.resize((int(w * ratio), int(h * ratio)))
    image = ImageOps.autocontrast(ImageOps.grayscale(image))
    result = pytesseract.image_to_data(image, lang="eng", config="--psm 3", output_type=pytesseract.Output.DICT)
    words = []
    confidences = []
    for value, confidence in zip(result["text"], result["conf"]):
        word = value.strip()
        if not word:
            continue
        words.append(word)
        try:
            score = float(confidence)
            if score >= 0:
                confidences.append(score)
        except (ValueError, TypeError):
            pass
    return pytesseract.image_to_string(image, lang="eng").strip(), (
        round(statistics.mean(confidences), 1) if confidences else None
    )


def extract_document(name, mime, data):
    _validate(data, mime, name)
    pages = []
    warnings = []
    try:
        if mime == "application/pdf":
            doc = fitz.open(stream=data, filetype="pdf")
            try:
                if doc.needs_pass:
                    raise ValueError("パスワード付きPDFには対応していません。")
                if len(doc) > MAX_PAGES:
                    warnings.append(f"PDFは先頭{MAX_PAGES}ページのみ読み取ります（全{len(doc)}ページ）。")
                for index in range(min(len(doc), MAX_PAGES)):
                    page = doc.load_page(index)
                    text = page.get_text("text", sort=True).strip()
                    method = "PDFテキスト抽出"
                    confidence = None
                    if len(text) < 15:
                        # Rasterize only when the page has no meaningful text layer.
                        if page.rect.width * page.rect.height > 2_000_000:
                            warnings.append(f"{index + 1}ページ目の画像サイズが大きいためOCRを省略しました。")
                        else:
                            pix = page.get_pixmap(matrix=fitz.Matrix(1.7, 1.7), alpha=False)
                            image = Image.open(io.BytesIO(pix.tobytes("png")))
                            text, confidence = _ocr_image(image)
                            method = "OCR"
                    pages.append({"page": index + 1, "text": text, "method": method, "ocrConfidence": confidence})
            finally:
                doc.close()
        else:
            with Image.open(io.BytesIO(data)) as image:
                text, confidence = _ocr_image(image)
            pages.append({"page": 1, "text": text, "method": "OCR", "ocrConfidence": confidence})
    except ValueError:
        raise
    except (UnidentifiedImageError, RuntimeError, OSError) as exc:
        raise ValueError("ファイルを読み取れません。破損・形式・画質を確認してください。") from exc

    for page in pages:
        if not page["text"]:
            warnings.append(f'{page["page"]}ページ目から文字を読み取れませんでした。')
        if page["ocrConfidence"] is not None and page["ocrConfidence"] < 75:
            warnings.append(f'{page["page"]}ページ目はOCRの認識信頼度が低めです（{page["ocrConfidence"]:.0f}/100）。必ず原文を確認してください。')
    extracted = "\n\n".join(p["text"] for p in pages if p["text"])
    if len(extracted) > MAX_CHARS:
        warnings.append(f"認識した文章が{MAX_CHARS}文字を超えたため、先頭部分のみを返します。")
        extracted = extracted[:MAX_CHARS]
    if not extracted:
        warnings.append("英文を読み取れませんでした。明るい場所で撮影し直すか、英文を直接入力してください。")
    return {"extractedText": extracted, "pages": pages, "warnings": warnings}
