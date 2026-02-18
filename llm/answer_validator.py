"""
LLM-based Answer Validator
Uses Claude API for intelligent answer validation and correction
"""

import json
import logging
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass, field

from .anthropic_client import AnthropicClient, LLMConfig, LLMResponse
from .validation_prompts import ValidationPrompts

import sys
from pathlib import Path
sys.path.append(str(Path(__file__).parent.parent))
from processor.question_parser import Question, QuestionBank, QuestionType

logger = logging.getLogger(__name__)


@dataclass
class AnswerValidationResult:
    """Result of answer validation"""
    question_id: str
    is_valid: bool
    answer_exists: bool
    answer_correct: Optional[bool] = None
    text_corrupted: bool = False
    corrected_question: Optional[str] = None
    corrected_options: Optional[Dict[str, str]] = None
    suggested_answer: Optional[str] = None
    confidence: float = 1.0
    issues: List[str] = field(default_factory=list)
    raw_response: Optional[str] = None


@dataclass
class BatchValidationResult:
    """Result of batch validation"""
    total_validated: int = 0
    valid_count: int = 0
    invalid_count: int = 0
    corrected_count: int = 0
    results: List[AnswerValidationResult] = field(default_factory=list)
    errors: List[str] = field(default_factory=list)


class LLMAnswerValidator:
    """
    Validates question-answer mappings using LLM.
    
    Features:
    - Single question validation
    - Batch validation for efficiency
    - Factual correctness checking
    - Kannada text correction
    - Missing answer suggestion
    """
    
    BATCH_SIZE = 10
    
    def __init__(self, llm_client: AnthropicClient):
        self.llm_client = llm_client
        self.logger = logging.getLogger(self.__class__.__name__)
    
    def validate_single(
        self, 
        question: Question,
        check_factual: bool = False
    ) -> AnswerValidationResult:
        """
        Validate a single question-answer mapping.
        
        Args:
            question: Question with answer to validate
            check_factual: Whether to verify factual correctness
            
        Returns:
            AnswerValidationResult
        """
        if question.question_type != QuestionType.MCQ:
            return self._validate_text_answer(question)
        
        if not question.options or not question.correct_answer:
            return AnswerValidationResult(
                question_id=question.id,
                is_valid=False,
                answer_exists=False,
                issues=["Missing options or answer"]
            )
        
        prompt = ValidationPrompts.format_mcq_for_validation(
            question_text=question.question_text,
            options=question.options,
            answer=question.correct_answer,
            marks=question.marks
        )
        
        response = self.llm_client._call_api(
            ValidationPrompts.ANSWER_VALIDATION.system_prompt + "\n\n" + prompt,
            expect_json=True
        )
        
        if not response.success or not response.parsed_json:
            return AnswerValidationResult(
                question_id=question.id,
                is_valid=True,
                answer_exists=question.correct_answer in question.options,
                issues=["LLM validation failed, using basic validation"],
                raw_response=response.content
            )
        
        data = response.parsed_json
        
        result = AnswerValidationResult(
            question_id=question.id,
            is_valid=data.get("is_valid", True),
            answer_exists=data.get("answer_exists", True),
            answer_correct=data.get("answer_seems_correct"),
            text_corrupted=data.get("text_corrupted", False),
            corrected_question=data.get("corrected_question"),
            corrected_options=data.get("corrected_options"),
            confidence=data.get("confidence", 0.8),
            issues=data.get("issues", []),
            raw_response=response.content
        )
        
        if check_factual and result.is_valid:
            factual_result = self._check_factual_correctness(question)
            if factual_result:
                result.answer_correct = factual_result.get("given_answer_correct")
                if not factual_result.get("given_answer_correct", True):
                    result.suggested_answer = factual_result.get("correct_answer")
                    result.issues.append(
                        f"Factual check: Answer may be incorrect. "
                        f"Suggested: {result.suggested_answer}"
                    )
        
        return result
    
    def validate_batch(
        self, 
        questions: List[Question],
        check_factual: bool = False
    ) -> BatchValidationResult:
        """
        Validate multiple questions in batches for efficiency.
        
        Args:
            questions: List of questions to validate
            check_factual: Whether to verify factual correctness
            
        Returns:
            BatchValidationResult
        """
        result = BatchValidationResult()
        
        mcq_questions = [q for q in questions if q.question_type == QuestionType.MCQ and q.correct_answer]
        
        for i in range(0, len(mcq_questions), self.BATCH_SIZE):
            batch = mcq_questions[i:i + self.BATCH_SIZE]
            batch_results = self._validate_batch_chunk(batch)
            result.results.extend(batch_results)
        
        for q in questions:
            if q.question_type != QuestionType.MCQ or not q.correct_answer:
                single_result = self._validate_text_answer(q)
                result.results.append(single_result)
        
        result.total_validated = len(result.results)
        result.valid_count = sum(1 for r in result.results if r.is_valid)
        result.invalid_count = sum(1 for r in result.results if not r.is_valid)
        result.corrected_count = sum(1 for r in result.results if r.corrected_question or r.corrected_options)
        
        return result
    
    def suggest_missing_answers(
        self, 
        questions: List[Question]
    ) -> Dict[str, Tuple[str, float]]:
        """
        Suggest answers for questions with missing answers.
        
        Args:
            questions: Questions without answers
            
        Returns:
            Dict mapping question_id to (suggested_answer, confidence)
        """
        suggestions = {}
        
        questions_data = []
        for q in questions:
            if q.question_type == QuestionType.MCQ and q.options:
                questions_data.append({
                    "question_number": q.question_number,
                    "question": q.question_text,
                    "options": q.options
                })
        
        if not questions_data:
            return suggestions
        
        prompt = ValidationPrompts.MISSING_ANSWER_DETECTION.user_prompt_template.format(
            questions_without_answers=json.dumps(questions_data, ensure_ascii=False, indent=2)
        )
        
        response = self.llm_client._call_api(
            ValidationPrompts.MISSING_ANSWER_DETECTION.system_prompt + "\n\n" + prompt,
            expect_json=True
        )
        
        if response.success and response.parsed_json:
            if isinstance(response.parsed_json, list):
                for item in response.parsed_json:
                    q_num = item.get("question_number")
                    suggested = item.get("suggested_answer")
                    confidence = item.get("confidence", 0.5)
                    
                    for q in questions:
                        if q.question_number == q_num:
                            suggestions[q.id] = (suggested, confidence)
                            break
        
        return suggestions
    
    def correct_kannada_text(
        self, 
        text: str,
        subject: str = "",
        section_type: str = ""
    ) -> Tuple[str, bool, List[str]]:
        """
        Correct Kannada text using LLM.
        
        Args:
            text: Text to correct
            subject: Subject context
            section_type: Section type context
            
        Returns:
            (corrected_text, was_corrupted, changes_made)
        """
        prompt = ValidationPrompts.KANNADA_CORRECTION.user_prompt_template.format(
            text=text,
            subject=subject or "General",
            section_type=section_type or "Questions"
        )
        
        response = self.llm_client._call_api(
            ValidationPrompts.KANNADA_CORRECTION.system_prompt + "\n\n" + prompt,
            expect_json=True
        )
        
        if response.success and response.parsed_json:
            data = response.parsed_json
            corrected = data.get("corrected_text", text)
            was_corrupted = data.get("has_corruption", False)
            changes = data.get("changes_made", [])
            return corrected, was_corrupted, changes
        
        return text, False, []
    
    def _validate_batch_chunk(
        self, 
        questions: List[Question]
    ) -> List[AnswerValidationResult]:
        """Validate a chunk of questions in a single API call"""
        questions_data = []
        
        for q in questions:
            questions_data.append({
                "question_number": q.question_number,
                "question": q.question_text,
                "options": q.options,
                "answer": q.correct_answer
            })
        
        prompt = ValidationPrompts.format_batch_validation(questions_data)
        
        response = self.llm_client._call_api(
            ValidationPrompts.BATCH_VALIDATION.system_prompt + "\n\n" + prompt,
            expect_json=True
        )
        
        results = []
        
        if response.success and response.parsed_json:
            if isinstance(response.parsed_json, list):
                for item in response.parsed_json:
                    q_num = item.get("question_number")
                    
                    matching_q = next(
                        (q for q in questions if q.question_number == q_num),
                        None
                    )
                    
                    if matching_q:
                        results.append(AnswerValidationResult(
                            question_id=matching_q.id,
                            is_valid=item.get("is_valid", True),
                            answer_exists=True,
                            corrected_question=item.get("corrected_text"),
                            issues=item.get("issues", [])
                        ))
        
        validated_ids = {r.question_id for r in results}
        for q in questions:
            if q.id not in validated_ids:
                results.append(AnswerValidationResult(
                    question_id=q.id,
                    is_valid=True,
                    answer_exists=q.correct_answer in q.options if q.options else False,
                    issues=["Batch validation incomplete"]
                ))
        
        return results
    
    def _validate_text_answer(self, question: Question) -> AnswerValidationResult:
        """Validate non-MCQ text answer"""
        if not question.correct_answer:
            return AnswerValidationResult(
                question_id=question.id,
                is_valid=False,
                answer_exists=False,
                issues=["No answer provided"]
            )
        
        prompt = ValidationPrompts.TEXT_ANSWER_VALIDATION.user_prompt_template.format(
            question_text=question.question_text,
            answer_text=question.correct_answer,
            marks=question.marks
        )
        
        response = self.llm_client._call_api(
            ValidationPrompts.TEXT_ANSWER_VALIDATION.system_prompt + "\n\n" + prompt,
            expect_json=True
        )
        
        if response.success and response.parsed_json:
            data = response.parsed_json
            return AnswerValidationResult(
                question_id=question.id,
                is_valid=data.get("is_relevant", True),
                answer_exists=True,
                text_corrupted=data.get("text_corrupted", False),
                corrected_question=data.get("corrected_answer"),
                confidence=data.get("completeness_score", 0.8),
                issues=data.get("missing_points", [])
            )
        
        return AnswerValidationResult(
            question_id=question.id,
            is_valid=True,
            answer_exists=True,
            issues=["Text validation skipped"]
        )
    
    def _check_factual_correctness(
        self, 
        question: Question
    ) -> Optional[Dict]:
        """Check if MCQ answer is factually correct"""
        if not question.options:
            return None
        
        prompt = ValidationPrompts.format_factual_check(
            question_text=question.question_text,
            options=question.options,
            answer=question.correct_answer,
            subject=question.subject,
            chapter=question.chapter
        )
        
        response = self.llm_client._call_api(
            ValidationPrompts.FACTUAL_VERIFICATION.system_prompt + "\n\n" + prompt,
            expect_json=True
        )
        
        if response.success and response.parsed_json:
            return response.parsed_json
        
        return None


def create_validator(api_key: str, model: str = "claude-sonnet-4-20250514") -> LLMAnswerValidator:
    """Factory function to create validator with default config"""
    config = LLMConfig(
        api_key=api_key,
        model=model,
        max_tokens=2048,
        temperature=0.1
    )
    client = AnthropicClient(config)
    return LLMAnswerValidator(client)
