# Optional convenience script; launch from the extracted project folder.
$Destination='C:\Users\saviour.ukobong\Downloads\personal_projects\sme-cloud-backup'
New-Item -ItemType Directory -Force -Path $Destination | Out-Null
$Source=(Resolve-Path (Join-Path $PSScriptRoot '..')).Path
if ($Source -ne $Destination) {
    Copy-Item -Path (Join-Path $Source '*') -Destination $Destination -Recurse -Force
}
Write-Host "Project files are now in $Destination" -ForegroundColor Green
