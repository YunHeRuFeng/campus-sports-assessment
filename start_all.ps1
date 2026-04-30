$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$api = Join-Path $root "apps\api"
$web = Join-Path $root "apps\web"
$python = Join-Path $api ".venv\Scripts\python.exe"

if (-not (Test-Path $python)) {
    Set-Location $api
    py -3.12 -m venv .venv
    & $python -m pip install -r requirements.txt
}

if (-not (Test-Path (Join-Path $web "node_modules"))) {
    Set-Location $web
    npm install
}

$env:VITE_API_BASE_URL = "http://127.0.0.1:8001/api/v1"
Start-Process -FilePath $python -ArgumentList @("-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8001") -WorkingDirectory $api -WindowStyle Hidden
Start-Process -FilePath "npm" -ArgumentList @("run", "dev", "--", "--port", "5174") -WorkingDirectory $web -WindowStyle Hidden

Write-Host "Backend:  http://127.0.0.1:8001/api/v1/health"
Write-Host "Frontend: http://127.0.0.1:5174"
