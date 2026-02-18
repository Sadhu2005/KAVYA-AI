"""
KAVYA-AI: Kannada Academic PDF Structuring Engine
Main Pipeline Orchestrator with Question-Answer Mapping

Usage:
    python main.py input.pdf --subject "Science" --grade "10" --chapter "1"
    python main.py input.pdf --force-ocr
    python main.py input.pdf --output custom_name.xlsx
    python main.py input.pdf --validate  # Enable LLM validation
    python main.py input.pdf --store-db  # Store in SQLite database
"""

import argparse
import logging
import time
import json
from pathlib import Path
from typing import Optional, List, Dict, Tuple
from datetime import datetime

from config import PipelineConfig, ProcessingOptions
from extractor import PDFExtractor, OCRExtractor
from cleaner import KannadaNormalizer
from llm import AnthropicClient, LLMConfig, LLMAnswerValidator, create_validator
from processor import (
    QuestionParser, QuestionBank, JSONValidator, QuestionValidator, DuplicateDetector,
    AnswerKeyExtractor, AnswerSectionSplitter, QuestionAnswerMapper, 
    ChapterSectionDetector, NumberingResolver, MappingReport
)
from exporter import ExcelWriter, ExportConfig
from storage import QuestionDatabase, DatabaseConfig


def setup_logging(logs_dir: str) -> logging.Logger:
    """Configure logging for the pipeline"""
    Path(logs_dir).mkdir(parents=True, exist_ok=True)
    
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    log_file = Path(logs_dir) / f"pipeline_{timestamp}.log"
    
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        handlers=[
            logging.FileHandler(log_file, encoding='utf-8'),
            logging.StreamHandler()
        ]
    )
    
    return logging.getLogger("KAVYA-AI")


class KAVYAPipeline:
    """
    Main orchestrator for the PDF to Excel conversion pipeline.
    
    Enhanced Pipeline stages:
    1. PDF Extraction (digital or OCR)
    2. Content Splitting (Questions vs Answers)
    3. Text Normalization
    4. Chapter/Section Detection
    5. Question Extraction via LLM
    6. Answer Key Extraction
    7. Question-Answer Mapping
    8. LLM Validation (optional)
    9. Duplicate Detection
    10. Excel Export + Database Storage
    """
    
    def __init__(self, config: PipelineConfig):
        self.config = config
        self.logger = logging.getLogger(self.__class__.__name__)
        
        config.ensure_directories()
        
        self.pdf_extractor = PDFExtractor()
        self.ocr_extractor = OCRExtractor()
        self.normalizer = KannadaNormalizer()
        self.answer_extractor = AnswerKeyExtractor()
        self.mapper = QuestionAnswerMapper()
        
        self.llm_client: Optional[AnthropicClient] = None
        self.llm_validator: Optional[LLMAnswerValidator] = None
        
        if config.anthropic_api_key:
            llm_config = LLMConfig(
                api_key=config.anthropic_api_key,
                model=config.llm_model,
                max_tokens=config.llm_max_tokens,
                temperature=config.llm_temperature,
                max_retries=config.llm_max_retries
            )
            self.llm_client = AnthropicClient(llm_config)
            self.llm_validator = LLMAnswerValidator(self.llm_client)
        
        self.duplicate_detector = DuplicateDetector(config.duplicate_threshold)
        
        export_config = ExportConfig(
            output_dir=config.output_dir,
            separate_sheets_by_type=config.export_separate_by_type,
            include_stats_sheet=config.export_include_stats
        )
        self.excel_writer = ExcelWriter(export_config)
        
        self.errors: List[str] = []
        self.warnings: List[str] = []
    
    def process(self, options: ProcessingOptions) -> Optional[str]:
        """
        Run the complete pipeline on a PDF file.
        
        Args:
            options: Processing options including input file and metadata
            
        Returns:
            Path to output Excel file, or None if failed
        """
        start_time = time.time()
        self.errors = []
        self.warnings = []
        
        self.logger.info(f"{'='*60}")
        self.logger.info(f"KAVYA-AI Pipeline Starting")
        self.logger.info(f"Input: {options.input_file}")
        self.logger.info(f"{'='*60}")
        
        input_path = Path(options.input_file)
        if not input_path.exists():
            self.errors.append(f"Input file not found: {options.input_file}")
            return None
        
        self.logger.info("STAGE 1: Extracting text from PDF...")
        raw_text = self._extract_text(options)
        
        if not raw_text:
            self.errors.append("Text extraction failed - no text extracted")
            return None
        
        self.logger.info(f"  Extracted {len(raw_text)} characters")
        
        self.logger.info("STAGE 2: Splitting content (Questions vs Answers)...")
        questions_text, answers_text = AnswerSectionSplitter.split(raw_text)
        self.logger.info(f"  Questions section: {len(questions_text)} chars")
        self.logger.info(f"  Answers section: {len(answers_text)} chars")
        
        self.logger.info("STAGE 3: Normalizing text...")
        q_norm_result = self.normalizer.normalize(questions_text)
        a_norm_result = self.normalizer.normalize(answers_text)
        
        normalized_questions = q_norm_result.normalized_text
        normalized_answers = a_norm_result.normalized_text
        
        self.logger.info(f"  Questions quality score: {q_norm_result.quality_score:.2f}")
        self.logger.info(f"  Answers quality score: {a_norm_result.quality_score:.2f}")
        
        self.logger.info("STAGE 4: Detecting chapters and sections...")
        chapters = ChapterSectionDetector.detect_chapters(normalized_questions)
        sections = ChapterSectionDetector.detect_sections(normalized_questions)
        self.logger.info(f"  Found {len(chapters)} chapters, {len(sections)} sections")
        
        self.logger.info("STAGE 5: Extracting questions...")
        chunks = self.normalizer.split_into_chunks(
            normalized_questions,
            max_tokens=self.config.chunk_size_tokens,
            overlap=self.config.chunk_overlap
        )
        self.logger.info(f"  Split into {len(chunks)} chunks")
        
        question_bank: Optional[QuestionBank] = None
        
        if self.llm_client and not options.skip_llm:
            question_bank = self._process_with_llm(chunks, options)
        else:
            self.logger.info("  Using regex fallback (LLM skipped)...")
            parser = QuestionParser(subject=options.subject, grade=options.grade)
            question_bank = parser.extract_questions_regex(normalized_questions, options.chapter)
            self.warnings.append("Used regex extraction instead of LLM")
        
        if not question_bank or len(question_bank.questions) == 0:
            self.errors.append("No questions extracted from document")
            self._save_intermediate(normalized_questions, options, "questions")
            return None
        
        self.logger.info(f"  Extracted {len(question_bank.questions)} questions")
        
        self.logger.info("STAGE 6: Extracting answer key...")
        answer_result = self.answer_extractor.extract(
            normalized_answers, 
            chapter=options.chapter
        )
        self.logger.info(f"  Found {answer_result.total_answers} answers")
        self.logger.info(f"  Format detected: {answer_result.format_detected.value}")
        
        if answer_result.errors:
            self.warnings.extend(answer_result.errors)
        
        self.logger.info("STAGE 7: Mapping questions to answers...")
        question_bank, mapping_report = self.mapper.map(question_bank, answer_result)
        
        self.logger.info(f"  Mapped successfully: {mapping_report.mapped_successfully}")
        self.logger.info(f"  Answers not found: {mapping_report.answers_not_found}")
        self.logger.info(f"  Invalid answers: {mapping_report.invalid_answers}")
        
        self.errors.extend(mapping_report.errors)
        self.warnings.extend(mapping_report.warnings)
        
        if options.enable_validation and self.llm_validator:
            self.logger.info("STAGE 8: LLM Validation...")
            question_bank = self._validate_with_llm(question_bank, options)
        else:
            self.logger.info("STAGE 8: Skipping LLM validation")
        
        self.logger.info("STAGE 9: Resolving duplicates and numbering...")
        
        numbering_issues = NumberingResolver.detect_numbering_gaps(question_bank.questions)
        if numbering_issues:
            self.warnings.extend(numbering_issues)
        
        question_bank.questions, renaming_changes = NumberingResolver.resolve_duplicates(
            question_bank.questions
        )
        if renaming_changes:
            self.warnings.extend(renaming_changes)
        
        question_bank, removed = self.duplicate_detector.remove_duplicates(question_bank)
        if removed > 0:
            self.logger.info(f"  Removed {removed} duplicate questions")
        
        validation_result = QuestionValidator.validate_bank(question_bank)
        self.warnings.extend(validation_result.warnings)
        
        self.logger.info("STAGE 10: Exporting results...")
        output_filename = options.get_output_filename()
        
        all_issues = self.errors + [f"WARNING: {w}" for w in self.warnings[:20]]
        
        output_path = self.excel_writer.export(
            question_bank,
            filename=output_filename,
            errors=all_issues if all_issues else None
        )
        
        self.logger.info(f"  Excel saved: {output_path}")
        
        if options.store_in_db:
            self._store_in_database(question_bank, options, mapping_report, start_time)
        
        elapsed_time = time.time() - start_time
        
        self._log_final_summary(question_bank, mapping_report, elapsed_time)
        
        return output_path
    
    def _extract_text(self, options: ProcessingOptions) -> Optional[str]:
        """Extract text from PDF using appropriate method"""
        if options.force_ocr:
            self.logger.info("  Using OCR (forced)")
            ocr_result = self.ocr_extractor.extract(
                options.input_file,
                language=self.config.default_language,
                dpi=self.config.ocr_dpi
            )
            
            if ocr_result.success:
                return self.ocr_extractor.get_full_text(ocr_result)
            else:
                self.errors.append(f"OCR failed: {ocr_result.error_message}")
                return None
        
        pdf_result = self.pdf_extractor.extract(options.input_file)
        
        if not pdf_result.success:
            self.errors.append(f"PDF extraction failed: {pdf_result.error_message}")
            return None
        
        if self.pdf_extractor.needs_ocr(pdf_result):
            self.logger.info("  PDF needs OCR, switching to OCR extraction...")
            ocr_result = self.ocr_extractor.extract(
                options.input_file,
                language=self.config.default_language,
                dpi=self.config.ocr_dpi
            )
            
            if ocr_result.success:
                return self.ocr_extractor.get_full_text(ocr_result)
            else:
                self.warnings.append("OCR also failed, using original extraction")
        
        return self.pdf_extractor.get_full_text(pdf_result)
    
    def _process_with_llm(
        self, 
        chunks: List[str], 
        options: ProcessingOptions
    ) -> Optional[QuestionBank]:
        """Process chunks with LLM for correction and structuring"""
        parser = QuestionParser(subject=options.subject, grade=options.grade)
        all_json_results = []
        
        def progress_callback(current: int, total: int):
            self.logger.info(f"  Processing chunk {current}/{total}")
        
        chunk_results = self.llm_client.process_chunks(
            chunks,
            chapter=options.chapter,
            context=f"Subject: {options.subject}, Grade: {options.grade}",
            progress_callback=progress_callback
        )
        
        for result in chunk_results:
            if result.success and result.structured_data:
                validation = JSONValidator.validate_structure(result.structured_data)
                
                if validation.is_valid:
                    all_json_results.append(result.structured_data)
                else:
                    self.warnings.extend(validation.errors)
                    if result.structured_data.get("questions"):
                        all_json_results.append(result.structured_data)
            else:
                if result.error:
                    self.warnings.append(f"Chunk {result.chunk_index}: {result.error}")
        
        if not all_json_results:
            return None
        
        question_bank = parser.parse_multiple(
            all_json_results,
            source_file=options.input_file
        )
        
        question_bank.subject = options.subject
        question_bank.grade = options.grade
        
        return question_bank
    
    def _validate_with_llm(
        self, 
        question_bank: QuestionBank,
        options: ProcessingOptions
    ) -> QuestionBank:
        """Run LLM validation on mapped questions"""
        questions_to_validate = [
            q for q in question_bank.questions 
            if q.correct_answer and hasattr(q, 'mapping_status') and q.mapping_status == 'OK'
        ]
        
        if not questions_to_validate:
            self.logger.info("  No questions to validate")
            return question_bank
        
        self.logger.info(f"  Validating {len(questions_to_validate)} questions...")
        
        validation_result = self.llm_validator.validate_batch(
            questions_to_validate[:50],
            check_factual=options.check_factual
        )
        
        self.logger.info(f"  Valid: {validation_result.valid_count}")
        self.logger.info(f"  Invalid: {validation_result.invalid_count}")
        self.logger.info(f"  Corrected: {validation_result.corrected_count}")
        
        for vr in validation_result.results:
            for q in question_bank.questions:
                if q.id == vr.question_id:
                    if vr.corrected_question:
                        q.question_text = vr.corrected_question
                    if vr.corrected_options:
                        q.options = vr.corrected_options
                    if not vr.is_valid:
                        q.mapping_status = "NEEDS_REVIEW"
                        q.validation_issues = vr.issues
                    break
        
        return question_bank
    
    def _store_in_database(
        self, 
        question_bank: QuestionBank,
        options: ProcessingOptions,
        mapping_report: MappingReport,
        start_time: float
    ):
        """Store results in SQLite database"""
        self.logger.info("  Storing in database...")
        
        db_config = DatabaseConfig(db_path="data/kavya_questions.db")
        
        with QuestionDatabase(db_config) as db:
            stored, failed = db.store_question_bank(
                question_bank,
                source_file=options.input_file
            )
            
            db.log_extraction(
                source_file=options.input_file,
                subject=options.subject,
                total_questions=len(question_bank.questions),
                successful_mappings=mapping_report.mapped_successfully,
                errors=self.errors,
                warnings=self.warnings,
                processing_time=time.time() - start_time
            )
            
            self.logger.info(f"  Database: Stored {stored}, Failed {failed}")
    
    def _save_intermediate(self, text: str, options: ProcessingOptions, suffix: str = ""):
        """Save intermediate normalized text for debugging"""
        input_path = Path(options.input_file)
        output_path = Path(self.config.temp_dir) / f"{input_path.stem}_{suffix}_normalized.txt"
        
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write(text)
        
        self.logger.info(f"  Saved intermediate: {output_path}")
    
    def _log_final_summary(
        self, 
        bank: QuestionBank, 
        mapping_report: MappingReport,
        elapsed_time: float
    ):
        """Log final processing summary"""
        stats = bank.get_stats()
        
        self.logger.info("")
        self.logger.info("=" * 60)
        self.logger.info("PIPELINE COMPLETE - FINAL SUMMARY")
        self.logger.info("=" * 60)
        self.logger.info(f"Total Questions Extracted: {stats['total']}")
        self.logger.info(f"  - MCQ: {stats['mcq']}")
        self.logger.info(f"  - Short Answer: {stats['short_answer']}")
        self.logger.info(f"  - Long Answer: {stats['long_answer']}")
        self.logger.info(f"  - Other: {stats['fill_blank'] + stats['true_false'] + stats['match'] + stats['unknown']}")
        self.logger.info("")
        self.logger.info("Answer Mapping Results:")
        self.logger.info(f"  - Successfully Mapped: {mapping_report.mapped_successfully}")
        self.logger.info(f"  - Answers Not Found: {mapping_report.answers_not_found}")
        self.logger.info(f"  - Invalid/Mismatched: {mapping_report.invalid_answers + mapping_report.option_mismatches}")
        self.logger.info("")
        self.logger.info(f"Processing Time: {elapsed_time:.2f} seconds")
        self.logger.info(f"Errors: {len(self.errors)}")
        self.logger.info(f"Warnings: {len(self.warnings)}")
        
        if self.llm_client:
            usage = self.llm_client.get_usage_stats()
            self.logger.info(f"LLM Tokens Used: {usage['total_tokens']}")
            self.logger.info(f"Estimated Cost: ${usage['estimated_cost_usd']:.4f}")
        
        self.logger.info("=" * 60)


def main():
    """CLI entry point"""
    parser = argparse.ArgumentParser(
        description="KAVYA-AI: Kannada Academic PDF Structuring Engine",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python main.py textbook.pdf --subject "Science" --grade "10"
  python main.py workbook.pdf --force-ocr --validate
  python main.py questions.pdf --skip-llm --output results.xlsx
  python main.py exam.pdf --store-db --check-factual
        """
    )
    
    parser.add_argument(
        "input_file",
        help="Path to input PDF file"
    )
    
    parser.add_argument(
        "--subject", "-s",
        default="",
        help="Subject name (e.g., 'Science', 'Social Studies')"
    )
    
    parser.add_argument(
        "--grade", "-g",
        default="",
        help="Grade/class level (e.g., '10', '9')"
    )
    
    parser.add_argument(
        "--chapter", "-c",
        default="",
        help="Chapter name or number"
    )
    
    parser.add_argument(
        "--force-ocr",
        action="store_true",
        help="Force OCR even for digital PDFs"
    )
    
    parser.add_argument(
        "--skip-llm",
        action="store_true",
        help="Skip LLM processing (use regex only)"
    )
    
    parser.add_argument(
        "--validate",
        action="store_true",
        dest="enable_validation",
        help="Enable LLM validation of mapped answers"
    )
    
    parser.add_argument(
        "--check-factual",
        action="store_true",
        help="Check factual correctness of answers (slower)"
    )
    
    parser.add_argument(
        "--store-db",
        action="store_true",
        dest="store_in_db",
        help="Store results in SQLite database"
    )
    
    parser.add_argument(
        "--output", "-o",
        default=None,
        help="Custom output filename"
    )
    
    parser.add_argument(
        "--api-key",
        default=None,
        help="Anthropic API key (or set ANTHROPIC_API_KEY env var)"
    )
    
    args = parser.parse_args()
    
    config = PipelineConfig.from_env()
    
    if args.api_key:
        config.anthropic_api_key = args.api_key
    
    logger = setup_logging(config.logs_dir)
    
    config_errors = config.validate()
    if config_errors and not args.skip_llm:
        for error in config_errors:
            logger.error(f"Configuration error: {error}")
        logger.warning("Use --skip-llm to run without LLM processing")
        return 1
    
    options = ProcessingOptions(
        input_file=args.input_file,
        subject=args.subject,
        grade=args.grade,
        chapter=args.chapter,
        force_ocr=args.force_ocr,
        skip_llm=args.skip_llm,
        custom_output_name=args.output,
        enable_validation=args.enable_validation,
        check_factual=args.check_factual,
        store_in_db=args.store_in_db
    )
    
    pipeline = KAVYAPipeline(config)
    output_path = pipeline.process(options)
    
    if output_path:
        logger.info(f"\nSUCCESS! Output saved to: {output_path}")
        return 0
    else:
        logger.error("\nPipeline failed. Check logs for details.")
        return 1


if __name__ == "__main__":
    exit(main())
