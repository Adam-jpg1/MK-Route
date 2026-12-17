#Requires -RunAsAdministrator
$ErrorActionPreference = 'Stop'
& "$PSScriptRoot/components.ps1"
$folder=Join-Path $PSScriptRoot 'test-python'
if (!(Test-Path "$folder/python.exe")) {
  $zip = Join-Path $env:TEMP ("mk-python-" + [guid]::NewGuid() + ".zip")
  Invoke-WebRequest -UseBasicParsing 'https://www.python.org/ftp/python/3.13.12/python-3.13.12-embed-amd64.zip' -OutFile $zip
  if ((Get-FileHash $zip).Hash -ne '76f238f606250c87c6beac75dccd35ee99070a13490555936abb6cb64ecce3d0') {throw 'Python digest mismatch'}
  Expand-Archive $zip -DestinationPath $folder
}
& "$folder/python.exe" "$PSScriptRoot/test.py"
if ($LASTEXITCODE) { throw "Capture test failed" }
& "$folder/python.exe" "$PSScriptRoot/test.py" --ipv6
if ($LASTEXITCODE) { throw "IPv6 test failed" }
