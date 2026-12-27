$ErrorActionPreference = 'Stop'
Push-Location $PSScriptRoot
try {
    $python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
    if (-not (Test-Path $python)) { throw 'Create .venv first. See Text Guide\BUILD.txt.' }
    & $python -m unittest discover -s tests -v
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    & $python app.py --smoke-test
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    & $python -m PyInstaller --clean --noconfirm --distpath 'Best Release' ClipboardRelay.spec
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    Copy-Item -LiteralPath 'Text Guide\START HERE.txt' -Destination 'Best Release\START HERE.txt' -Force
    Write-Output 'Built Best Release\ClipboardRelay.exe'
} finally {
    Pop-Location
}
