#Requires -RunAsAdministrator
$ErrorActionPreference = 'Stop'
& "$PSScriptRoot/components.ps1"
python "$PSScriptRoot/test.py"
if ($LASTEXITCODE) { throw "Capture test failed" }
