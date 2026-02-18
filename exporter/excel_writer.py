"""
Excel Writer Module
Exports question banks to structured Excel files with formatting
"""

import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Font, Alignment, PatternFill, Border, Side
from openpyxl.utils.dataframe import dataframe_to_rows
from openpyxl.worksheet.worksheet import Worksheet
from pathlib import Path
from typing import List, Dict, Optional
from dataclasses import dataclass
import logging
from datetime import datetime

import sys
sys.path.append(str(Path(__file__).parent.parent))
from processor.question_parser import QuestionBank, Question, QuestionType

logger = logging.getLogger(__name__)


@dataclass
class ExportConfig:
    """Configuration for Excel export"""
    output_dir: str = "output"
    include_metadata: bool = True
    separate_sheets_by_type: bool = True
    separate_sheets_by_chapter: bool = False
    include_stats_sheet: bool = True
    freeze_header: bool = True
    auto_filter: bool = True
    column_width_auto: bool = True


class ExcelWriter:
    """
    Exports question banks to professionally formatted Excel files.
    
    Features:
    - Separate sheets by question type or chapter
    - Auto-formatting and column width adjustment
    - Statistics summary sheet
    - Error log sheet
    """
    
    HEADER_FILL = PatternFill(start_color="4472C4", end_color="4472C4", fill_type="solid")
    HEADER_FONT = Font(bold=True, color="FFFFFF", size=11)
    
    MCQ_FILL = PatternFill(start_color="E2EFDA", end_color="E2EFDA", fill_type="solid")
    SHORT_FILL = PatternFill(start_color="FFF2CC", end_color="FFF2CC", fill_type="solid")
    LONG_FILL = PatternFill(start_color="FCE4D6", end_color="FCE4D6", fill_type="solid")
    
    BORDER = Border(
        left=Side(style='thin'),
        right=Side(style='thin'),
        top=Side(style='thin'),
        bottom=Side(style='thin')
    )
    
    COLUMNS = [
        ("ID", 12),
        ("Q.No", 8),
        ("Type", 15),
        ("Question", 60),
        ("Option A", 25),
        ("Option B", 25),
        ("Option C", 25),
        ("Option D", 25),
        ("Answer", 10),
        ("Marks", 8),
        ("Chapter", 20),
        ("Section", 15),
        ("Subject", 15),
        ("Language", 10),
        ("Status", 18)
    ]
    
    STATUS_FILLS = {
        "OK": PatternFill(start_color="C6EFCE", end_color="C6EFCE", fill_type="solid"),
        "ANSWER_NOT_FOUND": PatternFill(start_color="FFC7CE", end_color="FFC7CE", fill_type="solid"),
        "INVALID_ANSWER": PatternFill(start_color="FF6B6B", end_color="FF6B6B", fill_type="solid"),
        "OPTION_MISMATCH": PatternFill(start_color="FFEB9C", end_color="FFEB9C", fill_type="solid"),
        "NEEDS_REVIEW": PatternFill(start_color="B4C6E7", end_color="B4C6E7", fill_type="solid"),
        "TEXT_ANSWER": PatternFill(start_color="E2EFDA", end_color="E2EFDA", fill_type="solid"),
    }
    
    def __init__(self, config: Optional[ExportConfig] = None):
        self.config = config or ExportConfig()
        self.logger = logging.getLogger(self.__class__.__name__)
        
        output_path = Path(self.config.output_dir)
        output_path.mkdir(parents=True, exist_ok=True)
    
    def export(
        self, 
        bank: QuestionBank, 
        filename: Optional[str] = None,
        errors: Optional[List[str]] = None
    ) -> str:
        """
        Export question bank to Excel file.
        
        Args:
            bank: QuestionBank to export
            filename: Output filename (auto-generated if None)
            errors: Optional list of processing errors to include
            
        Returns:
            Path to created Excel file
        """
        if not filename:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            subject = bank.subject.replace(" ", "_") or "questions"
            filename = f"{subject}_{timestamp}.xlsx"
        
        output_path = Path(self.config.output_dir) / filename
        
        wb = Workbook()
        wb.remove(wb.active)
        
        if self.config.separate_sheets_by_type:
            self._create_type_sheets(wb, bank)
        else:
            self._create_all_questions_sheet(wb, bank)
        
        if self.config.include_stats_sheet:
            self._create_stats_sheet(wb, bank)
        
        if errors:
            self._create_errors_sheet(wb, errors)
        
        wb.save(output_path)
        self.logger.info(f"Exported {len(bank.questions)} questions to {output_path}")
        
        return str(output_path)
    
    def export_to_csv(self, bank: QuestionBank, filename: Optional[str] = None) -> str:
        """Export question bank to CSV file"""
        if not filename:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"questions_{timestamp}.csv"
        
        output_path = Path(self.config.output_dir) / filename
        
        df = self._bank_to_dataframe(bank)
        df.to_csv(output_path, index=False, encoding='utf-8-sig')
        
        self.logger.info(f"Exported to CSV: {output_path}")
        return str(output_path)
    
    def _create_type_sheets(self, wb: Workbook, bank: QuestionBank):
        """Create separate sheets for each question type"""
        type_groups = {}
        
        for question in bank.questions:
            q_type = question.question_type.value
            if q_type not in type_groups:
                type_groups[q_type] = []
            type_groups[q_type].append(question)
        
        sheet_order = ["MCQ", "SHORT_ANSWER", "LONG_ANSWER", "FILL_BLANK", "TRUE_FALSE", "MATCH", "UNKNOWN"]
        
        for q_type in sheet_order:
            if q_type in type_groups:
                questions = type_groups[q_type]
                sheet_name = self._get_sheet_name(q_type)
                ws = wb.create_sheet(title=sheet_name)
                self._populate_sheet(ws, questions, q_type)
    
    def _create_all_questions_sheet(self, wb: Workbook, bank: QuestionBank):
        """Create single sheet with all questions"""
        ws = wb.create_sheet(title="All Questions")
        self._populate_sheet(ws, bank.questions)
    
    def _populate_sheet(
        self, 
        ws: Worksheet, 
        questions: List[Question],
        q_type: Optional[str] = None
    ):
        """Populate worksheet with questions"""
        headers = [col[0] for col in self.COLUMNS]
        ws.append(headers)
        
        for col_idx, (_, width) in enumerate(self.COLUMNS, 1):
            ws.column_dimensions[chr(64 + col_idx)].width = width
        
        for cell in ws[1]:
            cell.fill = self.HEADER_FILL
            cell.font = self.HEADER_FONT
            cell.alignment = Alignment(horizontal='center', vertical='center')
            cell.border = self.BORDER
        
        for question in questions:
            mapping_status = getattr(question, 'mapping_status', 'OK') or 'OK'
            row = [
                question.id,
                question.question_number,
                question.question_type.value,
                question.question_text,
                question.options.get("A", "") if question.options else "",
                question.options.get("B", "") if question.options else "",
                question.options.get("C", "") if question.options else "",
                question.options.get("D", "") if question.options else "",
                question.correct_answer or "",
                question.marks,
                question.chapter,
                question.section,
                question.subject,
                question.language,
                mapping_status
            ]
            ws.append(row)
        
        for row_idx in range(2, len(questions) + 2):
            question_idx = row_idx - 2
            if question_idx < len(questions):
                question = questions[question_idx]
                fill = self._get_type_fill(q_type or question.question_type.value)
                mapping_status = getattr(question, 'mapping_status', 'OK') or 'OK'
                
                for col_idx, cell in enumerate(ws[row_idx], 1):
                    cell.border = self.BORDER
                    cell.alignment = Alignment(vertical='top', wrap_text=True)
                    
                    if col_idx == len(self.COLUMNS):
                        status_fill = self.STATUS_FILLS.get(mapping_status)
                        if status_fill:
                            cell.fill = status_fill
                    elif fill:
                        cell.fill = fill
        
        if self.config.freeze_header:
            ws.freeze_panes = "A2"
        
        if self.config.auto_filter:
            ws.auto_filter.ref = ws.dimensions
    
    def _create_stats_sheet(self, wb: Workbook, bank: QuestionBank):
        """Create statistics summary sheet"""
        ws = wb.create_sheet(title="Statistics")
        
        stats = bank.get_stats()
        
        ws.append(["QUESTION BANK STATISTICS"])
        ws.append([])
        ws.append(["Metric", "Value"])
        ws.append(["Total Questions", stats["total"]])
        ws.append(["MCQ", stats["mcq"]])
        ws.append(["Short Answer", stats["short_answer"]])
        ws.append(["Long Answer", stats["long_answer"]])
        ws.append(["Fill in Blank", stats["fill_blank"]])
        ws.append(["True/False", stats["true_false"]])
        ws.append(["Match", stats["match"]])
        ws.append(["Unknown Type", stats["unknown"]])
        ws.append([])
        ws.append(["Subject", bank.subject or "Not specified"])
        ws.append(["Grade", bank.grade or "Not specified"])
        ws.append(["Medium", bank.medium])
        ws.append(["Source Files", ", ".join(bank.source_files) or "Not specified"])
        ws.append([])
        ws.append(["Generated", datetime.now().strftime("%Y-%m-%d %H:%M:%S")])
        
        ws["A1"].font = Font(bold=True, size=14)
        ws.column_dimensions["A"].width = 20
        ws.column_dimensions["B"].width = 40
        
        for row in ws["A3:B3"]:
            for cell in row:
                cell.fill = self.HEADER_FILL
                cell.font = self.HEADER_FONT
    
    def _create_errors_sheet(self, wb: Workbook, errors: List[str]):
        """Create error log sheet"""
        ws = wb.create_sheet(title="Processing Errors")
        
        ws.append(["#", "Error Description"])
        
        for cell in ws[1]:
            cell.fill = PatternFill(start_color="C00000", end_color="C00000", fill_type="solid")
            cell.font = Font(bold=True, color="FFFFFF")
        
        for i, error in enumerate(errors, 1):
            ws.append([i, error])
        
        ws.column_dimensions["A"].width = 8
        ws.column_dimensions["B"].width = 80
    
    def _bank_to_dataframe(self, bank: QuestionBank) -> pd.DataFrame:
        """Convert question bank to pandas DataFrame"""
        data = []
        
        for q in bank.questions:
            data.append({
                "ID": q.id,
                "Q.No": q.question_number,
                "Type": q.question_type.value,
                "Question": q.question_text,
                "Option A": q.options.get("A", "") if q.options else "",
                "Option B": q.options.get("B", "") if q.options else "",
                "Option C": q.options.get("C", "") if q.options else "",
                "Option D": q.options.get("D", "") if q.options else "",
                "Answer": q.correct_answer or "",
                "Marks": q.marks,
                "Chapter": q.chapter,
                "Section": q.section,
                "Subject": q.subject,
                "Language": q.language,
                "Status": getattr(q, 'mapping_status', 'OK') or 'OK'
            })
        
        return pd.DataFrame(data)
    
    def _get_sheet_name(self, q_type: str) -> str:
        """Get display-friendly sheet name for question type"""
        names = {
            "MCQ": "MCQ",
            "SHORT_ANSWER": "Short Answer (1-2 marks)",
            "LONG_ANSWER": "Long Answer (3-5 marks)",
            "FILL_BLANK": "Fill in the Blanks",
            "TRUE_FALSE": "True or False",
            "MATCH": "Match the Following",
            "UNKNOWN": "Other Questions"
        }
        return names.get(q_type, q_type)[:31]
    
    def _get_type_fill(self, q_type: Optional[str]) -> Optional[PatternFill]:
        """Get background fill color for question type"""
        fills = {
            "MCQ": self.MCQ_FILL,
            "SHORT_ANSWER": self.SHORT_FILL,
            "LONG_ANSWER": self.LONG_FILL
        }
        return fills.get(q_type)


class ReportGenerator:
    """Generates processing reports"""
    
    @staticmethod
    def generate_summary(
        bank: QuestionBank,
        processing_time: float,
        errors: List[str],
        warnings: List[str]
    ) -> Dict:
        """Generate processing summary report"""
        stats = bank.get_stats()
        
        return {
            "summary": {
                "total_questions": stats["total"],
                "processing_time_seconds": round(processing_time, 2),
                "error_count": len(errors),
                "warning_count": len(warnings)
            },
            "by_type": {
                "mcq": stats["mcq"],
                "short_answer": stats["short_answer"],
                "long_answer": stats["long_answer"],
                "fill_blank": stats["fill_blank"],
                "true_false": stats["true_false"],
                "match": stats["match"],
                "unknown": stats["unknown"]
            },
            "metadata": {
                "subject": bank.subject,
                "grade": bank.grade,
                "medium": bank.medium,
                "source_files": bank.source_files
            },
            "errors": errors,
            "warnings": warnings
        }
