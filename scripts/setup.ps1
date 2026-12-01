# Run from a PowerShell window: powershell -ExecutionPolicy Bypass -File .\scripts\setup.ps1
$ErrorActionPreference = 'Stop'
$Root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
Set-Location $Root
Write-Host 'Configuring SME Backup Manager...' -ForegroundColor Cyan
if (-not (Get-Command py -ErrorAction SilentlyContinue) -and -not (Get-Command python -ErrorAction SilentlyContinue)) { throw 'Python 3.11+ is required.' }
if (-not (Test-Path '.venv')) { if (Get-Command py -ErrorAction SilentlyContinue) { py -3 -m venv .venv } else { python -m venv .venv } }
$Python = Join-Path $Root '.venv\Scripts\python.exe'
& $Python -m pip install --upgrade pip
& $Python -m pip install -r backend\requirements-dev.txt
if (-not (Test-Path 'runtime')) { New-Item -ItemType Directory -Path runtime | Out-Null }
$PasswordFile = Join-Path $Root 'runtime\restic-password.txt'
if (-not (Test-Path $PasswordFile)) {
    $bytes = New-Object byte[] 48
    $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    $rng.GetBytes($bytes)
    $rng.Dispose()
    [System.IO.File]::WriteAllText($PasswordFile, [Convert]::ToBase64String($bytes))
    Write-Host 'Created a random Restic password file. Keep a secure offline copy.' -ForegroundColor Yellow
}
if (-not (Test-Path '.env')) { Copy-Item .env.example .env }
if (-not (Get-Command restic -ErrorAction SilentlyContinue)) {
    Write-Warning 'Restic is not installed. Install it using: winget install --id restic.restic -e'
}
if (Get-Command npm -ErrorAction SilentlyContinue) {
    Push-Location frontend
    npm install
    npm run build
    Pop-Location
} else { Write-Warning 'Node.js/npm not found. Install Node.js LTS to build the dashboard.' }
Write-Host 'Setup complete. Run scripts\start.ps1, then open http://127.0.0.1:8000' -ForegroundColor Green
Write-Host '(For dashboard development with live reload, use scripts\start-backend.ps1 and scripts\start-frontend.ps1 instead.)'
