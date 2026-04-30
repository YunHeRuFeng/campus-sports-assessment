$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$web = Join-Path $root "apps\web"

Set-Location $web
if (-not (Test-Path (Join-Path $web "node_modules"))) {
    npm install
}
$env:VITE_API_BASE_URL = "http://127.0.0.1:8001/api/v1"
npm run dev -- --port 5174
