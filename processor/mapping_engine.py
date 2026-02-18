"""
Question-Answer Mapping Engine
Intelligently maps questions to their answers with validation and error handling
"""

import re
from typing import Dict, List, Optional, Tuple, Set
from dataclasses import dataclass, field
from enum import Enum
import logging

from .question_parser import Question, QuestionBank, QuestionType
from .answer_extractor import AnswerEntry, AnswerKeyResult

logger = logging.getLogger(__name__)


class MappingStatus(Enum):
    """Status of question-answer mapping"""
    OK = "OK"
    ANSWER_NOT_FOUND = "ANSWER_NOT_FOUND"
    INVALID_ANSWER = "INVALID_ANSWER"
    OPTION_MISMATCH = "OPTION_MISMATCH"
    DUPLICATE_QUESTION = "DUPLICATE_QUESTION"
    CHAPTER_MISMATCH = "CHAPTER_MISMATCH"
    NEEDS_REVIEW = "NEEDS_REVIEW"
    TEXT_ANSWER = "TEXT_ANSWER"


@dataclass
class MappingResult:
    """Result of a single question-answer mapping"""
    question_id: str
    question_number: str
    composite_key: str
    status: MappingStatus
    answer: Optional[str] = None
    confidence: float = 1.0
    error_message: Optional[str] = None


@dataclass
class MappingReport:
    """Complete mapping report"""
    total_questions: int = 0
    total_answers: int = 0
    mapped_successfully: int = 0
    answers_not_found: int = 0
    invalid_answers: int = 0
    option_mismatches: int = 0
    duplicates_found: int = 0
    mapping_results: List[MappingResult] = field(default_factory=list)
    unmapped_answers: List[str] = field(default_factory=list)
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)


class QuestionAnswerMapper:
    """
    Maps questions to their answers with intelligent matching.
    
    Features:
    - Composite key matching (chapter + section + q_num)
    - Fuzzy matching for numbering mismatches
    - Answer validation against options
    - Duplicate detection and handling
    - Section-aware mapping
    """
    
    def __init__(self):
        self.logger = logging.getLogger(self.__class__.__name__)
    
    def map(
        self, 
        question_bank: QuestionBank, 
        answer_key: AnswerKeyResult
    ) -> Tuple[QuestionBank, MappingReport]:
        """
        Map answers to questions in the bank.
        
        Args:
            question_bank: QuestionBank with extracted questions
            answer_key: AnswerKeyResult with extracted answers
            
        Returns:
            (updated_question_bank, mapping_report)
        """
        report = MappingReport(
            total_questions=len(question_bank.questions),
            total_answers=answer_key.total_answers
        )
        
        used_answer_keys: Set[str] = set()
        
        for question in question_bank.questions:
            result = self._map_single_question(
                question, 
                answer_key, 
                used_answer_keys
            )
            report.mapping_results.append(result)
            
            if result.status == MappingStatus.OK:
                question.correct_answer = result.answer
                question.mapping_status = "OK"
                report.mapped_successfully += 1
            elif result.status == MappingStatus.TEXT_ANSWER:
                question.correct_answer = result.answer
                question.mapping_status = "TEXT_ANSWER"
                report.mapped_successfully += 1
            elif result.status == MappingStatus.ANSWER_NOT_FOUND:
                question.mapping_status = "ANSWER_NOT_FOUND"
                report.answers_not_found += 1
                report.warnings.append(
                    f"Q{question.question_number}: Answer not found"
                )
            elif result.status == MappingStatus.INVALID_ANSWER:
                question.mapping_status = "INVALID_ANSWER"
                report.invalid_answers += 1
                report.errors.append(
                    f"Q{question.question_number}: {result.error_message}"
                )
            elif result.status == MappingStatus.OPTION_MISMATCH:
                question.correct_answer = result.answer
                question.mapping_status = "OPTION_MISMATCH"
                report.option_mismatches += 1
                report.warnings.append(
                    f"Q{question.question_number}: {result.error_message}"
                )
            elif result.status == MappingStatus.DUPLICATE_QUESTION:
                question.mapping_status = "DUPLICATE"
                report.duplicates_found += 1
        
        for key in answer_key.answers.keys():
            if key not in used_answer_keys:
                report.unmapped_answers.append(key)
        
        if report.unmapped_answers:
            report.warnings.append(
                f"{len(report.unmapped_answers)} answers could not be mapped to questions"
            )
        
        self._log_report(report)
        
        return question_bank, report
    
    def _map_single_question(
        self, 
        question: Question, 
        answer_key: AnswerKeyResult,
        used_keys: Set[str]
    ) -> MappingResult:
        """Map a single question to its answer"""
        
        composite_key = self._build_composite_key(question)
        
        answer_entry = self._find_answer(
            question, 
            answer_key, 
            composite_key
        )
        
        if not answer_entry:
            return MappingResult(
                question_id=question.id,
                question_number=question.question_number,
                composite_key=composite_key,
                status=MappingStatus.ANSWER_NOT_FOUND
            )
        
        found_key = self._get_matching_key(question, answer_key)
        if found_key:
            used_keys.add(found_key)
        
        if answer_entry.is_text_answer:
            return MappingResult(
                question_id=question.id,
                question_number=question.question_number,
                composite_key=composite_key,
                status=MappingStatus.TEXT_ANSWER,
                answer=answer_entry.answer,
                confidence=answer_entry.confidence
            )
        
        validation = self._validate_answer(question, answer_entry)
        
        return MappingResult(
            question_id=question.id,
            question_number=question.question_number,
            composite_key=composite_key,
            status=validation[0],
            answer=answer_entry.answer,
            confidence=answer_entry.confidence,
            error_message=validation[1]
        )
    
    def _build_composite_key(self, question: Question) -> str:
        """Build composite key for question matching"""
        parts = []
        
        if question.chapter:
            chapter_clean = re.sub(r'[^\w\d]', '', question.chapter)
            parts.append(chapter_clean)
        
        if question.section:
            parts.append(question.section)
        
        parts.append(f"Q{question.question_number}")
        
        return "_".join(parts) if parts else f"Q{question.question_number}"
    
    def _find_answer(
        self, 
        question: Question, 
        answer_key: AnswerKeyResult,
        composite_key: str
    ) -> Optional[AnswerEntry]:
        """Find matching answer for a question using multiple strategies"""
        
        if composite_key in answer_key.answers:
            return answer_key.answers[composite_key]
        
        q_num = question.question_number
        
        for key, entry in answer_key.answers.items():
            if entry.question_number == q_num:
                if not question.chapter or entry.chapter == question.chapter:
                    return entry
        
        if question.section and question.section in answer_key.section_wise:
            section_answers = answer_key.section_wise[question.section]
            if q_num in section_answers:
                return section_answers[q_num]
        
        for key, entry in answer_key.answers.items():
            if key.endswith(f"_{q_num}") or key.endswith(f"_Q{q_num}"):
                return entry
        
        if q_num in answer_key.answers:
            return answer_key.answers[q_num]
        
        return None
    
    def _get_matching_key(
        self, 
        question: Question, 
        answer_key: AnswerKeyResult
    ) -> Optional[str]:
        """Get the key that matched the question"""
        q_num = question.question_number
        
        for key in answer_key.answers.keys():
            if key == q_num or key.endswith(f"_{q_num}") or key.endswith(f"_Q{q_num}"):
                return key
        
        return None
    
    def _validate_answer(
        self, 
        question: Question, 
        answer_entry: AnswerEntry
    ) -> Tuple[MappingStatus, Optional[str]]:
        """Validate that answer is valid for the question"""
        answer = answer_entry.answer.upper()
        
        if question.question_type != QuestionType.MCQ:
            return MappingStatus.OK, None
        
        if not question.options:
            return MappingStatus.NEEDS_REVIEW, "Question has no options to validate"
        
        if answer not in question.options:
            available = ", ".join(question.options.keys())
            return (
                MappingStatus.OPTION_MISMATCH,
                f"Answer '{answer}' not in options [{available}]"
            )
        
        option_value = question.options.get(answer, "")
        if not option_value or len(option_value.strip()) < 1:
            return (
                MappingStatus.OPTION_MISMATCH,
                f"Option {answer} is empty"
            )
        
        return MappingStatus.OK, None
    
    def _log_report(self, report: MappingReport):
        """Log mapping report summary"""
        self.logger.info("=" * 50)
        self.logger.info("MAPPING REPORT")
        self.logger.info("=" * 50)
        self.logger.info(f"Total Questions: {report.total_questions}")
        self.logger.info(f"Total Answers: {report.total_answers}")
        self.logger.info(f"Mapped Successfully: {report.mapped_successfully}")
        self.logger.info(f"Answers Not Found: {report.answers_not_found}")
        self.logger.info(f"Invalid Answers: {report.invalid_answers}")
        self.logger.info(f"Option Mismatches: {report.option_mismatches}")
        self.logger.info(f"Duplicates: {report.duplicates_found}")
        self.logger.info(f"Unmapped Answers: {len(report.unmapped_answers)}")
        self.logger.info("=" * 50)


class ChapterSectionDetector:
    """
    Detects chapters and sections in educational content.
    """
    
    CHAPTER_PATTERNS = [
        r'ಅಧ್ಯಾಯ\s*[-:]?\s*(\d+)',
        r'ಪಾಠ\s*[-:]?\s*(\d+)',
        r'Chapter\s*[-:]?\s*(\d+)',
        r'Unit\s*[-:]?\s*(\d+)',
        r'CHAPTER\s*[-:]?\s*(\d+)',
        r'ಘಟಕ\s*[-:]?\s*(\d+)',
    ]
    
    SECTION_PATTERNS = [
        (r'^I\.\s*', 'MCQ', 1),
        (r'^II\.\s*', 'ONE_MARK', 1),
        (r'^III\.\s*', 'TWO_MARK', 2),
        (r'^IV\.\s*', 'THREE_MARK', 3),
        (r'^V\.\s*', 'FOUR_MARK', 4),
        (r'^VI\.\s*', 'FIVE_MARK', 5),
        (r'ಬಹು\s*ಆಯ್ಕೆ\s*ಪ್ರಶ್ನೆಗಳು', 'MCQ', 1),
        (r'ಒಂದು\s*ಅಂಕದ\s*ಪ್ರಶ್ನೆಗಳು', 'ONE_MARK', 1),
        (r'ಎರಡು\s*ಅಂಕದ\s*ಪ್ರಶ್ನೆಗಳು', 'TWO_MARK', 2),
        (r'ಮೂರು\s*ಅಂಕದ\s*ಪ್ರಶ್ನೆಗಳು', 'THREE_MARK', 3),
        (r'ನಾಲ್ಕು\s*ಅಂಕದ\s*ಪ್ರಶ್ನೆಗಳು', 'FOUR_MARK', 4),
        (r'ಐದು\s*ಅಂಕದ\s*ಪ್ರಶ್ನೆಗಳು', 'FIVE_MARK', 5),
        (r'MCQ', 'MCQ', 1),
        (r'Multiple\s*Choice', 'MCQ', 1),
        (r'Short\s*Answer', 'SHORT_ANSWER', 2),
        (r'Long\s*Answer', 'LONG_ANSWER', 4),
    ]
    
    @staticmethod
    def detect_chapters(text: str) -> List[Tuple[int, str, str]]:
        """
        Detect chapter boundaries in text.
        
        Returns:
            List of (position, chapter_number, chapter_title)
        """
        chapters = []
        
        for pattern in ChapterSectionDetector.CHAPTER_PATTERNS:
            for match in re.finditer(pattern, text, re.IGNORECASE | re.MULTILINE):
                chapter_num = match.group(1) if match.groups() else ""
                
                line_start = text.rfind('\n', 0, match.start()) + 1
                line_end = text.find('\n', match.end())
                if line_end == -1:
                    line_end = len(text)
                
                chapter_title = text[line_start:line_end].strip()
                
                chapters.append((match.start(), chapter_num, chapter_title))
        
        chapters.sort(key=lambda x: x[0])
        
        return chapters
    
    @staticmethod
    def detect_sections(text: str) -> List[Tuple[int, str, int]]:
        """
        Detect section boundaries in text.
        
        Returns:
            List of (position, section_type, marks)
        """
        sections = []
        
        for pattern, section_type, marks in ChapterSectionDetector.SECTION_PATTERNS:
            for match in re.finditer(pattern, text, re.IGNORECASE | re.MULTILINE):
                sections.append((match.start(), section_type, marks))
        
        sections.sort(key=lambda x: x[0])
        
        return sections
    
    @staticmethod
    def split_by_chapters(text: str) -> Dict[str, str]:
        """
        Split text into chapter-wise segments.
        
        Returns:
            Dictionary mapping chapter identifier to text content
        """
        chapters = ChapterSectionDetector.detect_chapters(text)
        
        if not chapters:
            return {"Chapter_1": text}
        
        result = {}
        
        for i, (pos, num, title) in enumerate(chapters):
            if i + 1 < len(chapters):
                next_pos = chapters[i + 1][0]
                chapter_text = text[pos:next_pos]
            else:
                chapter_text = text[pos:]
            
            chapter_key = f"Chapter_{num}" if num else f"Chapter_{i + 1}"
            result[chapter_key] = chapter_text
        
        return result


class NumberingResolver:
    """
    Resolves question numbering issues like resets and duplicates.
    """
    
    @staticmethod
    def resolve_duplicates(
        questions: List[Question]
    ) -> Tuple[List[Question], List[str]]:
        """
        Resolve duplicate question numbers by adding suffixes.
        
        Returns:
            (resolved_questions, list_of_changes)
        """
        changes = []
        seen: Dict[str, int] = {}
        
        for question in questions:
            key = f"{question.chapter}_{question.section}_{question.question_number}"
            
            if key in seen:
                seen[key] += 1
                old_num = question.question_number
                new_num = f"{question.question_number}{chr(64 + seen[key])}"
                question.question_number = new_num
                changes.append(f"Renamed Q{old_num} to Q{new_num} (duplicate)")
            else:
                seen[key] = 1
        
        return questions, changes
    
    @staticmethod
    def renumber_sequential(
        questions: List[Question], 
        start_from: int = 1
    ) -> List[Question]:
        """Renumber all questions sequentially"""
        for i, question in enumerate(questions, start=start_from):
            question.question_number = str(i)
        
        return questions
    
    @staticmethod
    def detect_numbering_gaps(questions: List[Question]) -> List[str]:
        """Detect gaps or anomalies in question numbering"""
        issues = []
        
        chapter_groups: Dict[str, List[int]] = {}
        
        for q in questions:
            key = q.chapter or "default"
            try:
                num = int(re.search(r'\d+', q.question_number).group())
                if key not in chapter_groups:
                    chapter_groups[key] = []
                chapter_groups[key].append(num)
            except (AttributeError, ValueError):
                issues.append(f"Invalid question number format: {q.question_number}")
        
        for chapter, numbers in chapter_groups.items():
            numbers.sort()
            
            for i in range(1, len(numbers)):
                if numbers[i] - numbers[i-1] > 1:
                    gap_start = numbers[i-1] + 1
                    gap_end = numbers[i] - 1
                    issues.append(
                        f"Chapter {chapter}: Missing Q{gap_start}-Q{gap_end}"
                    )
        
        return issues
