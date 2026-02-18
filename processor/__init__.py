"""
Question Processing Module
Handles parsing, validation, mapping, and deduplication of questions
"""

from .question_parser import QuestionParser, Question, QuestionBank, QuestionType
from .validators import JSONValidator, QuestionValidator, DuplicateDetector
from .answer_extractor import AnswerKeyExtractor, AnswerEntry, AnswerKeyResult, AnswerSectionSplitter
from .mapping_engine import (
    QuestionAnswerMapper, 
    MappingStatus, 
    MappingResult, 
    MappingReport,
    ChapterSectionDetector,
    NumberingResolver
)

__all__ = [
    "QuestionParser", 
    "Question", 
    "QuestionBank",
    "QuestionType",
    "JSONValidator",
    "QuestionValidator", 
    "DuplicateDetector",
    "AnswerKeyExtractor",
    "AnswerEntry",
    "AnswerKeyResult",
    "AnswerSectionSplitter",
    "QuestionAnswerMapper",
    "MappingStatus",
    "MappingResult",
    "MappingReport",
    "ChapterSectionDetector",
    "NumberingResolver"
]
