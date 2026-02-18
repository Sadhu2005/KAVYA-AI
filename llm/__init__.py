"""
LLM Integration Module
Handles Anthropic Claude API for text correction, structuring, and validation
"""

from .anthropic_client import AnthropicClient, LLMConfig, LLMResponse, ChunkResult
from .answer_validator import LLMAnswerValidator, AnswerValidationResult, BatchValidationResult, create_validator
from .validation_prompts import ValidationPrompts

__all__ = [
    "AnthropicClient", 
    "LLMConfig",
    "LLMResponse",
    "ChunkResult",
    "LLMAnswerValidator",
    "AnswerValidationResult",
    "BatchValidationResult",
    "create_validator",
    "ValidationPrompts"
]
