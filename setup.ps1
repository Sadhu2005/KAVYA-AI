# KAVYA-AI Setup Script for Windows PowerShell
# Run with: .\setup.ps1

Write-Host "============================================" -ForegroundColor Cyan
Write-Host "   KAVYA-AI Setup Script for Windows" -ForegroundColor Cyan
Write-Host "============================================" -ForegroundColor Cyan
Write-Host ""

# Check Python
try {
    $pythonVersion = python --version 2>&1
    Write-Host "[OK] $pythonVersion" -ForegroundColor Green
} catch {
    Write-Host "[ERROR] Python is not installed or not in PATH" -ForegroundColor Red
    Write-Host "Please install Python 3.9+ from https://python.org" -ForegroundColor Yellow
    exit 1
}

# Create virtual environment
Write-Host ""
Write-Host "[1/5] Creating virtual environment..." -ForegroundColor Yellow
if (Test-Path ".venv") {
    Write-Host "Virtual environment already exists. Skipping..." -ForegroundColor Gray
} else {
    python -m venv .venv
    if ($LASTEXITCODE -ne 0) {
        Write-Host "[ERROR] Failed to create virtual environment" -ForegroundColor Red
        exit 1
    }
    Write-Host "[OK] Virtual environment created" -ForegroundColor Green
}

# Activate virtual environment
Write-Host ""
Write-Host "[2/5] Activating virtual environment..." -ForegroundColor Yellow
& .\.venv\Scripts\Activate.ps1

# Upgrade pip
Write-Host ""
Write-Host "[3/5] Upgrading pip..." -ForegroundColor Yellow
python -m pip install --upgrade pip

# Install dependencies
Write-Host ""
Write-Host "[4/5] Installing dependencies..." -ForegroundColor Yellow
pip install -r requirements.txt

if ($LASTEXITCODE -ne 0) {
    Write-Host "[WARNING] Some dependencies failed. Installing core packages..." -ForegroundColor Yellow
    pip install PyMuPDF pandas openpyxl anthropic fuzzywuzzy python-Levenshtein pillow
}

# Create directories
Write-Host ""
Write-Host "[5/5] Creating required directories..." -ForegroundColor Yellow
$dirs = @("output", "logs", "temp", "data")
foreach ($dir in $dirs) {
    if (!(Test-Path $dir)) {
        New-Item -ItemType Directory -Path $dir | Out-Null
        Write-Host "  Created: $dir" -ForegroundColor Gray
    }
}

# Create .env from example if not exists
if (!(Test-Path ".env") -and (Test-Path ".env.example")) {
    Copy-Item ".env.example" ".env"
    Write-Host "  Created: .env (please add your API key)" -ForegroundColor Yellow
}

Write-Host ""
Write-Host "============================================" -ForegroundColor Green
Write-Host "   Setup Complete!" -ForegroundColor Green
Write-Host "============================================" -ForegroundColor Green
Write-Host ""
Write-Host "Next steps:" -ForegroundColor Cyan
Write-Host "1. Edit .env and add your ANTHROPIC_API_KEY" -ForegroundColor White
Write-Host "2. Activate venv: " -NoNewline -ForegroundColor White
Write-Host ".\.venv\Scripts\Activate.ps1" -ForegroundColor Yellow
Write-Host "3. Run pipeline: " -NoNewline -ForegroundColor White
Write-Host "python main.py your_file.pdf" -ForegroundColor Yellow
Write-Host ""
Write-Host "For OCR support (scanned PDFs), install Tesseract:" -ForegroundColor Cyan
Write-Host "  choco install tesseract" -ForegroundColor Gray
Write-Host "  or download from: https://github.com/UB-Mannheim/tesseract/wiki" -ForegroundColor Gray
Write-Host ""
