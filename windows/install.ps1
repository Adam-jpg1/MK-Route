#Requires -RunAsAdministrator
param([switch]$Remove)
$ErrorActionPreference='Stop'
$dir='C:\Program Files\MK Route Capture'
if (Get-Process MKCapture -ErrorAction SilentlyContinue) { throw "Disable capture first" }
$files='MKCapture.exe','WinDivert.dll','WinDivert64.sys'
if ($Remove) {
  foreach ($f in $files) { Remove-Item -LiteralPath (Join-Path $dir $f) }
  [IO.Directory]::Delete($dir)
  return
}
& "$PSScriptRoot/verify.ps1"
& "$PSScriptRoot/components.ps1"
New-Item -Type Directory -Path $dir
foreach ($f in $files) { Copy-Item -LiteralPath (Join-Path $PSScriptRoot $f) -Destination $dir }
