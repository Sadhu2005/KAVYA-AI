"""
Validation Module
JSON validation, question validation, and duplicate detection
"""

import json
import re
from typing import List, Dict, Tuple, Optional, Any
from dataclasses import dataclass
from fuzzywuzzy import fuzz
import logging

from .question_parser import Question, QuestionBank, QuestionType

logger = logging.getLogger(__name__)


@dataclass
class ValidationResult:
    """Result of validation operation"""
    is_valid: bool
    errors: List[str]
    warnings: List[str]
    suggestions: List[str]


class JSONValidator:
    """Validates JSON responses from LLM"""
    
    REQUIRED_FIELDS = ["questions"]
    QUESTION_REQUIRED_FIELDS = ["question", "type"]
    MCQ_REQUIRED_FIELDS = ["options"]
    
    @staticmethod
    def validate(json_str: str) -> Tuple[bool, Optional[Dict], str]:
        """
        Validate and parse JSON string.
        
        Args:
            json_str: JSON string to validate
            
        Returns:
            (is_valid, parsed_dict, error_message)
        """
        try:
            data = json.loads(json_str)
            return True, data, ""
        except json.JSONDecodeError as e:
            return False, None, f"Invalid JSON: {str(e)}"
    
    @staticmethod
    def validate_structure(data: Dict) -> ValidationResult:
        """
        Validate the structure of parsed JSON.
        
        Args:
            data: Parsed JSON dictionary
            
        Returns:
            ValidationResult with detailed issues
        """
        errors = []
        warnings = []
        suggestions = []
        
        if "questions" not in data:
            if "data" in data:
                suggestions.append("Found 'data' key instead of 'questions'")
            else:
                errors.append("Missing 'questions' array")
        
        questions = data.get("questions", data.get("data", []))
        
        if not questions:
            errors.append("No questions found in data")
        
        for i, q in enumerate(questions):
            q_errors, q_warnings = JSONValidator._validate_question(q, i)
            errors.extend(q_errors)
            warnings.extend(q_warnings)
        
        return ValidationResult(
            is_valid=len(errors) == 0,
            errors=errors,
            warnings=warnings,
            suggestions=suggestions
        )
    
    @staticmethod
    def _validate_question(q: Dict, index: int) -> Tuple[List[str], List[str]]:
        """Validate a single question structure"""
        errors = []
        warnings = []
        prefix = f"Question {index + 1}"
        
        if "question" not in q and "text" not in q:
            errors.append(f"{prefix}: Missing question text")
        
        q_text = q.get("question", q.get("text", ""))
        if len(q_text) < 10:
            warnings.append(f"{prefix}: Question text is very short")
        
        q_type = q.get("type", "").upper()
        if q_type == "MCQ":
            options = q.get("options", {})
            if not options:
                errors.append(f"{prefix}: MCQ missing options")
            elif isinstance(options, dict) and len(options) < 2:
                warnings.append(f"{prefix}: MCQ has fewer than 2 options")
            elif isinstance(options, dict) and len(options) < 4:
                warnings.append(f"{prefix}: MCQ has fewer than 4 options")
        
        return errors, warnings
    
    @staticmethod
    def attempt_fix(json_str: str) -> Tuple[bool, Optional[Dict], str]:
        """
        Attempt to fix common JSON issues.
        
        Args:
            json_str: Potentially malformed JSON string
            
        Returns:
            (success, parsed_dict, message)
        """
        fixed = json_str.strip()
        
        if fixed.startswith("```json"):
            fixed = fixed[7:]
        if fixed.startswith("```"):
            fixed = fixed[3:]
        if fixed.endswith("```"):
            fixed = fixed[:-3]
        
        fixed = fixed.strip()
        
        try:
            return True, json.loads(fixed), "Fixed markdown code blocks"
        except json.JSONDecodeError:
            pass
        
        fixed = re.sub(r',\s*}', '}', fixed)
        fixed = re.sub(r',\s*]', ']', fixed)
        
        try:
            return True, json.loads(fixed), "Fixed trailing commas"
        except json.JSONDecodeError:
            pass
        
        fixed = fixed.replace("'", '"')
        
        try:
            return True, json.loads(fixed), "Fixed quote style"
        except json.JSONDecodeError:
            pass
        
        return False, None, "Could not fix JSON"


class QuestionValidator:
    """Validates individual questions and question banks"""
    
    KANNADA_RANGE = (0x0C80, 0x0CFF)
    MIN_KANNADA_RATIO = 0.3
    
    @staticmethod
    def validate_question(question: Question) -> ValidationResult:
        """Validate a single question"""
        errors = []
        warnings = []
        suggestions = []
        
        if not question.question_text:
            errors.append("Empty question text")
        elif len(question.question_text) < 10:
            warnings.append("Question text is very short")
        
        kannada_ratio = QuestionValidator._kannada_ratio(question.question_text)
        if kannada_ratio < QuestionValidator.MIN_KANNADA_RATIO:
            warnings.append(f"Low Kannada content ({kannada_ratio:.1%})")
        
        if question.question_type == QuestionType.MCQ:
            if not question.options:
                errors.append("MCQ missing options")
            else:
                if len(question.options) < 4:
                    warnings.append(f"MCQ has only {len(question.options)} options")
                
                for key, value in question.options.items():
                    if not value or len(value.strip()) < 1:
                        errors.append(f"Empty option {key}")
        
        if question.question_type == QuestionType.UNKNOWN:
            suggestions.append("Question type could not be determined")
        
        return ValidationResult(
            is_valid=len(errors) == 0,
            errors=errors,
            warnings=warnings,
            suggestions=suggestions
        )
    
    @staticmethod
    def validate_bank(bank: QuestionBank) -> ValidationResult:
        """Validate entire question bank"""
        errors = []
        warnings = []
        suggestions = []
        
        if len(bank.questions) == 0:
            errors.append("Question bank is empty")
        
        for i, question in enumerate(bank.questions):
            result = QuestionValidator.validate_question(question)
            
            for error in result.errors:
                errors.append(f"Q{i+1}: {error}")
            for warning in result.warnings:
                warnings.append(f"Q{i+1}: {warning}")
        
        numbers = [q.question_number for q in bank.questions if q.question_number]
        if numbers:
            unique_numbers = set(numbers)
            if len(unique_numbers) != len(numbers):
                warnings.append("Duplicate question numbers found")
        
        stats = bank.get_stats()
        if stats["unknown"] > stats["total"] * 0.2:
            warnings.append(f"{stats['unknown']} questions have unknown type")
        
        return ValidationResult(
            is_valid=len(errors) == 0,
            errors=errors,
            warnings=warnings,
            suggestions=suggestions
        )
    
    @staticmethod
    def _kannada_ratio(text: str) -> float:
        """Calculate Kannada character ratio"""
        if not text:
            return 0.0
        
        kannada_count = sum(
            1 for char in text
            if QuestionValidator.KANNADA_RANGE[0] <= ord(char) <= QuestionValidator.KANNADA_RANGE[1]
        )
        
        alpha_count = sum(1 for c in text if c.isalpha())
        return kannada_count / alpha_count if alpha_count > 0 else 0.0


class DuplicateDetector:
    """Detects and removes duplicate questions using fuzzy matching"""
    
    DEFAULT_THRESHOLD = 85
    
    def __init__(self, threshold: int = DEFAULT_THRESHOLD):
        """
        Initialize duplicate detector.
        
        Args:
            threshold: Similarity threshold (0-100) for considering duplicates
        """
        self.threshold = threshold
        self.logger = logging.getLogger(self.__class__.__name__)
    
    def find_duplicates(self, bank: QuestionBank) -> List[Tuple[int, int, int]]:
        """
        Find duplicate questions in a bank.
        
        Args:
            bank: QuestionBank to check
            
        Returns:
            List of (index1, index2, similarity_score) tuples
        """
        duplicates = []
        questions = bank.questions
        
        for i in range(len(questions)):
            for j in range(i + 1, len(questions)):
                score = fuzz.ratio(
                    questions[i].question_text,
                    questions[j].question_text
                )
                
                if score >= self.threshold:
                    duplicates.append((i, j, score))
                    self.logger.debug(
                        f"Duplicate found: Q{i+1} and Q{j+1} "
                        f"(similarity: {score}%)"
                    )
        
        return duplicates
    
    def remove_duplicates(self, bank: QuestionBank) -> Tuple[QuestionBank, int]:
        """
        Remove duplicate questions from bank.
        
        Args:
            bank: QuestionBank to deduplicate
            
        Returns:
            (deduplicated_bank, count_removed)
        """
        duplicates = self.find_duplicates(bank)
        
        to_remove = set()
        for i, j, score in duplicates:
            to_remove.add(j)
        
        new_bank = QuestionBank(
            subject=bank.subject,
            grade=bank.grade,
            medium=bank.medium,
            source_files=bank.source_files
        )
        
        for i, question in enumerate(bank.questions):
            if i not in to_remove:
                new_bank.add_question(question)
        
        removed_count = len(to_remove)
        if removed_count > 0:
            self.logger.info(f"Removed {removed_count} duplicate questions")
        
        return new_bank, removed_count
    
    def merge_banks(self, banks: List[QuestionBank]) -> QuestionBank:
        """
        Merge multiple question banks, removing cross-bank duplicates.
        
        Args:
            banks: List of QuestionBank objects
            
        Returns:
            Merged and deduplicated QuestionBank
        """
        merged = QuestionBank(
            subject=banks[0].subject if banks else "",
            grade=banks[0].grade if banks else ""
        )
        
        for bank in banks:
            for question in bank.questions:
                is_duplicate = any(
                    fuzz.ratio(question.question_text, q.question_text) >= self.threshold
                    for q in merged.questions
                )
                
                if not is_duplicate:
                    merged.add_question(question)
            
            merged.source_files.extend(bank.source_files)
        
        merged.source_files = list(set(merged.source_files))
        
        return merged
