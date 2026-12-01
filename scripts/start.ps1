# Start Recoverly as one local app: powershell -ExecutionPolicy Bypass -File .\scripts\start.ps1
# Builds the dashboard if its source changed, then serves dashboard and API at http://127.0.0.1:8000
$ErrorActionPreference = 'Stop'
$Root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$Frontend = Join-Path $Root 'frontend'
$Index = Join-Path $Frontend 'dist\index.html'

$sources = Get-ChildItem (Join-Path $Frontend 'src'), (Join-Path $Frontend 'index.html'), (Join-Path $Frontend 'package.json') -Recurse -File
$stale = -not (Test-Path $Index) -or (($sources | Measure-Object LastWriteTime -Maximum).Maximum -gt (Get-Item $Index).LastWriteTime)
if ($stale) {
    if (-not (Get-Command npm -ErrorAction SilentlyContinue)) {
        throw 'The dashboard needs building but Node.js/npm was not found. Install Node.js LTS, then run this script again.'
    }
    Write-Host 'Building the dashboard...' -ForegroundColor Cyan
    Push-Location $Frontend
    try {
        if (-not (Test-Path 'node_modules')) { npm install; if ($LASTEXITCODE) { throw 'npm install failed.' } }
        npm run build; if ($LASTEXITCODE) { throw 'Dashboard build failed.' }
    } finally { Pop-Location }
}

Write-Host 'Recoverly is starting at http://127.0.0.1:8000 (press Ctrl+C to stop).' -ForegroundColor Green
Start-Job { Start-Sleep 3; Start-Process 'http://127.0.0.1:8000' } | Out-Null
& (Join-Path $PSScriptRoot 'start-backend.ps1')
