"""
Configuration settings for KAVYA-AI Pipeline
"""

import os
from dataclasses import dataclass, field
from typing import Optional, List
from pathlib import Path


@dataclass
class PipelineConfig:
    """Main configuration for the PDF processing pipeline"""
    
    anthropic_api_key: str = field(default_factory=lambda: os.getenv("ANTHROPIC_API_KEY", ""))
    
    llm_model: str = "claude-sonnet-4-20250514"
    llm_max_tokens: int = 4096
    llm_temperature: float = 0.1
    llm_max_retries: int = 3
    
    chunk_size_tokens: int = 1000
    chunk_overlap: int = 100
    
    default_language: str = "kannada+english"
    ocr_dpi: int = 300
    min_kannada_ratio: float = 0.3
    
    output_dir: str = "output"
    logs_dir: str = "logs"
    temp_dir: str = "temp"
    
    export_separate_by_type: bool = True
    export_include_stats: bool = True
    
    duplicate_threshold: int = 85
    
    enable_two_pass_validation: bool = True
    
    @classmethod
    def from_env(cls) -> "PipelineConfig":
        """Create config from environment variables"""
        return cls(
            anthropic_api_key=os.getenv("ANTHROPIC_API_KEY", ""),
            llm_model=os.getenv("KAVYA_LLM_MODEL", "claude-sonnet-4-20250514"),
            output_dir=os.getenv("KAVYA_OUTPUT_DIR", "output"),
            logs_dir=os.getenv("KAVYA_LOGS_DIR", "logs"),
        )
    
    def validate(self) -> List[str]:
        """Validate configuration and return list of errors"""
        errors = []
        
        if not self.anthropic_api_key:
            errors.append("ANTHROPIC_API_KEY is not set")
        
        if self.chunk_size_tokens < 100:
            errors.append("chunk_size_tokens must be at least 100")
        
        if not 0 <= self.min_kannada_ratio <= 1:
            errors.append("min_kannada_ratio must be between 0 and 1")
        
        return errors
    
    def ensure_directories(self):
        """Create required directories if they don't exist"""
        for dir_path in [self.output_dir, self.logs_dir, self.temp_dir]:
            Path(dir_path).mkdir(parents=True, exist_ok=True)


@dataclass
class ProcessingOptions:
    """Options for a single processing run"""
    
    input_file: str
    subject: str = ""
    grade: str = ""
    chapter: str = ""
    
    force_ocr: bool = False
    skip_llm: bool = False
    output_format: str = "xlsx"
    
    custom_output_name: Optional[str] = None
    
    enable_validation: bool = False
    check_factual: bool = False
    store_in_db: bool = False
    
    def get_output_filename(self) -> str:
        """Generate output filename"""
        if self.custom_output_name:
            return self.custom_output_name
        
        input_path = Path(self.input_file)
        base_name = input_path.stem
        
        return f"{base_name}_processed.{self.output_format}"
