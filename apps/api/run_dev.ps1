$ErrorActionPreference = "Stop"

Set-Location $PSScriptRoot

$venvPython = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
if (Test-Path $venvPython) {
    & $venvPython -m uvicorn app.main:app --host 127.0.0.1 --port 8001 --reload
} elseif (Get-Command py -ErrorAction SilentlyContinue) {
    py -m uvicorn app.main:app --host 127.0.0.1 --port 8001 --reload
} else {
    python -m uvicorn app.main:app --host 127.0.0.1 --port 8001 --reload
}
