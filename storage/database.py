"""
SQLite Database Storage
Stores questions for future querying, quiz generation, and analytics
"""

import sqlite3
import json
from pathlib import Path
from typing import List, Dict, Optional, Tuple
from dataclasses import dataclass
from datetime import datetime
import logging

import sys
sys.path.append(str(Path(__file__).parent.parent))
from processor.question_parser import Question, QuestionBank, QuestionType

logger = logging.getLogger(__name__)


@dataclass
class DatabaseConfig:
    """Database configuration"""
    db_path: str = "data/kavya_questions.db"
    create_if_missing: bool = True


class QuestionDatabase:
    """
    SQLite database for storing and querying questions.
    
    Features:
    - Store questions with full metadata
    - Query by subject, chapter, type, marks
    - Generate random quiz sets
    - Track extraction sources
    - Analytics and statistics
    """
    
    SCHEMA = """
    CREATE TABLE IF NOT EXISTS subjects (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT UNIQUE NOT NULL,
        medium TEXT DEFAULT 'kannada',
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );
    
    CREATE TABLE IF NOT EXISTS chapters (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        subject_id INTEGER NOT NULL,
        chapter_number TEXT,
        chapter_name TEXT,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (subject_id) REFERENCES subjects(id)
    );
    
    CREATE TABLE IF NOT EXISTS questions (
        id TEXT PRIMARY KEY,
        subject_id INTEGER,
        chapter_id INTEGER,
        question_number TEXT,
        question_type TEXT NOT NULL,
        question_text TEXT NOT NULL,
        option_a TEXT,
        option_b TEXT,
        option_c TEXT,
        option_d TEXT,
        correct_answer TEXT,
        marks INTEGER DEFAULT 1,
        section TEXT,
        language TEXT DEFAULT 'kannada',
        mapping_status TEXT,
        validation_status TEXT,
        source_file TEXT,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (subject_id) REFERENCES subjects(id),
        FOREIGN KEY (chapter_id) REFERENCES chapters(id)
    );
    
    CREATE TABLE IF NOT EXISTS extraction_logs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        source_file TEXT NOT NULL,
        subject TEXT,
        total_questions INTEGER,
        successful_mappings INTEGER,
        errors TEXT,
        warnings TEXT,
        processing_time_seconds REAL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );
    
    CREATE INDEX IF NOT EXISTS idx_questions_subject ON questions(subject_id);
    CREATE INDEX IF NOT EXISTS idx_questions_chapter ON questions(chapter_id);
    CREATE INDEX IF NOT EXISTS idx_questions_type ON questions(question_type);
    CREATE INDEX IF NOT EXISTS idx_questions_marks ON questions(marks);
    """
    
    def __init__(self, config: Optional[DatabaseConfig] = None):
        self.config = config or DatabaseConfig()
        self.logger = logging.getLogger(self.__class__.__name__)
        
        db_path = Path(self.config.db_path)
        db_path.parent.mkdir(parents=True, exist_ok=True)
        
        self.conn = sqlite3.connect(str(db_path))
        self.conn.row_factory = sqlite3.Row
        
        if self.config.create_if_missing:
            self._initialize_schema()
    
    def _initialize_schema(self):
        """Create database schema"""
        self.conn.executescript(self.SCHEMA)
        self.conn.commit()
        self.logger.info("Database schema initialized")
    
    def store_question_bank(
        self, 
        bank: QuestionBank,
        source_file: str = ""
    ) -> Tuple[int, int]:
        """
        Store entire question bank in database.
        
        Args:
            bank: QuestionBank to store
            source_file: Source PDF filename
            
        Returns:
            (questions_stored, questions_failed)
        """
        stored = 0
        failed = 0
        
        subject_id = self._get_or_create_subject(bank.subject, bank.medium)
        
        for question in bank.questions:
            try:
                chapter_id = None
                if question.chapter:
                    chapter_id = self._get_or_create_chapter(
                        subject_id, 
                        question.chapter,
                        question.chapter
                    )
                
                self._insert_question(question, subject_id, chapter_id, source_file)
                stored += 1
                
            except Exception as e:
                self.logger.error(f"Failed to store question {question.id}: {e}")
                failed += 1
        
        self.conn.commit()
        self.logger.info(f"Stored {stored} questions, {failed} failed")
        
        return stored, failed
    
    def _get_or_create_subject(self, name: str, medium: str = "kannada") -> int:
        """Get existing subject ID or create new one"""
        if not name:
            name = "Unknown"
        
        cursor = self.conn.execute(
            "SELECT id FROM subjects WHERE name = ?",
            (name,)
        )
        row = cursor.fetchone()
        
        if row:
            return row["id"]
        
        cursor = self.conn.execute(
            "INSERT INTO subjects (name, medium) VALUES (?, ?)",
            (name, medium)
        )
        return cursor.lastrowid
    
    def _get_or_create_chapter(
        self, 
        subject_id: int, 
        chapter_number: str,
        chapter_name: str = ""
    ) -> int:
        """Get existing chapter ID or create new one"""
        cursor = self.conn.execute(
            "SELECT id FROM chapters WHERE subject_id = ? AND chapter_number = ?",
            (subject_id, chapter_number)
        )
        row = cursor.fetchone()
        
        if row:
            return row["id"]
        
        cursor = self.conn.execute(
            "INSERT INTO chapters (subject_id, chapter_number, chapter_name) VALUES (?, ?, ?)",
            (subject_id, chapter_number, chapter_name)
        )
        return cursor.lastrowid
    
    def _insert_question(
        self, 
        question: Question,
        subject_id: Optional[int],
        chapter_id: Optional[int],
        source_file: str
    ):
        """Insert single question into database"""
        self.conn.execute("""
            INSERT OR REPLACE INTO questions 
            (id, subject_id, chapter_id, question_number, question_type, 
             question_text, option_a, option_b, option_c, option_d,
             correct_answer, marks, section, language, mapping_status,
             source_file, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            question.id,
            subject_id,
            chapter_id,
            question.question_number,
            question.question_type.value,
            question.question_text,
            question.options.get("A") if question.options else None,
            question.options.get("B") if question.options else None,
            question.options.get("C") if question.options else None,
            question.options.get("D") if question.options else None,
            question.correct_answer,
            question.marks,
            question.section,
            question.language,
            getattr(question, 'mapping_status', None),
            source_file,
            datetime.now().isoformat()
        ))
    
    def log_extraction(
        self,
        source_file: str,
        subject: str,
        total_questions: int,
        successful_mappings: int,
        errors: List[str],
        warnings: List[str],
        processing_time: float
    ):
        """Log extraction run for analytics"""
        self.conn.execute("""
            INSERT INTO extraction_logs 
            (source_file, subject, total_questions, successful_mappings,
             errors, warnings, processing_time_seconds)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (
            source_file,
            subject,
            total_questions,
            successful_mappings,
            json.dumps(errors),
            json.dumps(warnings),
            processing_time
        ))
        self.conn.commit()
    
    def get_questions(
        self,
        subject: Optional[str] = None,
        chapter: Optional[str] = None,
        question_type: Optional[str] = None,
        marks: Optional[int] = None,
        limit: int = 100,
        offset: int = 0
    ) -> List[Dict]:
        """
        Query questions with filters.
        
        Args:
            subject: Filter by subject name
            chapter: Filter by chapter number
            question_type: Filter by type (MCQ, SHORT_ANSWER, etc.)
            marks: Filter by marks
            limit: Maximum results
            offset: Pagination offset
            
        Returns:
            List of question dictionaries
        """
        query = """
            SELECT q.*, s.name as subject_name, c.chapter_name
            FROM questions q
            LEFT JOIN subjects s ON q.subject_id = s.id
            LEFT JOIN chapters c ON q.chapter_id = c.id
            WHERE 1=1
        """
        params = []
        
        if subject:
            query += " AND s.name = ?"
            params.append(subject)
        
        if chapter:
            query += " AND c.chapter_number = ?"
            params.append(chapter)
        
        if question_type:
            query += " AND q.question_type = ?"
            params.append(question_type)
        
        if marks:
            query += " AND q.marks = ?"
            params.append(marks)
        
        query += " ORDER BY q.created_at DESC LIMIT ? OFFSET ?"
        params.extend([limit, offset])
        
        cursor = self.conn.execute(query, params)
        return [dict(row) for row in cursor.fetchall()]
    
    def get_random_quiz(
        self,
        subject: str,
        question_count: int = 10,
        question_type: str = "MCQ",
        chapter: Optional[str] = None
    ) -> List[Dict]:
        """
        Generate random quiz from stored questions.
        
        Args:
            subject: Subject to quiz on
            question_count: Number of questions
            question_type: Type of questions
            chapter: Optional chapter filter
            
        Returns:
            List of random questions
        """
        query = """
            SELECT q.*, s.name as subject_name
            FROM questions q
            JOIN subjects s ON q.subject_id = s.id
            WHERE s.name = ? AND q.question_type = ?
            AND q.correct_answer IS NOT NULL
        """
        params = [subject, question_type]
        
        if chapter:
            query += " AND q.chapter_id IN (SELECT id FROM chapters WHERE chapter_number = ?)"
            params.append(chapter)
        
        query += " ORDER BY RANDOM() LIMIT ?"
        params.append(question_count)
        
        cursor = self.conn.execute(query, params)
        return [dict(row) for row in cursor.fetchall()]
    
    def get_statistics(self) -> Dict:
        """Get database statistics"""
        stats = {}
        
        cursor = self.conn.execute("SELECT COUNT(*) as count FROM questions")
        stats["total_questions"] = cursor.fetchone()["count"]
        
        cursor = self.conn.execute("SELECT COUNT(*) as count FROM subjects")
        stats["total_subjects"] = cursor.fetchone()["count"]
        
        cursor = self.conn.execute("SELECT COUNT(*) as count FROM chapters")
        stats["total_chapters"] = cursor.fetchone()["count"]
        
        cursor = self.conn.execute("""
            SELECT question_type, COUNT(*) as count 
            FROM questions 
            GROUP BY question_type
        """)
        stats["by_type"] = {row["question_type"]: row["count"] for row in cursor.fetchall()}
        
        cursor = self.conn.execute("""
            SELECT s.name, COUNT(q.id) as count 
            FROM questions q
            JOIN subjects s ON q.subject_id = s.id
            GROUP BY s.name
        """)
        stats["by_subject"] = {row["name"]: row["count"] for row in cursor.fetchall()}
        
        cursor = self.conn.execute("""
            SELECT COUNT(*) as count FROM questions 
            WHERE correct_answer IS NOT NULL
        """)
        stats["with_answers"] = cursor.fetchone()["count"]
        
        cursor = self.conn.execute("""
            SELECT COUNT(*) as count FROM questions 
            WHERE mapping_status = 'OK'
        """)
        stats["validated"] = cursor.fetchone()["count"]
        
        return stats
    
    def get_subjects(self) -> List[Dict]:
        """Get all subjects"""
        cursor = self.conn.execute("""
            SELECT s.*, COUNT(q.id) as question_count
            FROM subjects s
            LEFT JOIN questions q ON s.id = q.subject_id
            GROUP BY s.id
        """)
        return [dict(row) for row in cursor.fetchall()]
    
    def get_chapters(self, subject: str) -> List[Dict]:
        """Get chapters for a subject"""
        cursor = self.conn.execute("""
            SELECT c.*, COUNT(q.id) as question_count
            FROM chapters c
            JOIN subjects s ON c.subject_id = s.id
            LEFT JOIN questions q ON c.id = q.chapter_id
            WHERE s.name = ?
            GROUP BY c.id
            ORDER BY c.chapter_number
        """, (subject,))
        return [dict(row) for row in cursor.fetchall()]
    
    def export_to_json(self, output_path: str, subject: Optional[str] = None):
        """Export questions to JSON file"""
        questions = self.get_questions(subject=subject, limit=10000)
        
        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(questions, f, ensure_ascii=False, indent=2)
        
        self.logger.info(f"Exported {len(questions)} questions to {output_path}")
    
    def search_questions(self, query: str, limit: int = 50) -> List[Dict]:
        """Full-text search in questions"""
        cursor = self.conn.execute("""
            SELECT q.*, s.name as subject_name
            FROM questions q
            LEFT JOIN subjects s ON q.subject_id = s.id
            WHERE q.question_text LIKE ?
            LIMIT ?
        """, (f"%{query}%", limit))
        return [dict(row) for row in cursor.fetchall()]
    
    def close(self):
        """Close database connection"""
        self.conn.close()
    
    def __enter__(self):
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()
