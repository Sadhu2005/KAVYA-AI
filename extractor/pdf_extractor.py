"""
Digital PDF Text Extractor
Uses PyMuPDF (fitz) for fast and reliable text extraction
"""

import fitz
from pathlib import Path
from typing import List, Dict, Optional
from dataclasses import dataclass
import logging

logger = logging.getLogger(__name__)


@dataclass
class PageContent:
    """Represents extracted content from a single PDF page"""
    page_number: int
    text: str
    has_images: bool
    char_count: int
    kannada_char_ratio: float


@dataclass
class ExtractionResult:
    """Complete extraction result from a PDF"""
    file_path: str
    total_pages: int
    pages: List[PageContent]
    extraction_method: str
    success: bool
    error_message: Optional[str] = None


class PDFExtractor:
    """
    Extracts text from digital PDFs using PyMuPDF.
    Detects if OCR is needed based on text content analysis.
    """
    
    KANNADA_UNICODE_RANGE = (0x0C80, 0x0CFF)
    MIN_KANNADA_RATIO = 0.3
    MIN_CHARS_PER_PAGE = 50
    
    def __init__(self):
        self.logger = logging.getLogger(self.__class__.__name__)
    
    def extract(self, pdf_path: str) -> ExtractionResult:
        """
        Extract text from a PDF file.
        
        Args:
            pdf_path: Path to the PDF file
            
        Returns:
            ExtractionResult with all page contents
        """
        path = Path(pdf_path)
        if not path.exists():
            return ExtractionResult(
                file_path=pdf_path,
                total_pages=0,
                pages=[],
                extraction_method="pymupdf",
                success=False,
                error_message=f"File not found: {pdf_path}"
            )
        
        try:
            doc = fitz.open(pdf_path)
            pages = []
            
            for page_num in range(len(doc)):
                page = doc[page_num]
                text = page.get_text("text")
                
                images = page.get_images()
                has_images = len(images) > 0
                
                char_count = len(text)
                kannada_ratio = self._calculate_kannada_ratio(text)
                
                page_content = PageContent(
                    page_number=page_num + 1,
                    text=text,
                    has_images=has_images,
                    char_count=char_count,
                    kannada_char_ratio=kannada_ratio
                )
                pages.append(page_content)
                
                self.logger.debug(
                    f"Page {page_num + 1}: {char_count} chars, "
                    f"{kannada_ratio:.2%} Kannada, images: {has_images}"
                )
            
            doc.close()
            
            return ExtractionResult(
                file_path=pdf_path,
                total_pages=len(pages),
                pages=pages,
                extraction_method="pymupdf",
                success=True
            )
            
        except Exception as e:
            self.logger.error(f"Extraction failed: {e}")
            return ExtractionResult(
                file_path=pdf_path,
                total_pages=0,
                pages=[],
                extraction_method="pymupdf",
                success=False,
                error_message=str(e)
            )
    
    def _calculate_kannada_ratio(self, text: str) -> float:
        """Calculate the ratio of Kannada characters in the text"""
        if not text:
            return 0.0
        
        kannada_count = sum(
            1 for char in text
            if self.KANNADA_UNICODE_RANGE[0] <= ord(char) <= self.KANNADA_UNICODE_RANGE[1]
        )
        
        alpha_count = sum(1 for char in text if char.isalpha())
        
        if alpha_count == 0:
            return 0.0
        
        return kannada_count / alpha_count
    
    def needs_ocr(self, result: ExtractionResult) -> bool:
        """
        Determine if the PDF needs OCR processing.
        
        Returns True if:
        - Most pages have very little text
        - Most pages have images but low text
        - Kannada character ratio is too low (possible encoding issue)
        """
        if not result.pages:
            return True
        
        low_text_pages = sum(
            1 for p in result.pages 
            if p.char_count < self.MIN_CHARS_PER_PAGE
        )
        
        if low_text_pages > len(result.pages) * 0.5:
            return True
        
        avg_kannada_ratio = sum(p.kannada_char_ratio for p in result.pages) / len(result.pages)
        if avg_kannada_ratio < self.MIN_KANNADA_RATIO:
            self.logger.warning(
                f"Low Kannada ratio ({avg_kannada_ratio:.2%}). "
                "May have encoding issues or need OCR."
            )
        
        return False
    
    def get_full_text(self, result: ExtractionResult) -> str:
        """Combine all pages into a single text string"""
        return "\n\n--- PAGE BREAK ---\n\n".join(
            p.text for p in result.pages
        )
    
    def get_page_text(self, result: ExtractionResult, page_number: int) -> Optional[str]:
        """Get text from a specific page (1-indexed)"""
        for page in result.pages:
            if page.page_number == page_number:
                return page.text
        return None
