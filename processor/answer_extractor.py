"""
Answer Key Extractor
Extracts and parses answer keys from various formats found in educational PDFs
"""

import re
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass, field
from enum import Enum
import logging

logger = logging.getLogger(__name__)


class AnswerFormat(Enum):
    """Detected answer key formats"""
    DASH_FORMAT = "dash"          # 1-A, 2-B
    DOT_FORMAT = "dot"            # 1. A, 2. B
    BRACKET_FORMAT = "bracket"    # 1) A, 2) B
    COLON_FORMAT = "colon"        # 1: A, 2: B
    KANNADA_FORMAT = "kannada"    # ೧-ಅ, ೨-ಆ
    TEXT_ANSWER = "text"          # Long text answers
    UNKNOWN = "unknown"


@dataclass
class AnswerEntry:
    """Single answer entry"""
    question_number: str
    answer: str
    chapter: str = ""
    section: str = ""
    is_text_answer: bool = False
    confidence: float = 1.0
    raw_text: str = ""


@dataclass 
class AnswerKeyResult:
    """Complete answer key extraction result"""
    answers: Dict[str, AnswerEntry] = field(default_factory=dict)
    format_detected: AnswerFormat = AnswerFormat.UNKNOWN
    total_answers: int = 0
    section_wise: Dict[str, Dict[str, AnswerEntry]] = field(default_factory=dict)
    errors: List[str] = field(default_factory=list)
    raw_answer_section: str = ""


class AnswerKeyExtractor:
    """
    Extracts answer keys from educational PDFs.
    
    Handles multiple formats:
    - MCQ answers: 1-A, 1.A, 1)A, 1:A
    - Kannada format answers
    - Text answers for descriptive questions
    - Section-wise and chapter-wise answer keys
    """
    
    ANSWER_SECTION_MARKERS = [
        r'ಉತ್ತರಗಳು',
        r'ಉತ್ತರ\s*ಕೀಲಿ',
        r'ಉತ್ತರ\s*ಸೂಚಿ',
        r'Answer\s*Key',
        r'Answers?',
        r'उत्तर',
        r'Solutions?',
        r'KEY',
        r'ಕೀಲಿ',
    ]
    
    SECTION_MARKERS = [
        (r'I\.\s*', 'MCQ'),
        (r'II\.\s*', 'ONE_MARK'),
        (r'III\.\s*', 'TWO_MARK'),
        (r'IV\.\s*', 'FOUR_MARK'),
        (r'V\.\s*', 'FIVE_MARK'),
        (r'ಬಹು\s*ಆಯ್ಕೆ', 'MCQ'),
        (r'ಒಂದು\s*ಅಂಕ', 'ONE_MARK'),
        (r'ಎರಡು\s*ಅಂಕ', 'TWO_MARK'),
        (r'ಮೂರು\s*ಅಂಕ', 'THREE_MARK'),
        (r'ನಾಲ್ಕು\s*ಅಂಕ', 'FOUR_MARK'),
        (r'ಐದು\s*ಅಂಕ', 'FIVE_MARK'),
    ]
    
    ANSWER_PATTERNS = [
        (r'(\d+)\s*[-–—]\s*([A-Da-dಅಆಇಈ])\b', AnswerFormat.DASH_FORMAT),
        (r'(\d+)\s*\.\s*([A-Da-dಅಆಇಈ])\b', AnswerFormat.DOT_FORMAT),
        (r'(\d+)\s*\)\s*([A-Da-dಅಆಇಈ])\b', AnswerFormat.BRACKET_FORMAT),
        (r'(\d+)\s*:\s*([A-Da-dಅಆಇಈ])\b', AnswerFormat.COLON_FORMAT),
        (r'[೧-೯೦]+\s*[-–—]\s*[ಅಆಇಈ]', AnswerFormat.KANNADA_FORMAT),
    ]
    
    KANNADA_DIGIT_MAP = {
        '೦': '0', '೧': '1', '೨': '2', '೩': '3', '೪': '4',
        '೫': '5', '೬': '6', '೭': '7', '೮': '8', '೯': '9'
    }
    
    KANNADA_OPTION_MAP = {
        'ಅ': 'A', 'ಆ': 'B', 'ಇ': 'C', 'ಈ': 'D'
    }
    
    def __init__(self):
        self.logger = logging.getLogger(self.__class__.__name__)
    
    def extract(self, full_text: str, chapter: str = "") -> AnswerKeyResult:
        """
        Extract answer key from full document text.
        
        Args:
            full_text: Complete PDF text
            chapter: Optional chapter identifier
            
        Returns:
            AnswerKeyResult with extracted answers
        """
        result = AnswerKeyResult()
        
        answer_section = self._find_answer_section(full_text)
        
        if not answer_section:
            self.logger.warning("No answer section found in document")
            result.errors.append("Answer section not detected")
            return result
        
        result.raw_answer_section = answer_section
        self.logger.info(f"Found answer section: {len(answer_section)} characters")
        
        format_detected = self._detect_format(answer_section)
        result.format_detected = format_detected
        self.logger.info(f"Detected answer format: {format_detected.value}")
        
        if format_detected == AnswerFormat.TEXT_ANSWER:
            answers = self._extract_text_answers(answer_section, chapter)
        else:
            answers = self._extract_mcq_answers(answer_section, format_detected, chapter)
        
        section_answers = self._extract_section_wise(answer_section, chapter)
        if section_answers:
            result.section_wise = section_answers
            for section, section_dict in section_answers.items():
                for key, entry in section_dict.items():
                    composite_key = f"{chapter}_{section}_{entry.question_number}" if chapter else f"{section}_{entry.question_number}"
                    result.answers[composite_key] = entry
        else:
            for q_num, entry in answers.items():
                composite_key = f"{chapter}_{q_num}" if chapter else q_num
                result.answers[composite_key] = entry
        
        result.total_answers = len(result.answers)
        self.logger.info(f"Extracted {result.total_answers} answers")
        
        return result
    
    def _find_answer_section(self, text: str) -> Optional[str]:
        """Find and extract the answer key section from text"""
        for marker in self.ANSWER_SECTION_MARKERS:
            pattern = rf'({marker}.*?)(?:$|\n\n\n)'
            match = re.search(pattern, text, re.IGNORECASE | re.DOTALL)
            if match:
                return match.group(1)
        
        lines = text.split('\n')
        total_lines = len(lines)
        
        if total_lines > 20:
            last_section = '\n'.join(lines[-int(total_lines * 0.2):])
            
            mcq_pattern = r'\d+\s*[-–—.:)]\s*[A-Da-dಅಆಇಈ]'
            matches = re.findall(mcq_pattern, last_section)
            
            if len(matches) >= 5:
                self.logger.info("Found answer pattern in last 20% of document")
                return last_section
        
        return None
    
    def _detect_format(self, answer_section: str) -> AnswerFormat:
        """Detect the format of answer keys"""
        format_counts = {}
        
        for pattern, fmt in self.ANSWER_PATTERNS:
            matches = re.findall(pattern, answer_section)
            format_counts[fmt] = len(matches)
        
        if format_counts:
            best_format = max(format_counts, key=format_counts.get)
            if format_counts[best_format] > 0:
                return best_format
        
        text_pattern = r'(\d+)\s*[.):]\s*[ಅ-ಹA-Za-z]{10,}'
        if re.search(text_pattern, answer_section):
            return AnswerFormat.TEXT_ANSWER
        
        return AnswerFormat.UNKNOWN
    
    def _extract_mcq_answers(
        self, 
        answer_section: str, 
        format_type: AnswerFormat,
        chapter: str = ""
    ) -> Dict[str, AnswerEntry]:
        """Extract MCQ answers from answer section"""
        answers = {}
        
        patterns_to_try = [
            r'(\d+)\s*[-–—]\s*([A-Da-dಅಆಇಈ])',
            r'(\d+)\s*\.\s*([A-Da-dಅಆಇಈ])',
            r'(\d+)\s*\)\s*([A-Da-dಅಆಇಈ])',
            r'(\d+)\s*:\s*([A-Da-dಅಆಇಈ])',
        ]
        
        for pattern in patterns_to_try:
            matches = re.findall(pattern, answer_section)
            
            for match in matches:
                q_num = match[0].strip()
                answer = match[1].strip().upper()
                
                answer = self.KANNADA_OPTION_MAP.get(answer, answer)
                
                if q_num not in answers:
                    answers[q_num] = AnswerEntry(
                        question_number=q_num,
                        answer=answer,
                        chapter=chapter,
                        is_text_answer=False,
                        raw_text=f"{q_num}-{answer}"
                    )
        
        inline_pattern = r'(\d+)\s*[-–]\s*([A-D]),?\s*'
        inline_matches = re.findall(inline_pattern, answer_section, re.IGNORECASE)
        
        for match in inline_matches:
            q_num = match[0].strip()
            answer = match[1].strip().upper()
            
            if q_num not in answers:
                answers[q_num] = AnswerEntry(
                    question_number=q_num,
                    answer=answer,
                    chapter=chapter,
                    is_text_answer=False
                )
        
        return answers
    
    def _extract_text_answers(
        self, 
        answer_section: str, 
        chapter: str = ""
    ) -> Dict[str, AnswerEntry]:
        """Extract text-based answers (for descriptive questions)"""
        answers = {}
        
        pattern = r'(\d+)\s*[.):\s]+(.+?)(?=\n\s*\d+\s*[.):"]|\n\n|$)'
        matches = re.findall(pattern, answer_section, re.DOTALL)
        
        for match in matches:
            q_num = match[0].strip()
            answer_text = match[1].strip()
            
            answer_text = re.sub(r'\s+', ' ', answer_text)
            
            if len(answer_text) > 5:
                answers[q_num] = AnswerEntry(
                    question_number=q_num,
                    answer=answer_text,
                    chapter=chapter,
                    is_text_answer=True,
                    raw_text=answer_text
                )
        
        return answers
    
    def _extract_section_wise(
        self, 
        answer_section: str, 
        chapter: str = ""
    ) -> Dict[str, Dict[str, AnswerEntry]]:
        """Extract answers organized by section (I, II, III, etc.)"""
        section_answers = {}
        
        current_section = "UNKNOWN"
        lines = answer_section.split('\n')
        
        for line in lines:
            for pattern, section_name in self.SECTION_MARKERS:
                if re.search(pattern, line, re.IGNORECASE):
                    current_section = section_name
                    if current_section not in section_answers:
                        section_answers[current_section] = {}
                    break
            
            mcq_match = re.search(r'(\d+)\s*[-–—.:)]\s*([A-Da-dಅಆಇಈ])', line)
            if mcq_match:
                q_num = mcq_match.group(1)
                answer = mcq_match.group(2).upper()
                answer = self.KANNADA_OPTION_MAP.get(answer, answer)
                
                if current_section not in section_answers:
                    section_answers[current_section] = {}
                
                section_answers[current_section][q_num] = AnswerEntry(
                    question_number=q_num,
                    answer=answer,
                    chapter=chapter,
                    section=current_section,
                    is_text_answer=False
                )
        
        if len(section_answers) <= 1 and "UNKNOWN" in section_answers:
            return {}
        
        return section_answers
    
    def _convert_kannada_number(self, kannada_num: str) -> str:
        """Convert Kannada numerals to Arabic numerals"""
        result = ""
        for char in kannada_num:
            result += self.KANNADA_DIGIT_MAP.get(char, char)
        return result


class AnswerSectionSplitter:
    """
    Splits PDF content into question section and answer section.
    """
    
    SPLIT_MARKERS = [
        r'\n\s*ಉತ್ತರಗಳು\s*\n',
        r'\n\s*ಉತ್ತರ\s*ಕೀಲಿ\s*\n',
        r'\n\s*Answer\s*Key\s*\n',
        r'\n\s*ANSWERS?\s*\n',
        r'\n\s*KEY\s*\n',
        r'\n\s*Solutions?\s*\n',
    ]
    
    @staticmethod
    def split(text: str) -> Tuple[str, str]:
        """
        Split text into questions and answers sections.
        
        Returns:
            (questions_section, answers_section)
        """
        for marker in AnswerSectionSplitter.SPLIT_MARKERS:
            match = re.search(marker, text, re.IGNORECASE)
            if match:
                questions = text[:match.start()]
                answers = text[match.start():]
                return questions.strip(), answers.strip()
        
        lines = text.split('\n')
        total = len(lines)
        
        split_point = int(total * 0.8)
        
        for i in range(split_point, total):
            line = lines[i]
            if re.search(r'\d+\s*[-–]\s*[A-D]', line):
                for j in range(max(0, i - 5), i):
                    check_line = lines[j].lower()
                    if any(word in check_line for word in ['answer', 'key', 'ಉತ್ತರ']):
                        questions = '\n'.join(lines[:j])
                        answers = '\n'.join(lines[j:])
                        return questions.strip(), answers.strip()
        
        questions = '\n'.join(lines[:split_point])
        answers = '\n'.join(lines[split_point:])
        
        return questions.strip(), answers.strip()
