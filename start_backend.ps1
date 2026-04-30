$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$api = Join-Path $root "apps\api"
$python = Join-Path $api ".venv\Scripts\python.exe"

if (-not (Test-Path $python)) {
    Set-Location $api
    py -3.12 -m venv .venv
    & $python -m pip install -r requirements.txt
}

Set-Location $api
& $python -m uvicorn app.main:app --host 127.0.0.1 --port 8001
