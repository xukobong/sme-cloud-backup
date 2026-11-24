$ErrorActionPreference='Stop'
$Root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
Set-Location (Join-Path $Root 'backend')
& (Join-Path $Root '.venv\Scripts\python.exe') -m uvicorn app.main:app --host 127.0.0.1 --port 8000
