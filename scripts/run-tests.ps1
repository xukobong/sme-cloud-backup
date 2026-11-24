$ErrorActionPreference='Stop'
$Root=(Resolve-Path (Join-Path $PSScriptRoot '..')).Path
Set-Location (Join-Path $Root 'backend')
& (Join-Path $Root '.venv\Scripts\python.exe') -m pytest -q
