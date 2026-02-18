# KAVYA-AI Quick Start Guide

## Step 1: Open Terminal in Project Folder

Open **Command Prompt** or **PowerShell** in `E:\Project\KAVYA-AI`

## Step 2: Create Virtual Environment

```cmd
python -m venv .venv
```

## Step 3: Activate Virtual Environment

**For Command Prompt:**
```cmd
.venv\Scripts\activate.bat
```

**For PowerShell:**
```powershell
.\.venv\Scripts\Activate.ps1
```

You should see `(.venv)` at the beginning of your prompt.

## Step 4: Install Dependencies

```cmd
pip install -r requirements.txt
```

This will install:
- PyMuPDF (PDF reading)
- pytesseract (OCR)
- anthropic (Claude API)
- pandas & openpyxl (Excel)
- fuzzywuzzy (duplicate detection)

## Step 5: Create Required Folders

```cmd
mkdir output logs temp data
```

## Step 6: Configure API Key

```cmd
copy .env.example .env
```

Then open `.env` file and add your Anthropic API key:
```
ANTHROPIC_API_KEY=sk-ant-your-key-here
```

## Step 7: Test the Installation

```cmd
python -c "import fitz; import anthropic; import pandas; print('All packages installed!')"
```

---

## Running the Pipeline

### Basic Usage (with LLM)
```cmd
python main.py your_textbook.pdf --subject "Science" --grade "10"
```

### Without LLM (Free - uses regex only)
```cmd
python main.py your_textbook.pdf --skip-llm
```

### With Full Validation
```cmd
python main.py your_textbook.pdf --validate --store-db
```

---

## Quick Run Scripts

After setup, you can use:

**Command Prompt:**
```cmd
run.bat textbook.pdf --subject "Science"
```

**PowerShell:**
```powershell
.\run.ps1 textbook.pdf --subject "Science"
```

---

## Troubleshooting

### "python not found"
- Install Python from https://python.org
- Make sure to check "Add Python to PATH" during installation

### "pip install fails"
Try installing packages one by one:
```cmd
pip install PyMuPDF
pip install pandas openpyxl
pip install anthropic
pip install fuzzywuzzy python-Levenshtein
pip install pillow pytesseract
```

### "No module named fitz"
```cmd
pip install PyMuPDF
```

### OCR not working
Install Tesseract OCR:
- Download from: https://github.com/UB-Mannheim/tesseract/wiki
- Add to PATH or set `TESSERACT_PATH` in `.env`

---

## Output

After running, check:
- `output/` - Excel files with extracted questions
- `logs/` - Processing logs
- `data/` - SQLite database (if --store-db used)
