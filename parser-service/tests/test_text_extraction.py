"""Extraction checks: PDF text layer, content-type validation and text limits.

Run with dependencies installed: python -m unittest -v test_text_extraction.py
"""
import io
import unittest

import fitz
from PIL import Image
from document.text_extraction import extract_document, MAX_BYTES, MAX_CHARS

class ExtractionTests(unittest.TestCase):
    def test_pdf_text_layer(self):
        doc = fitz.open()
        page = doc.new_page()
        page.insert_text((72, 72), "The student opened the book.")
        pdf = doc.tobytes()
        doc.close()
        result = extract_document("sample.pdf", "application/pdf", pdf)
        self.assertIn("The student opened the book.", result["extractedText"])
        self.assertEqual(result["pages"][0]["method"], "PDFテキスト抽出")

    def test_reject_unsupported_type(self):
        with self.assertRaises(ValueError):
            extract_document("archive.zip", "application/zip", b"not a file")

    def test_reject_oversized_input(self):
        with self.assertRaises(ValueError):
            extract_document("sample.png", "image/png", b"x" * (MAX_BYTES + 1))

    def test_image_preview_structure(self):
        image = Image.new("RGB", (1200, 200), "white")
        from PIL import ImageDraw
        ImageDraw.Draw(image).text((40, 65), "The boy reads books.", fill="black")
        stream = io.BytesIO()
        image.save(stream, format="PNG")
        result = extract_document("sample.png", "image/png", stream.getvalue())
        self.assertEqual(result["pages"][0]["method"], "OCR")
        self.assertIn("ocrConfidence", result["pages"][0])
        self.assertIsInstance(result["warnings"], list)

if __name__ == "__main__":
    unittest.main()
