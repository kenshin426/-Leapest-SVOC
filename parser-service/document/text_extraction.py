"""Conservative OCR/text extraction with explicit quality warnings.

Never infer or silently repair uncertain source text. Users correct extraction
before sending it to the grammar parser.
"""
import io
import fitz
from ocr.ocr_quality import recognize_image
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
    Image.MAX_IMAGE_PIXELS = MAX_PIXELS
    return recognize_image(image)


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
                    ocr_warnings = []
                    if len(text) < 15:
                        # Rasterize only when the page has no meaningful text layer.
                        if page.rect.width * page.rect.height > 2_000_000:
                            warnings.append(f"{index + 1}ページ目の画像サイズが大きいためOCRを省略しました。")
                        else:
                            pix = page.get_pixmap(matrix=fitz.Matrix(1.7, 1.7), alpha=False)
                            image = Image.open(io.BytesIO(pix.tobytes("png")))
                            ocr = _ocr_image(image)
                            text = ocr["text"]
                            confidence = ocr["confidence"]
                            ocr_warnings = ocr["warnings"]
                            method = "OCR"
                    pages.append({"page": index + 1, "text": text, "method": method, "ocrConfidence": confidence, "ocrWarnings": ocr_warnings})
            finally:
                doc.close()
        else:
            with Image.open(io.BytesIO(data)) as image:
                ocr = _ocr_image(image)
                text = ocr["text"]
                confidence = ocr["confidence"]
                ocr_warnings = ocr["warnings"]
            pages.append({"page": 1, "text": text, "method": "OCR", "ocrConfidence": confidence, "ocrWarnings": ocr_warnings})
    except ValueError:
        raise
    except (UnidentifiedImageError, RuntimeError, OSError) as exc:
        raise ValueError("ファイルを読み取れません。破損・形式・画質を確認してください。") from exc

    for page in pages:
        if "ocr_candidates_disagree" in page["ocrWarnings"]:
            warnings.append(
                f'{page["page"]}'
                '\u30da\u30fc\u30b8\u76ee\u306fOCR\u306e'
                '\u8a8d\u8b58\u5019\u88dc\u304c\u4e00\u81f4'
                '\u3057\u307e\u305b\u3093\u3002'
                '\u539f\u6587\u3092\u78ba\u8a8d'
                '\u3057\u3066\u304f\u3060\u3055\u3044\u3002'
            )
        if "ocr_ambiguous_vertical_bar" in page["ocrWarnings"]:
            warnings.append(
                f'{page["page"]}'
                '\u30da\u30fc\u30b8\u76ee\u306b'
                '\u7e26\u68d2\u3068\u82f1\u5b57\u306e'
                '\u8aa4\u8a8d\u8b58\u306e'
                '\u53ef\u80fd\u6027\u304c'
                '\u3042\u308a\u307e\u3059\u3002'
                '\u539f\u6587\u3092\u78ba\u8a8d'
                '\u3057\u3066\u304f\u3060\u3055\u3044\u3002'
            )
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
