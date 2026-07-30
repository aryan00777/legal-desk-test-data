param(
    [switch]$CheckOnly
)

$ErrorActionPreference = "Stop"
$projectDirectory = Split-Path -Parent $MyInvocation.MyCommand.Path
$requirementsFile = Join-Path $projectDirectory "requirements.txt"

# This computer already has a working Python runtime bundled with Codex.
$bundledPython = "C:\Users\59097\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe"
if (Test-Path -LiteralPath $bundledPython) {
    $pythonExecutable = $bundledPython
} else {
    $pythonCommand = Get-Command python -ErrorAction SilentlyContinue
    if (-not $pythonCommand) {
        throw "Python was not found. Install Python 3.11 or newer from https://www.python.org/downloads/"
    }
    $pythonExecutable = $pythonCommand.Source
}
Set-Location -LiteralPath $projectDirectory

Write-Host "Using Python: $pythonExecutable" -ForegroundColor Cyan
Write-Host "Installing dashboard packages..." -ForegroundColor Cyan
& $pythonExecutable -m pip install -r $requirementsFile
if ($LASTEXITCODE -ne 0) {
    throw "Package installation failed."
}

& $pythonExecutable -c "import streamlit, pandas, numpy, plotly, openpyxl; print('All dashboard packages are ready.')"
if ($LASTEXITCODE -ne 0) {
    throw "A required package could not be imported."
}

if ($CheckOnly) {
    Write-Host "Setup check passed." -ForegroundColor Green
    exit 0
}

Write-Host ""
Write-Host "Starting Legal Desk dashboard..." -ForegroundColor Green
Write-Host "Open http://localhost:8501 if the browser does not open automatically." -ForegroundColor Green
& $pythonExecutable -m streamlit run app.py --server.port=8501
