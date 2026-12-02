param(
    [string]$Wheelhouse = ""
)

$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $ProjectRoot

$VenvPython = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $VenvPython)) {
    Write-Host "Creating .venv with Python 3.12..."
    py -3.12 -m venv .venv
}

if ($Wheelhouse -ne "") {
    $WheelPath = (Resolve-Path $Wheelhouse).Path
    Write-Host "Installing bootstrap tools from local wheelhouse: $WheelPath"
    & $VenvPython -m pip install --no-index --find-links $WheelPath setuptools wheel
    Write-Host "Installing project and dev dependencies from local wheelhouse..."
    & $VenvPython -m pip install --no-index --find-links $WheelPath --no-build-isolation -e ".[dev]"
}
else {
    Write-Host "Installing bootstrap tools from the configured package source..."
    & $VenvPython -m pip install --upgrade pip setuptools wheel
    Write-Host "Installing project and dev dependencies..."
    & $VenvPython -m pip install --no-build-isolation -e ".[dev]"
}

Write-Host ""
Write-Host "Development environment ready."
Write-Host "Run tests with:"
Write-Host "  .\.venv\Scripts\python.exe -m pytest -q"
Write-Host "Run evaluation with:"
Write-Host "  .\.venv\Scripts\python.exe -m agentic_commerce_platform.evaluation.run"
