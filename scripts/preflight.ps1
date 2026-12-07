param(
    [string]$ProjectRoot = ""
)

$ErrorActionPreference = "Stop"
if ($ProjectRoot -eq "") {
    $ProjectRoot = Split-Path -Parent $PSScriptRoot
}
Set-Location $ProjectRoot

$VenvPython = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $VenvPython)) {
    Write-Host "FAIL: .venv is missing."
    Write-Host "Run: py -3.12 -m venv .venv"
    exit 2
}

Write-Host "Python: $(& $VenvPython --version)"
Write-Host "Interpreter: $VenvPython"
Write-Host ""

$missing = @()
$checks = @(
    @{ Import = "setuptools"; Label = "setuptools" },
    @{ Import = "wheel"; Label = "wheel" },
    @{ Import = "pydantic"; Label = "pydantic" },
    @{ Import = "pytest"; Label = "pytest" },
    @{ Import = "pytest_asyncio"; Label = "pytest-asyncio" },
    @{ Import = "ruff"; Label = "ruff" },
    @{ Import = "mcp"; Label = "mcp" }
)
foreach ($check in $checks) {
    & $VenvPython -c "import $($check.Import)" 2>$null
    if ($LASTEXITCODE -ne 0) {
        $missing += $check.Label
        Write-Host "MISSING: $($check.Label)"
    }
    else {
        Write-Host "OK:      $($check.Label)"
    }
}

Write-Host ""
if ($missing.Count -gt 0) {
    Write-Host "Environment is incomplete: $($missing -join ', ')"
    Write-Host "Do not copy a .venv from another machine."
    Write-Host "Online bootstrap:"
    Write-Host "  .\.venv\Scripts\python.exe -m pip install --upgrade pip setuptools wheel"
    Write-Host "  .\.venv\Scripts\python.exe -m pip install --no-build-isolation -e `".[dev]`""
    Write-Host "Offline bootstrap requires a wheelhouse; see docs/development-setup.md."
    exit 1
}

Write-Host "PASS: development environment has all required imports."
exit 0
