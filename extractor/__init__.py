"""
PDF Extraction Module
Handles both digital PDFs and scanned image PDFs (OCR)
"""

from .pdf_extractor import PDFExtractor
from .ocr_extractor import OCRExtractor

__all__ = ["PDFExtractor", "OCRExtractor"]
