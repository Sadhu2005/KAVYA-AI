# KAVYA-AI 🎓

**Kannada Academic PDF Structuring AI Engine**

A production-grade pipeline for converting Kannada educational PDFs into structured Excel question banks with LLM-powered text correction and validation.

## Features

- **Multi-mode PDF Extraction**: Digital PDF text extraction + OCR for scanned documents
- **Kannada Text Normalization**: Unicode fixes, encoding corrections, noise removal
- **LLM-Powered Processing**: Anthropic Claude for text correction and question structuring
- **Smart Question Detection**: MCQ, Short Answer, Long Answer, Fill-in-blanks, True/False, Match
- **Duplicate Detection**: Fuzzy matching to remove near-duplicate questions
- **Professional Excel Export**: Color-coded sheets by question type with statistics
- **Multi-language Support**: Kannada + English medium documents
- **Robust Error Handling**: 4-layer validation with detailed error logging

## Architecture

```
PDF Input
    ↓
┌─────────────────────────────────────┐
│  1. EXTRACTION                       │
│  - PyMuPDF (digital PDF)            │
│  - Tesseract OCR (scanned PDF)      │
└─────────────────────────────────────┘
    ↓
┌─────────────────────────────────────┐
│  2. NORMALIZATION                    │
│  - Unicode NFC normalization        │
│  - Kannada character fixes          │
│  - Whitespace cleanup               │
│  - Noise removal                    │
└─────────────────────────────────────┘
    ↓
┌─────────────────────────────────────┐
│  3. CHUNKING                         │
│  - Split by paragraphs/chapters     │
│  - 800-1500 tokens per chunk        │
└─────────────────────────────────────┘
    ↓
┌─────────────────────────────────────┐
│  4. LLM PROCESSING                   │
│  - Text correction                  │
│  - Question extraction              │
│  - JSON structuring                 │
└─────────────────────────────────────┘
    ↓
┌─────────────────────────────────────┐
│  5. VALIDATION                       │
│  - JSON structure validation        │
│  - Question completeness check      │
│  - Kannada content verification     │
│  - Duplicate detection              │
└─────────────────────────────────────┘
    ↓
┌─────────────────────────────────────┐
│  6. EXPORT                           │
│  - Structured Excel output          │
│  - Separate sheets by type          │
│  - Statistics summary               │
│  - Error log                        │
└─────────────────────────────────────┘
```

## Installation

### Prerequisites

1. **Python 3.9+**
2. **Tesseract OCR** (for scanned PDFs):
   ```bash
   # Windows (using chocolatey)
   choco install tesseract
   
   # Ubuntu/Debian
   sudo apt install tesseract-ocr tesseract-ocr-kan
   
   # macOS
   brew install tesseract tesseract-lang
   ```

### Quick Setup (Windows)

**Option 1: Using setup script**
```cmd
# Run in Command Prompt (not PowerShell)
setup.bat
```

**Option 2: Using PowerShell**
```powershell
.\setup.ps1
```

**Option 3: Manual Setup**
```cmd
# Step 1: Create virtual environment
python -m venv .venv

# Step 2: Activate (Command Prompt)
.venv\Scripts\activate.bat

# Step 2: Activate (PowerShell)
.\.venv\Scripts\Activate.ps1

# Step 3: Install dependencies
pip install -r requirements.txt

# Step 4: Create directories
mkdir output logs temp data

# Step 5: Configure API key
copy .env.example .env
# Edit .env and add your ANTHROPIC_API_KEY
```

### Verify Installation

```cmd
# Check Python in venv
python --version

# Check key packages
pip list | findstr "PyMuPDF anthropic pandas"
```

## Usage

### Command Line

```bash
# Basic usage
python main.py input.pdf

# With metadata
python main.py input.pdf --subject "Science" --grade "10" --chapter "1"

# Force OCR for scanned PDF
python main.py scanned_document.pdf --force-ocr

# Skip LLM (regex-only extraction)
python main.py input.pdf --skip-llm

# Custom output filename
python main.py input.pdf --output my_questions.xlsx
```

### Python API

```python
from config import PipelineConfig, ProcessingOptions
from main import KAVYAPipeline

# Configure pipeline
config = PipelineConfig(
    anthropic_api_key="your-api-key",
    output_dir="my_output"
)

# Create processing options
options = ProcessingOptions(
    input_file="textbook.pdf",
    subject="Science",
    grade="10",
    chapter="Cell Biology"
)

# Run pipeline
pipeline = KAVYAPipeline(config)
output_path = pipeline.process(options)

print(f"Output saved to: {output_path}")
```

### Batch Processing

```python
from pathlib import Path

pdf_files = Path("textbooks").glob("*.pdf")

for pdf_file in pdf_files:
    options = ProcessingOptions(
        input_file=str(pdf_file),
        subject="Science"
    )
    pipeline.process(options)
```

## Project Structure

```
KAVYA-AI/
│
├── extractor/
│   ├── __init__.py
│   ├── pdf_extractor.py      # Digital PDF extraction
│   └── ocr_extractor.py      # OCR for scanned PDFs
│
├── cleaner/
│   ├── __init__.py
│   └── kannada_normalizer.py # Text normalization
│
├── llm/
│   ├── __init__.py
│   └── anthropic_client.py   # LLM integration
│
├── processor/
│   ├── __init__.py
│   ├── question_parser.py    # Question extraction
│   └── validators.py         # Validation logic
│
├── exporter/
│   ├── __init__.py
│   └── excel_writer.py       # Excel export
│
├── logs/                     # Processing logs
├── output/                   # Generated Excel files
├── temp/                     # Intermediate files
│
├── config.py                 # Configuration
├── main.py                   # Pipeline orchestrator
├── requirements.txt
├── .env.example
└── README.md
```

## Output Format

### Excel Structure

The output Excel file contains:

| Sheet | Description |
|-------|-------------|
| MCQ | Multiple choice questions with options A-D |
| Short Answer (1-2 marks) | Brief answer questions |
| Long Answer (3-5 marks) | Detailed answer questions |
| Fill in the Blanks | Fill-type questions |
| True or False | Boolean questions |
| Match the Following | Matching questions |
| Statistics | Summary of extracted questions |
| Processing Errors | Any errors encountered |

### Question Fields

| Field | Description |
|-------|-------------|
| ID | Unique question identifier |
| Q.No | Original question number |
| Type | Question type |
| Question | Question text (Kannada) |
| Option A-D | MCQ options |
| Answer | Correct answer (if available) |
| Marks | Question marks |
| Chapter | Source chapter |
| Subject | Subject name |
| Language | Content language |

## Configuration Options

| Parameter | Default | Description |
|-----------|---------|-------------|
| `llm_model` | claude-sonnet-4-20250514 | Anthropic model to use |
| `chunk_size_tokens` | 1000 | Tokens per LLM chunk |
| `min_kannada_ratio` | 0.3 | Minimum Kannada content ratio |
| `duplicate_threshold` | 85 | Fuzzy match threshold (0-100) |
| `ocr_dpi` | 300 | OCR resolution |

## Error Handling

The pipeline implements 4-layer validation:

1. **Extraction Validation**: Checks for empty pages, broken characters
2. **JSON Validation**: Validates LLM response structure
3. **Question Validation**: Verifies question completeness
4. **Duplicate Detection**: Removes near-duplicate questions

## Troubleshooting

### Common Issues

**"ANTHROPIC_API_KEY is not set"**
```bash
# Set in .env file or environment
export ANTHROPIC_API_KEY=your-key-here
```

**"OCR failed - Kannada language not found"**
```bash
# Install Kannada language pack
# Ubuntu
sudo apt install tesseract-ocr-kan

# Verify installation
tesseract --list-langs | grep kan
```

**"Low quality score"**
- The PDF may have encoding issues
- Try `--force-ocr` flag
- Check if PDF is image-based

## Future Enhancements

- [ ] Web dashboard for review/approval
- [ ] Async batch processing
- [ ] Answer key extraction
- [ ] Multi-PDF chapter merging
- [ ] Translation support (Kannada ↔ English)
- [ ] Database storage option
- [ ] API server mode

## License

MIT License - See LICENSE file

## Contributing

1. Fork the repository
2. Create feature branch (`git checkout -b feature/amazing-feature`)
3. Commit changes (`git commit -m 'Add amazing feature'`)
4. Push to branch (`git push origin feature/amazing-feature`)
5. Open Pull Request

## Acknowledgments

- Karnataka State Education Board for educational content structure
- Anthropic for Claude API
- Tesseract OCR team

---

**Built with ❤️ for Kannada Education**
