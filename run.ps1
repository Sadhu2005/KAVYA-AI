# Quick run script for KAVYA-AI
# Usage: .\run.ps1 <pdf_file> [options]
# Example: .\run.ps1 textbook.pdf --subject "Science" --grade "10"

param(
    [Parameter(Position=0)]
    [string]$PdfFile,
    
    [Parameter(ValueFromRemainingArguments=$true)]
    [string[]]$ExtraArgs
)

if (-not $PdfFile) {
    Write-Host "Usage: .\run.ps1 <pdf_file> [options]" -ForegroundColor Yellow
    Write-Host ""
    Write-Host "Examples:" -ForegroundColor Cyan
    Write-Host '  .\run.ps1 textbook.pdf'
    Write-Host '  .\run.ps1 textbook.pdf --subject "Science" --grade "10"'
    Write-Host '  .\run.ps1 textbook.pdf --validate --store-db'
    Write-Host '  .\run.ps1 textbook.pdf --skip-llm'
    Write-Host ""
    exit 1
}

# Activate virtual environment
& .\.venv\Scripts\Activate.ps1

# Run pipeline
$allArgs = @($PdfFile) + $ExtraArgs
python main.py @allArgs
