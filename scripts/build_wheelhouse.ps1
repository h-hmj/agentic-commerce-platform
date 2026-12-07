param(
    [string]$Output = "wheelhouse",
    [string]$Python = "python"
)

$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $ProjectRoot

if (-not (Test-Path $Output)) {
    New-Item -ItemType Directory -Path $Output | Out-Null
}
$OutputPath = (Resolve-Path $Output).Path

Write-Host "Preparing an offline wheelhouse for this platform..."
Write-Host "Project: $ProjectRoot"
Write-Host "Output:  $OutputPath"
Write-Host "Python:  $Python"

# Build tools must be in the wheelhouse because the offline target uses
# --no-build-isolation. The project extras supply runtime and dev packages.
& $Python -m pip download `
    --no-build-isolation `
    --dest $OutputPath `
    "pip" `
    "setuptools>=68" `
    "wheel>=0.42" `
    ".[dev]"

Write-Host ""
Write-Host "Wheelhouse ready. Copy it together with the project to the offline machine."
Write-Host "Expected target platform and Python version must match this machine."
Write-Host "Offline install:"
Write-Host "  py -3.12 -m venv .venv"
Write-Host "  .\.venv\Scripts\python.exe -m pip install --no-index --find-links .\wheelhouse setuptools wheel"
Write-Host "  .\.venv\Scripts\python.exe -m pip install --no-index --find-links .\wheelhouse --no-build-isolation -e `".[dev]`""
