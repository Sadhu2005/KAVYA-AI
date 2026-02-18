"""
OCR-based PDF Text Extractor
Uses Tesseract OCR with Kannada language support for scanned PDFs
"""

import fitz
import pytesseract
from PIL import Image
from pathlib import Path
from typing import List, Optional
from dataclasses import dataclass
import io
import logging

logger = logging.getLogger(__name__)


@dataclass
class OCRPageResult:
    """OCR result for a single page"""
    page_number: int
    text: str
    confidence: float
    success: bool
    error_message: Optional[str] = None


@dataclass
class OCRResult:
    """Complete OCR result from a PDF"""
    file_path: str
    total_pages: int
    pages: List[OCRPageResult]
    language: str
    success: bool
    error_message: Optional[str] = None


class OCRExtractor:
    """
    Extracts text from scanned PDFs using Tesseract OCR.
    Supports Kannada (kan) and English (eng) languages.
    
    Prerequisites:
    - Tesseract OCR installed
    - Kannada language pack: tesseract-ocr-kan
    """
    
    SUPPORTED_LANGUAGES = {
        "kannada": "kan",
        "english": "eng",
        "kannada+english": "kan+eng"
    }
    
    DEFAULT_DPI = 300
    
    def __init__(self, tesseract_path: Optional[str] = None):
        """
        Initialize OCR extractor.
        
        Args:
            tesseract_path: Custom path to tesseract executable (optional)
        """
        if tesseract_path:
            pytesseract.pytesseract.tesseract_cmd = tesseract_path
        
        self.logger = logging.getLogger(self.__class__.__name__)
    
    def extract(
        self, 
        pdf_path: str, 
        language: str = "kannada+english",
        dpi: int = DEFAULT_DPI
    ) -> OCRResult:
        """
        Extract text from a scanned PDF using OCR.
        
        Args:
            pdf_path: Path to the PDF file
            language: OCR language (kannada, english, or kannada+english)
            dpi: Resolution for rendering PDF pages
            
        Returns:
            OCRResult with extracted text from all pages
        """
        path = Path(pdf_path)
        if not path.exists():
            return OCRResult(
                file_path=pdf_path,
                total_pages=0,
                pages=[],
                language=language,
                success=False,
                error_message=f"File not found: {pdf_path}"
            )
        
        lang_code = self.SUPPORTED_LANGUAGES.get(language, language)
        
        try:
            doc = fitz.open(pdf_path)
            pages = []
            
            for page_num in range(len(doc)):
                page_result = self._ocr_page(doc, page_num, lang_code, dpi)
                pages.append(page_result)
                
                self.logger.info(
                    f"Page {page_num + 1}: OCR {'success' if page_result.success else 'failed'}, "
                    f"confidence: {page_result.confidence:.2f}"
                )
            
            doc.close()
            
            overall_success = any(p.success for p in pages)
            
            return OCRResult(
                file_path=pdf_path,
                total_pages=len(pages),
                pages=pages,
                language=language,
                success=overall_success
            )
            
        except Exception as e:
            self.logger.error(f"OCR extraction failed: {e}")
            return OCRResult(
                file_path=pdf_path,
                total_pages=0,
                pages=[],
                language=language,
                success=False,
                error_message=str(e)
            )
    
    def _ocr_page(
        self, 
        doc: fitz.Document, 
        page_num: int, 
        lang_code: str,
        dpi: int
    ) -> OCRPageResult:
        """Perform OCR on a single page"""
        try:
            page = doc[page_num]
            
            zoom = dpi / 72
            matrix = fitz.Matrix(zoom, zoom)
            pixmap = page.get_pixmap(matrix=matrix)
            
            img_data = pixmap.tobytes("png")
            image = Image.open(io.BytesIO(img_data))
            
            ocr_data = pytesseract.image_to_data(
                image, 
                lang=lang_code, 
                output_type=pytesseract.Output.DICT
            )
            
            text = pytesseract.image_to_string(image, lang=lang_code)
            
            confidences = [
                int(c) for c in ocr_data['conf'] 
                if str(c).isdigit() and int(c) > 0
            ]
            avg_confidence = sum(confidences) / len(confidences) if confidences else 0.0
            
            return OCRPageResult(
                page_number=page_num + 1,
                text=text,
                confidence=avg_confidence,
                success=True
            )
            
        except Exception as e:
            self.logger.error(f"OCR failed for page {page_num + 1}: {e}")
            return OCRPageResult(
                page_number=page_num + 1,
                text="",
                confidence=0.0,
                success=False,
                error_message=str(e)
            )
    
    def get_full_text(self, result: OCRResult) -> str:
        """Combine all pages into a single text string"""
        return "\n\n--- PAGE BREAK ---\n\n".join(
            p.text for p in result.pages if p.success
        )
    
    @staticmethod
    def check_tesseract_installation() -> dict:
        """
        Check if Tesseract and required language packs are installed.
        
        Returns:
            Dictionary with installation status
        """
        result = {
            "tesseract_installed": False,
            "version": None,
            "languages": [],
            "kannada_available": False
        }
        
        try:
            version = pytesseract.get_tesseract_version()
            result["tesseract_installed"] = True
            result["version"] = str(version)
            
            languages = pytesseract.get_languages()
            result["languages"] = languages
            result["kannada_available"] = "kan" in languages
            
        except Exception as e:
            result["error"] = str(e)
        
        return result
