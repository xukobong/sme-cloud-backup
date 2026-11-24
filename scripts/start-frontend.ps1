$ErrorActionPreference='Stop'
$Root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
Set-Location (Join-Path $Root 'frontend')
npm run dev
