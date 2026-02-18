"""
Kannada Text Normalizer
Handles Unicode normalization, encoding fixes, and text cleanup
"""

import re
import unicodedata
from typing import List, Tuple, Optional
from dataclasses import dataclass
import logging

logger = logging.getLogger(__name__)


@dataclass
class NormalizationResult:
    """Result of text normalization"""
    original_text: str
    normalized_text: str
    changes_made: List[str]
    kannada_char_count: int
    total_char_count: int
    quality_score: float


class KannadaNormalizer:
    """
    Normalizes and cleans Kannada text extracted from PDFs.
    
    Handles:
    - Unicode normalization (NFC)
    - Broken character sequences
    - Excess whitespace
    - Common OCR errors
    - Header/footer noise removal
    """
    
    KANNADA_UNICODE_RANGE = (0x0C80, 0x0CFF)
    
    KANNADA_VOWELS = 'ಅಆಇಈಉಊಋೠಌೡಎಏಐಒಓಔ'
    KANNADA_CONSONANTS = 'ಕಖಗಘಙಚಛಜಝಞಟಠಡಢಣತಥದಧನಪಫಬಭಮಯರಱಲಳವಶಷಸಹ'
    KANNADA_VOWEL_SIGNS = 'ಾಿೀುೂೃೄೆೇೈೊೋೌ್'
    KANNADA_DIGITS = '೦೧೨೩೪೫೬೭೮೯'
    
    COMMON_CORRECTIONS = {
        'ರ್': 'ರ್',
        '್': '್',
    }
    
    NOISE_PATTERNS = [
        r'Page\s*\d+\s*of\s*\d+',
        r'^\d+\s*$',
        r'^[-_=]+$',
        r'www\.\S+',
        r'http\S+',
    ]
    
    def __init__(self):
        self.logger = logging.getLogger(self.__class__.__name__)
    
    def normalize(self, text: str) -> NormalizationResult:
        """
        Perform complete normalization on input text.
        
        Args:
            text: Raw extracted text
            
        Returns:
            NormalizationResult with normalized text and metadata
        """
        if not text:
            return NormalizationResult(
                original_text=text,
                normalized_text="",
                changes_made=[],
                kannada_char_count=0,
                total_char_count=0,
                quality_score=0.0
            )
        
        changes = []
        result = text
        
        normalized = unicodedata.normalize("NFC", result)
        if normalized != result:
            changes.append("Unicode NFC normalization")
            result = normalized
        
        cleaned = self._fix_whitespace(result)
        if cleaned != result:
            changes.append("Whitespace cleanup")
            result = cleaned
        
        fixed = self._fix_kannada_sequences(result)
        if fixed != result:
            changes.append("Kannada sequence fixes")
            result = fixed
        
        denoised = self._remove_noise(result)
        if denoised != result:
            changes.append("Noise removal")
            result = denoised
        
        final = self._normalize_punctuation(result)
        if final != result:
            changes.append("Punctuation normalization")
            result = final
        
        kannada_count = self._count_kannada_chars(result)
        total_count = len(result)
        quality = self._calculate_quality_score(result)
        
        return NormalizationResult(
            original_text=text,
            normalized_text=result,
            changes_made=changes,
            kannada_char_count=kannada_count,
            total_char_count=total_count,
            quality_score=quality
        )
    
    def _fix_whitespace(self, text: str) -> str:
        """Fix whitespace issues"""
        result = re.sub(r'[ \t]+', ' ', text)
        result = re.sub(r'\n{3,}', '\n\n', result)
        result = re.sub(r' +\n', '\n', result)
        result = re.sub(r'\n +', '\n', result)
        
        return result.strip()
    
    def _fix_kannada_sequences(self, text: str) -> str:
        """Fix common Kannada character sequence issues"""
        result = text
        
        for wrong, correct in self.COMMON_CORRECTIONS.items():
            result = result.replace(wrong, correct)
        
        result = re.sub(r'್\s+([ಕ-ಹ])', r'್\1', result)
        
        return result
    
    def _remove_noise(self, text: str) -> str:
        """Remove common noise patterns"""
        lines = text.split('\n')
        cleaned_lines = []
        
        for line in lines:
            is_noise = False
            
            for pattern in self.NOISE_PATTERNS:
                if re.match(pattern, line.strip(), re.IGNORECASE):
                    is_noise = True
                    break
            
            if not is_noise:
                stripped = line.strip()
                if stripped and len(stripped) < 5:
                    kannada_ratio = self._kannada_ratio(stripped)
                    if kannada_ratio < 0.3 and not stripped.isdigit():
                        is_noise = True
            
            if not is_noise:
                cleaned_lines.append(line)
        
        return '\n'.join(cleaned_lines)
    
    def _normalize_punctuation(self, text: str) -> str:
        """Normalize punctuation marks"""
        result = text
        
        result = result.replace('।।', '॥')
        result = re.sub(r'\.{2,}', '...', result)
        result = re.sub(r'\?{2,}', '?', result)
        result = re.sub(r'!{2,}', '!', result)
        
        return result
    
    def _count_kannada_chars(self, text: str) -> int:
        """Count Kannada characters in text"""
        return sum(
            1 for char in text
            if self.KANNADA_UNICODE_RANGE[0] <= ord(char) <= self.KANNADA_UNICODE_RANGE[1]
        )
    
    def _kannada_ratio(self, text: str) -> float:
        """Calculate ratio of Kannada characters"""
        if not text:
            return 0.0
        
        kannada_count = self._count_kannada_chars(text)
        alpha_count = sum(1 for c in text if c.isalpha())
        
        return kannada_count / alpha_count if alpha_count > 0 else 0.0
    
    def _calculate_quality_score(self, text: str) -> float:
        """
        Calculate text quality score (0-1).
        
        Considers:
        - Kannada character ratio
        - Proper word formation
        - Reasonable line lengths
        """
        if not text:
            return 0.0
        
        kannada_ratio = self._kannada_ratio(text)
        
        lines = text.split('\n')
        good_lines = sum(
            1 for line in lines
            if 10 < len(line.strip()) < 500
        )
        line_quality = good_lines / len(lines) if lines else 0
        
        words = text.split()
        good_words = sum(
            1 for word in words
            if 2 <= len(word) <= 30
        )
        word_quality = good_words / len(words) if words else 0
        
        score = (kannada_ratio * 0.4) + (line_quality * 0.3) + (word_quality * 0.3)
        
        return min(1.0, max(0.0, score))
    
    def split_into_chunks(
        self, 
        text: str, 
        max_tokens: int = 1000,
        overlap: int = 100
    ) -> List[str]:
        """
        Split text into chunks suitable for LLM processing.
        
        Args:
            text: Text to split
            max_tokens: Maximum tokens per chunk (approx 4 chars per token)
            overlap: Number of characters to overlap between chunks
            
        Returns:
            List of text chunks
        """
        max_chars = max_tokens * 4
        
        if len(text) <= max_chars:
            return [text]
        
        chunks = []
        paragraphs = text.split('\n\n')
        
        current_chunk = ""
        
        for para in paragraphs:
            if len(current_chunk) + len(para) + 2 <= max_chars:
                current_chunk += para + "\n\n"
            else:
                if current_chunk:
                    chunks.append(current_chunk.strip())
                
                if len(para) > max_chars:
                    sentences = re.split(r'[।.?!]', para)
                    current_chunk = ""
                    for sent in sentences:
                        if len(current_chunk) + len(sent) + 1 <= max_chars:
                            current_chunk += sent + "। "
                        else:
                            if current_chunk:
                                chunks.append(current_chunk.strip())
                            current_chunk = sent + "। "
                else:
                    current_chunk = para + "\n\n"
        
        if current_chunk:
            chunks.append(current_chunk.strip())
        
        return chunks
    
    def detect_chapter_boundaries(self, text: str) -> List[Tuple[int, str]]:
        """
        Detect chapter boundaries in text.
        
        Returns:
            List of (position, chapter_title) tuples
        """
        chapter_patterns = [
            r'ಅಧ್ಯಾಯ\s*[-:]?\s*(\d+)',
            r'ಪಾಠ\s*[-:]?\s*(\d+)',
            r'Chapter\s*[-:]?\s*(\d+)',
            r'Unit\s*[-:]?\s*(\d+)',
            r'(?:^|\n)(\d+)\.\s+[ಅ-ಹA-Z]',
        ]
        
        boundaries = []
        
        for pattern in chapter_patterns:
            for match in re.finditer(pattern, text, re.IGNORECASE | re.MULTILINE):
                line_start = text.rfind('\n', 0, match.start()) + 1
                line_end = text.find('\n', match.end())
                if line_end == -1:
                    line_end = len(text)
                
                chapter_title = text[line_start:line_end].strip()
                boundaries.append((match.start(), chapter_title))
        
        boundaries.sort(key=lambda x: x[0])
        
        return boundaries


class KannadaValidator:
    """Validates Kannada text quality"""
    
    MIN_KANNADA_RATIO = 0.5
    MIN_QUALITY_SCORE = 0.4
    
    @staticmethod
    def is_valid_kannada_text(text: str, min_ratio: float = 0.5) -> bool:
        """Check if text contains sufficient Kannada content"""
        normalizer = KannadaNormalizer()
        ratio = normalizer._kannada_ratio(text)
        return ratio >= min_ratio
    
    @staticmethod
    def validate_extraction(result: NormalizationResult) -> Tuple[bool, List[str]]:
        """
        Validate extraction quality.
        
        Returns:
            (is_valid, list_of_issues)
        """
        issues = []
        
        if result.quality_score < KannadaValidator.MIN_QUALITY_SCORE:
            issues.append(f"Low quality score: {result.quality_score:.2f}")
        
        if result.total_char_count > 0:
            ratio = result.kannada_char_count / result.total_char_count
            if ratio < 0.3:
                issues.append(f"Low Kannada content ratio: {ratio:.2%}")
        
        if result.total_char_count < 100:
            issues.append(f"Very little text extracted: {result.total_char_count} chars")
        
        return len(issues) == 0, issues
