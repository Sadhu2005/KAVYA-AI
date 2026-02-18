"""
LLM Validation Prompts
Specialized prompts for answer validation and quality assurance
"""

from typing import Dict, List, Optional
from dataclasses import dataclass


@dataclass
class ValidationPrompt:
    """Container for validation prompt and expected response format"""
    system_prompt: str
    user_prompt_template: str
    expected_fields: List[str]


class ValidationPrompts:
    """
    Collection of LLM validation prompts for different validation tasks.
    """
    
    ANSWER_VALIDATION = ValidationPrompt(
        system_prompt="""You are a Kannada educational content validation system. 
Your task is to validate question-answer mappings for accuracy and completeness.
Always respond in valid JSON format.""",
        
        user_prompt_template="""Validate this question-answer mapping:

QUESTION:
{question_text}

OPTIONS:
A) {option_a}
B) {option_b}
C) {option_c}
D) {option_d}

EXTRACTED ANSWER: {answer}

TASKS:
1. Check if the answer option ({answer}) exists in the given options
2. Check if the question text or options appear corrupted or incomplete
3. If this is a factual question, verify if the answer seems logically correct
4. Identify any Kannada text corruption that needs fixing

Return JSON:
{{
    "is_valid": true/false,
    "answer_exists": true/false,
    "answer_seems_correct": true/false,
    "text_corrupted": true/false,
    "corrected_question": "fixed question text if corrupted, else null",
    "corrected_options": {{"A": "...", "B": "...", "C": "...", "D": "..."}} or null,
    "confidence": 0.0-1.0,
    "issues": ["list of issues found"],
    "suggestions": ["list of suggestions"]
}}""",
        
        expected_fields=["is_valid", "answer_exists", "answer_seems_correct", "confidence"]
    )
    
    TEXT_ANSWER_VALIDATION = ValidationPrompt(
        system_prompt="""You are a Kannada educational content validator.
Validate text answers for descriptive questions.
Respond in valid JSON format.""",
        
        user_prompt_template="""Validate this descriptive answer:

QUESTION ({marks} marks):
{question_text}

ANSWER:
{answer_text}

TASKS:
1. Check if the answer is relevant to the question
2. Check if the answer length is appropriate for {marks} marks
3. Identify any Kannada text corruption
4. Assess answer completeness

Return JSON:
{{
    "is_relevant": true/false,
    "length_appropriate": true/false,
    "text_corrupted": true/false,
    "completeness_score": 0.0-1.0,
    "corrected_answer": "fixed answer if corrupted, else null",
    "missing_points": ["list of potentially missing points"],
    "suggestions": ["list of suggestions"]
}}""",
        
        expected_fields=["is_relevant", "length_appropriate", "completeness_score"]
    )
    
    BATCH_VALIDATION = ValidationPrompt(
        system_prompt="""You are a Kannada educational content batch validator.
Validate multiple question-answer pairs efficiently.
Respond in valid JSON format.""",
        
        user_prompt_template="""Validate these question-answer mappings:

{questions_json}

For each question, check:
1. Answer option exists
2. Text is not corrupted
3. Answer seems logically correct (if factual)

Return JSON array:
[
    {{
        "question_number": "1",
        "is_valid": true/false,
        "issues": ["list of issues"],
        "corrected_text": null or "corrected text"
    }},
    ...
]""",
        
        expected_fields=["question_number", "is_valid"]
    )
    
    FACTUAL_VERIFICATION = ValidationPrompt(
        system_prompt="""You are an educational fact-checker for Karnataka State Board content.
Verify factual accuracy of question-answer pairs.
Respond in valid JSON format.""",
        
        user_prompt_template="""Verify the factual accuracy:

SUBJECT: {subject}
CHAPTER: {chapter}

QUESTION:
{question_text}

OPTIONS:
A) {option_a}
B) {option_b}
C) {option_c}
D) {option_d}

GIVEN ANSWER: {answer}

TASKS:
1. Is this a factual question that can be verified?
2. If yes, is the given answer factually correct?
3. If incorrect, what is the correct answer?

Return JSON:
{{
    "is_factual_question": true/false,
    "can_verify": true/false,
    "given_answer_correct": true/false,
    "correct_answer": "A/B/C/D or null if cannot verify",
    "explanation": "brief explanation",
    "confidence": 0.0-1.0
}}""",
        
        expected_fields=["is_factual_question", "given_answer_correct", "confidence"]
    )
    
    KANNADA_CORRECTION = ValidationPrompt(
        system_prompt="""You are a Kannada language expert specializing in educational content.
Fix Unicode corruption and text errors while preserving meaning.
Respond in valid JSON format.""",
        
        user_prompt_template="""Fix any Kannada text corruption:

ORIGINAL TEXT:
{text}

CONTEXT: This is from a {subject} textbook, {section_type} section.

TASKS:
1. Fix any Unicode corruption or character encoding issues
2. Fix broken Kannada conjuncts (ottakshara)
3. Fix spacing issues between words
4. Preserve original meaning and structure
5. Do NOT translate to English

Return JSON:
{{
    "has_corruption": true/false,
    "corrected_text": "the corrected Kannada text",
    "changes_made": ["list of changes"],
    "confidence": 0.0-1.0
}}""",
        
        expected_fields=["has_corruption", "corrected_text", "confidence"]
    )
    
    MISSING_ANSWER_DETECTION = ValidationPrompt(
        system_prompt="""You are analyzing educational content for missing answers.
Identify questions that likely have missing or incorrect answer mappings.
Respond in valid JSON format.""",
        
        user_prompt_template="""Analyze these questions with missing answers:

{questions_without_answers}

For each question, suggest:
1. Most likely correct answer based on question content
2. Confidence level
3. Reasoning

Return JSON:
[
    {{
        "question_number": "1",
        "suggested_answer": "A/B/C/D",
        "confidence": 0.0-1.0,
        "reasoning": "brief explanation"
    }},
    ...
]""",
        
        expected_fields=["question_number", "suggested_answer", "confidence"]
    )
    
    @staticmethod
    def format_mcq_for_validation(
        question_text: str,
        options: Dict[str, str],
        answer: str,
        marks: int = 1
    ) -> str:
        """Format MCQ data for validation prompt"""
        return ValidationPrompts.ANSWER_VALIDATION.user_prompt_template.format(
            question_text=question_text,
            option_a=options.get("A", "N/A"),
            option_b=options.get("B", "N/A"),
            option_c=options.get("C", "N/A"),
            option_d=options.get("D", "N/A"),
            answer=answer,
            marks=marks
        )
    
    @staticmethod
    def format_batch_validation(questions: List[Dict]) -> str:
        """Format multiple questions for batch validation"""
        import json
        questions_json = json.dumps(questions, ensure_ascii=False, indent=2)
        return ValidationPrompts.BATCH_VALIDATION.user_prompt_template.format(
            questions_json=questions_json
        )
    
    @staticmethod
    def format_factual_check(
        question_text: str,
        options: Dict[str, str],
        answer: str,
        subject: str = "",
        chapter: str = ""
    ) -> str:
        """Format question for factual verification"""
        return ValidationPrompts.FACTUAL_VERIFICATION.user_prompt_template.format(
            subject=subject or "General",
            chapter=chapter or "Unknown",
            question_text=question_text,
            option_a=options.get("A", "N/A"),
            option_b=options.get("B", "N/A"),
            option_c=options.get("C", "N/A"),
            option_d=options.get("D", "N/A"),
            answer=answer
        )
