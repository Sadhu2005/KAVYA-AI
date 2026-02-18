"""
Question Parser
Parses structured JSON into question objects and manages question banks
"""

import re
from typing import List, Dict, Optional, Any
from dataclasses import dataclass, field
from enum import Enum
import logging

logger = logging.getLogger(__name__)

logger = logging.getLogger(__name__)


class QuestionType(Enum):
    """Question types supported"""
    MCQ = "MCQ"
    SHORT_ANSWER = "SHORT_ANSWER"
    LONG_ANSWER = "LONG_ANSWER"
    FILL_BLANK = "FILL_BLANK"
    TRUE_FALSE = "TRUE_FALSE"
    MATCH = "MATCH"
    UNKNOWN = "UNKNOWN"


@dataclass
class Question:
    """Represents a single question"""
    id: str
    question_number: str
    question_text: str
    question_type: QuestionType
    options: Optional[Dict[str, str]] = None
    correct_answer: Optional[str] = None
    marks: int = 1
    chapter: str = ""
    section: str = ""
    subject: str = ""
    language: str = "kannada"
    source_file: str = ""
    mapping_status: str = ""
    validation_issues: List[str] = field(default_factory=list)
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for JSON/Excel export"""
        return {
            "id": self.id,
            "question_number": self.question_number,
            "question": self.question_text,
            "type": self.question_type.value,
            "option_a": self.options.get("A", "") if self.options else "",
            "option_b": self.options.get("B", "") if self.options else "",
            "option_c": self.options.get("C", "") if self.options else "",
            "option_d": self.options.get("D", "") if self.options else "",
            "correct_answer": self.correct_answer or "",
            "marks": self.marks,
            "chapter": self.chapter,
            "section": self.section,
            "subject": self.subject,
            "language": self.language,
            "source_file": self.source_file
        }


@dataclass
class QuestionBank:
    """Collection of questions with metadata"""
    questions: List[Question] = field(default_factory=list)
    subject: str = ""
    grade: str = ""
    medium: str = "kannada"
    source_files: List[str] = field(default_factory=list)
    
    def add_question(self, question: Question):
        """Add a question to the bank"""
        self.questions.append(question)
    
    def get_by_type(self, q_type: QuestionType) -> List[Question]:
        """Get all questions of a specific type"""
        return [q for q in self.questions if q.question_type == q_type]
    
    def get_by_chapter(self, chapter: str) -> List[Question]:
        """Get all questions from a specific chapter"""
        return [q for q in self.questions if q.chapter == chapter]
    
    def get_mcqs(self) -> List[Question]:
        """Get all MCQ questions"""
        return self.get_by_type(QuestionType.MCQ)
    
    def get_stats(self) -> Dict[str, int]:
        """Get statistics about the question bank"""
        stats = {
            "total": len(self.questions),
            "mcq": 0,
            "short_answer": 0,
            "long_answer": 0,
            "fill_blank": 0,
            "true_false": 0,
            "match": 0,
            "unknown": 0
        }
        
        for q in self.questions:
            type_key = q.question_type.value.lower()
            if type_key in stats:
                stats[type_key] += 1
        
        return stats
    
    def to_list(self) -> List[Dict]:
        """Convert all questions to list of dictionaries"""
        return [q.to_dict() for q in self.questions]


class QuestionParser:
    """
    Parses LLM-structured JSON into Question objects.
    Handles various input formats and normalizes data.
    """
    
    TYPE_MAPPING = {
        "mcq": QuestionType.MCQ,
        "multiple choice": QuestionType.MCQ,
        "short": QuestionType.SHORT_ANSWER,
        "short_answer": QuestionType.SHORT_ANSWER,
        "short answer": QuestionType.SHORT_ANSWER,
        "1 mark": QuestionType.SHORT_ANSWER,
        "2 mark": QuestionType.SHORT_ANSWER,
        "2 marks": QuestionType.SHORT_ANSWER,
        "long": QuestionType.LONG_ANSWER,
        "long_answer": QuestionType.LONG_ANSWER,
        "long answer": QuestionType.LONG_ANSWER,
        "3 mark": QuestionType.LONG_ANSWER,
        "4 mark": QuestionType.LONG_ANSWER,
        "5 mark": QuestionType.LONG_ANSWER,
        "fill": QuestionType.FILL_BLANK,
        "fill_blank": QuestionType.FILL_BLANK,
        "fill in the blank": QuestionType.FILL_BLANK,
        "true_false": QuestionType.TRUE_FALSE,
        "true/false": QuestionType.TRUE_FALSE,
        "match": QuestionType.MATCH,
        "match the following": QuestionType.MATCH,
    }
    
    KANNADA_OPTION_MAP = {
        "ಅ": "A",
        "ಆ": "B", 
        "ಇ": "C",
        "ಈ": "D"
    }
    
    def __init__(self, subject: str = "", grade: str = ""):
        self.subject = subject
        self.grade = grade
        self.logger = logging.getLogger(self.__class__.__name__)
        self._question_counter = 0
    
    def parse(
        self, 
        json_data: Dict, 
        source_file: str = ""
    ) -> QuestionBank:
        """
        Parse structured JSON into a QuestionBank.
        
        Args:
            json_data: Structured question data from LLM
            source_file: Source PDF filename
            
        Returns:
            QuestionBank with parsed questions
        """
        bank = QuestionBank(
            subject=self.subject,
            grade=self.grade,
            source_files=[source_file] if source_file else []
        )
        
        chapter = json_data.get("chapter", "")
        section = json_data.get("section", "")
        
        questions_data = json_data.get("questions", [])
        
        if not questions_data:
            questions_data = json_data.get("data", [])
        
        for q_data in questions_data:
            try:
                question = self._parse_question(q_data, chapter, section, source_file)
                if question:
                    bank.add_question(question)
            except Exception as e:
                self.logger.warning(f"Failed to parse question: {e}")
                continue
        
        self.logger.info(f"Parsed {len(bank.questions)} questions from JSON")
        return bank
    
    def parse_multiple(
        self, 
        json_list: List[Dict],
        source_file: str = ""
    ) -> QuestionBank:
        """
        Parse multiple JSON structures into a single QuestionBank.
        
        Args:
            json_list: List of structured question data
            source_file: Source PDF filename
            
        Returns:
            Combined QuestionBank
        """
        combined_bank = QuestionBank(
            subject=self.subject,
            grade=self.grade
        )
        
        for json_data in json_list:
            if json_data:
                bank = self.parse(json_data, source_file)
                for question in bank.questions:
                    combined_bank.add_question(question)
        
        if source_file:
            combined_bank.source_files = [source_file]
        
        return combined_bank
    
    def _parse_question(
        self, 
        data: Dict, 
        chapter: str, 
        section: str,
        source_file: str
    ) -> Optional[Question]:
        """Parse a single question from dictionary"""
        
        self._question_counter += 1
        q_id = f"Q_{self._question_counter:05d}"
        
        q_number = str(data.get("question_number", data.get("number", "")))
        q_text = data.get("question", data.get("text", ""))
        
        if not q_text or len(q_text.strip()) < 5:
            return None
        
        q_type_str = str(data.get("type", "unknown")).lower()
        q_type = self.TYPE_MAPPING.get(q_type_str, QuestionType.UNKNOWN)
        
        options = self._parse_options(data.get("options"))
        
        correct = data.get("correct_answer", data.get("answer"))
        if correct:
            correct = self._normalize_option_key(str(correct))
        
        marks = data.get("marks", 1)
        if isinstance(marks, str):
            try:
                marks = int(re.search(r'\d+', marks).group())
            except:
                marks = 1
        
        return Question(
            id=q_id,
            question_number=q_number,
            question_text=q_text.strip(),
            question_type=q_type,
            options=options,
            correct_answer=correct,
            marks=marks,
            chapter=chapter,
            section=section,
            subject=self.subject,
            language="kannada",
            source_file=source_file
        )
    
    def _parse_options(self, options_data) -> Optional[Dict[str, str]]:
        """Parse options from various formats"""
        if not options_data:
            return None
        
        if isinstance(options_data, dict):
            normalized = {}
            for key, value in options_data.items():
                norm_key = self._normalize_option_key(str(key))
                normalized[norm_key] = str(value)
            return normalized
        
        if isinstance(options_data, list):
            options = {}
            labels = ["A", "B", "C", "D", "E", "F"]
            for i, opt in enumerate(options_data[:len(labels)]):
                options[labels[i]] = str(opt)
            return options
        
        return None
    
    def _normalize_option_key(self, key: str) -> str:
        """Normalize option keys to A, B, C, D format"""
        key = key.strip().upper()
        
        if key in self.KANNADA_OPTION_MAP:
            return self.KANNADA_OPTION_MAP[key]
        
        if key in ["A", "B", "C", "D", "E", "F"]:
            return key
        
        if key.startswith("(") and key.endswith(")"):
            return key[1:-1].upper()
        
        if key.endswith(")"):
            return key[0].upper()
        
        return key[0].upper() if key else ""
    
    def extract_questions_regex(self, text: str, chapter: str = "") -> QuestionBank:
        """
        Fallback: Extract questions using regex patterns.
        Use when LLM structuring fails.
        
        Args:
            text: Raw Kannada text
            chapter: Chapter name
            
        Returns:
            QuestionBank with extracted questions
        """
        bank = QuestionBank(subject=self.subject, grade=self.grade)
        
        mcq_pattern = r'(\d+)[.)\s]+(.+?)\n\s*[Aa\)ಅ]\s*(.+?)\n\s*[Bb\)ಆ]\s*(.+?)\n\s*[Cc\)ಇ]\s*(.+?)\n\s*[Dd\)ಈ]\s*(.+?)(?=\n\d+[.)\s]|\n\n|$)'
        
        for match in re.finditer(mcq_pattern, text, re.DOTALL):
            self._question_counter += 1
            
            question = Question(
                id=f"Q_{self._question_counter:05d}",
                question_number=match.group(1),
                question_text=match.group(2).strip(),
                question_type=QuestionType.MCQ,
                options={
                    "A": match.group(3).strip(),
                    "B": match.group(4).strip(),
                    "C": match.group(5).strip(),
                    "D": match.group(6).strip()
                },
                chapter=chapter,
                subject=self.subject
            )
            bank.add_question(question)
        
        short_pattern = r'(\d+)[.)\s]+(.{20,200})\?'
        
        for match in re.finditer(short_pattern, text):
            q_text = match.group(2).strip() + "?"
            
            existing = any(
                q.question_text == q_text 
                for q in bank.questions
            )
            
            if not existing:
                self._question_counter += 1
                question = Question(
                    id=f"Q_{self._question_counter:05d}",
                    question_number=match.group(1),
                    question_text=q_text,
                    question_type=QuestionType.SHORT_ANSWER,
                    chapter=chapter,
                    subject=self.subject
                )
                bank.add_question(question)
        
        return bank
