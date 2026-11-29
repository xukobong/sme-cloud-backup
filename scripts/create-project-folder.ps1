# Optional convenience script; launch from the extracted project folder.
# Usage: powershell -ExecutionPolicy Bypass -File .\scripts\create-project-folder.ps1 [-Destination C:\sme-cloud-backup]
param([string]$Destination = 'C:\sme-cloud-backup')
New-Item -ItemType Directory -Force -Path $Destination | Out-Null
$Source=(Resolve-Path (Join-Path $PSScriptRoot '..')).Path
if ($Source -ne $Destination) {
    Copy-Item -Path (Join-Path $Source '*') -Destination $Destination -Recurse -Force
}
Write-Host "Project files are now in $Destination" -ForegroundColor Green
