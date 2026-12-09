param(
    [string]$ProjectRoot = "",
    [switch]$SkipDemo
)

$ErrorActionPreference = "Stop"
if ($ProjectRoot -eq "") {
    $ProjectRoot = Split-Path -Parent $PSScriptRoot
}
Set-Location $ProjectRoot

$Python = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $Python)) {
    Write-Host "FAIL: .venv is missing. Run scripts/setup_dev.ps1 first."
    exit 2
}

Write-Host "=== full tests ==="
& $Python -m pytest -q
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "=== regression ==="
& $Python -m pytest tests/regression -q
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "=== ruff ==="
& $Python -m ruff check src tests migrations
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "=== evaluation ==="
& $Python -m agentic_commerce_platform.evaluation.run
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

if (-not $SkipDemo) {
    Write-Host "=== offline demo ==="
    & $Python -m agentic_commerce_platform.demo
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

    Write-Host "=== local benchmarks (not SLA) ==="
    & $Python -m agentic_commerce_platform.benchmarks.run --iterations 5 --concurrency 3
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}

Write-Host "=== acceptance commands completed ==="
