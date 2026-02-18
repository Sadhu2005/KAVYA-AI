@echo off
:: Quick run script for KAVYA-AI
:: Usage: run.bat <pdf_file> [options]
:: Example: run.bat textbook.pdf --subject "Science" --grade "10"

if "%1"=="" (
    echo Usage: run.bat ^<pdf_file^> [options]
    echo.
    echo Examples:
    echo   run.bat textbook.pdf
    echo   run.bat textbook.pdf --subject "Science" --grade "10"
    echo   run.bat textbook.pdf --validate --store-db
    echo   run.bat textbook.pdf --skip-llm
    echo.
    pause
    exit /b 1
)

:: Activate virtual environment and run
call .venv\Scripts\activate.bat
python main.py %*
