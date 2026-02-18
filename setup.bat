@echo off
echo ============================================
echo    KAVYA-AI Setup Script for Windows
echo ============================================
echo.

:: Check if Python is installed
python --version >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Python is not installed or not in PATH
    echo Please install Python 3.9+ from https://python.org
    pause
    exit /b 1
)

echo [1/5] Creating virtual environment...
if exist .venv (
    echo Virtual environment already exists. Skipping...
) else (
    python -m venv .venv
    if errorlevel 1 (
        echo [ERROR] Failed to create virtual environment
        pause
        exit /b 1
    )
)

echo.
echo [2/5] Activating virtual environment...
call .venv\Scripts\activate.bat

echo.
echo [3/5] Upgrading pip...
python -m pip install --upgrade pip

echo.
echo [4/5] Installing dependencies...
pip install -r requirements.txt

if errorlevel 1 (
    echo [ERROR] Failed to install some dependencies
    echo Trying to install core dependencies only...
    pip install PyMuPDF pandas openpyxl anthropic fuzzywuzzy python-Levenshtein
)

echo.
echo [5/5] Creating required directories...
if not exist "output" mkdir output
if not exist "logs" mkdir logs
if not exist "temp" mkdir temp
if not exist "data" mkdir data

echo.
echo ============================================
echo    Setup Complete!
echo ============================================
echo.
echo Next steps:
echo 1. Copy .env.example to .env
echo 2. Add your ANTHROPIC_API_KEY to .env
echo 3. Run: .venv\Scripts\activate
echo 4. Run: python main.py your_file.pdf
echo.
echo For OCR support (scanned PDFs), install Tesseract:
echo   choco install tesseract
echo   or download from: https://github.com/UB-Mannheim/tesseract/wiki
echo.
pause
