"""
Anthropic Claude API Client
Handles text correction, structuring, and validation with retry logic
"""

import anthropic
import json
import time
import logging
from typing import List, Dict, Optional, Any
from dataclasses import dataclass, field
from enum import Enum

logger = logging.getLogger(__name__)


class TaskType(Enum):
    """Types of LLM tasks"""
    CORRECTION = "correction"
    STRUCTURING = "structuring"
    VALIDATION = "validation"
    TRANSLATION = "translation"


@dataclass
class LLMConfig:
    """Configuration for LLM client"""
    api_key: str
    model: str = "claude-sonnet-4-20250514"
    max_tokens: int = 4096
    temperature: float = 0.1
    max_retries: int = 3
    retry_delay: float = 1.0


@dataclass
class LLMResponse:
    """Response from LLM"""
    success: bool
    content: str
    parsed_json: Optional[Dict] = None
    tokens_used: int = 0
    retries: int = 0
    error_message: Optional[str] = None


@dataclass
class ChunkResult:
    """Result of processing a single chunk"""
    chunk_index: int
    original_text: str
    corrected_text: str
    structured_data: Optional[Dict] = None
    success: bool = True
    error: Optional[str] = None


class PromptTemplates:
    """Prompt templates for different tasks"""
    
    KANNADA_CORRECTION = """You are a Kannada academic document correction system specialized in educational content.

INPUT TEXT (may contain Unicode corruption, OCR errors, or formatting issues):
<text>
{text}
</text>

TASKS:
1. Correct any Unicode corruption or character encoding issues in Kannada text
2. Fix spelling and grammar errors while preserving original meaning
3. Maintain proper Kannada script formation (vowels, consonants, conjuncts)
4. Keep numbers, question markers, and formatting intact
5. Do NOT translate - keep all Kannada text in Kannada

Return ONLY the corrected text, nothing else."""

    QUESTION_STRUCTURING = """You are a Kannada academic question extraction system.

INPUT TEXT (cleaned Kannada educational content):
<text>
{text}
</text>

CHAPTER/SUBJECT CONTEXT: {context}

TASKS:
1. Identify all questions in the text
2. Classify each question by type: MCQ, SHORT_ANSWER (1-2 marks), LONG_ANSWER (3-5 marks), FILL_BLANK, TRUE_FALSE, MATCH
3. Extract question numbers as they appear
4. For MCQs, extract all options (A, B, C, D or ಅ, ಆ, ಇ, ಈ)
5. If answer key is visible, include correct_answer

Return valid JSON in this exact format:
{{
  "chapter": "{chapter}",
  "section": "",
  "questions": [
    {{
      "type": "MCQ",
      "question_number": "1",
      "question": "ಪ್ರಶ್ನೆ ಇಲ್ಲಿ",
      "options": {{
        "A": "ಆಯ್ಕೆ ಅ",
        "B": "ಆಯ್ಕೆ ಬ",
        "C": "ಆಯ್ಕೆ ಕ",
        "D": "ಆಯ್ಕೆ ಡ"
      }},
      "correct_answer": null,
      "marks": 1
    }},
    {{
      "type": "SHORT_ANSWER",
      "question_number": "2",
      "question": "ಪ್ರಶ್ನೆ ಇಲ್ಲಿ",
      "options": null,
      "correct_answer": null,
      "marks": 2
    }}
  ]
}}

IMPORTANT: Return ONLY valid JSON, no explanations."""

    VALIDATION_PROMPT = """Review this structured question data for errors:

<data>
{json_data}
</data>

Check for:
1. Missing or incomplete questions
2. MCQs with fewer than 4 options
3. Duplicate questions
4. Malformed Kannada text
5. Incorrect question type classification

Return JSON:
{{
  "is_valid": true/false,
  "issues": ["issue 1", "issue 2"],
  "suggestions": ["fix 1", "fix 2"]
}}"""

    JSON_FIX_PROMPT = """The following text was supposed to be valid JSON but has formatting errors:

<broken_json>
{broken_json}
</broken_json>

Fix the JSON formatting and return ONLY valid JSON. Do not add explanations."""


class AnthropicClient:
    """
    Client for Anthropic Claude API with retry logic and JSON handling.
    Optimized for Kannada educational content processing.
    """
    
    def __init__(self, config: LLMConfig):
        self.config = config
        self.client = anthropic.Anthropic(api_key=config.api_key)
        self.logger = logging.getLogger(self.__class__.__name__)
        self.total_tokens_used = 0
    
    def correct_text(self, text: str) -> LLMResponse:
        """
        Correct Kannada text for encoding issues and errors.
        
        Args:
            text: Raw extracted text
            
        Returns:
            LLMResponse with corrected text
        """
        prompt = PromptTemplates.KANNADA_CORRECTION.format(text=text)
        return self._call_api(prompt, expect_json=False)
    
    def structure_questions(
        self, 
        text: str, 
        chapter: str = "",
        context: str = ""
    ) -> LLMResponse:
        """
        Extract and structure questions from text.
        
        Args:
            text: Cleaned Kannada text
            chapter: Chapter name/number
            context: Additional context (subject, grade, etc.)
            
        Returns:
            LLMResponse with structured JSON
        """
        prompt = PromptTemplates.QUESTION_STRUCTURING.format(
            text=text,
            chapter=chapter,
            context=context or "Karnataka State Board"
        )
        return self._call_api(prompt, expect_json=True)
    
    def validate_structure(self, json_data: Dict) -> LLMResponse:
        """
        Validate structured question data.
        
        Args:
            json_data: Structured question data
            
        Returns:
            LLMResponse with validation results
        """
        prompt = PromptTemplates.VALIDATION_PROMPT.format(
            json_data=json.dumps(json_data, ensure_ascii=False, indent=2)
        )
        return self._call_api(prompt, expect_json=True)
    
    def fix_json(self, broken_json: str) -> LLMResponse:
        """
        Attempt to fix malformed JSON.
        
        Args:
            broken_json: Malformed JSON string
            
        Returns:
            LLMResponse with fixed JSON
        """
        prompt = PromptTemplates.JSON_FIX_PROMPT.format(broken_json=broken_json)
        return self._call_api(prompt, expect_json=True)
    
    def process_chunks(
        self, 
        chunks: List[str], 
        chapter: str = "",
        context: str = "",
        progress_callback: Optional[callable] = None
    ) -> List[ChunkResult]:
        """
        Process multiple text chunks sequentially.
        
        Args:
            chunks: List of text chunks
            chapter: Chapter name/number
            context: Additional context
            progress_callback: Optional callback(current, total)
            
        Returns:
            List of ChunkResult objects
        """
        results = []
        
        for i, chunk in enumerate(chunks):
            self.logger.info(f"Processing chunk {i+1}/{len(chunks)}")
            
            if progress_callback:
                progress_callback(i + 1, len(chunks))
            
            correction_response = self.correct_text(chunk)
            
            if not correction_response.success:
                results.append(ChunkResult(
                    chunk_index=i,
                    original_text=chunk,
                    corrected_text=chunk,
                    success=False,
                    error=correction_response.error_message
                ))
                continue
            
            corrected_text = correction_response.content
            
            structure_response = self.structure_questions(
                corrected_text, 
                chapter=chapter,
                context=context
            )
            
            results.append(ChunkResult(
                chunk_index=i,
                original_text=chunk,
                corrected_text=corrected_text,
                structured_data=structure_response.parsed_json,
                success=structure_response.success,
                error=structure_response.error_message
            ))
            
            time.sleep(0.5)
        
        return results
    
    def _call_api(self, prompt: str, expect_json: bool = False) -> LLMResponse:
        """
        Make API call with retry logic.
        
        Args:
            prompt: The prompt to send
            expect_json: Whether to parse response as JSON
            
        Returns:
            LLMResponse object
        """
        last_error = None
        
        for attempt in range(self.config.max_retries):
            try:
                message = self.client.messages.create(
                    model=self.config.model,
                    max_tokens=self.config.max_tokens,
                    temperature=self.config.temperature,
                    messages=[
                        {"role": "user", "content": prompt}
                    ]
                )
                
                content = message.content[0].text
                tokens = message.usage.input_tokens + message.usage.output_tokens
                self.total_tokens_used += tokens
                
                parsed_json = None
                if expect_json:
                    parsed_json = self._parse_json(content)
                    
                    if parsed_json is None and attempt < self.config.max_retries - 1:
                        self.logger.warning(f"JSON parsing failed, attempting fix (attempt {attempt + 1})")
                        fix_response = self.fix_json(content)
                        if fix_response.success and fix_response.parsed_json:
                            parsed_json = fix_response.parsed_json
                
                return LLMResponse(
                    success=True,
                    content=content,
                    parsed_json=parsed_json,
                    tokens_used=tokens,
                    retries=attempt
                )
                
            except anthropic.RateLimitError as e:
                last_error = str(e)
                self.logger.warning(f"Rate limited, waiting... (attempt {attempt + 1})")
                time.sleep(self.config.retry_delay * (attempt + 1) * 2)
                
            except anthropic.APIError as e:
                last_error = str(e)
                self.logger.error(f"API error: {e} (attempt {attempt + 1})")
                time.sleep(self.config.retry_delay * (attempt + 1))
                
            except Exception as e:
                last_error = str(e)
                self.logger.error(f"Unexpected error: {e}")
                break
        
        return LLMResponse(
            success=False,
            content="",
            error_message=last_error,
            retries=self.config.max_retries
        )
    
    def _parse_json(self, text: str) -> Optional[Dict]:
        """Extract and parse JSON from response text"""
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            pass
        
        json_patterns = [
            r'```json\s*(.*?)\s*```',
            r'```\s*(.*?)\s*```',
            r'\{[\s\S]*\}',
        ]
        
        import re
        for pattern in json_patterns:
            match = re.search(pattern, text, re.DOTALL)
            if match:
                try:
                    json_str = match.group(1) if '```' in pattern else match.group(0)
                    return json.loads(json_str)
                except (json.JSONDecodeError, IndexError):
                    continue
        
        return None
    
    def get_usage_stats(self) -> Dict[str, int]:
        """Get token usage statistics"""
        return {
            "total_tokens": self.total_tokens_used,
            "estimated_cost_usd": self.total_tokens_used * 0.000003
        }
