$ErrorActionPreference = 'Stop'
$zip = Join-Path $env:TEMP ("windivert-" + [guid]::NewGuid() + ".zip")
Invoke-WebRequest -UseBasicParsing 'https://github.com/basil00/WinDivert/releases/download/v2.2.2/WinDivert-2.2.2-A.zip' -OutFile $zip
if ((Get-FileHash $zip).Hash -ne '63cb41763bb4b20f600b6de04e991a9c2be73279e317d4d82f237b150c5f3f15') {throw "Unexpected archive"}
Expand-Archive $zip -DestinationPath $PSScriptRoot -Force
$pkg=Join-Path $PSScriptRoot 'WinDivert-2.2.2-A'
$sys=Join-Path $pkg 'x64/WinDivert64.sys'
if ((Get-AuthenticodeSignature $sys).Status -ne 'Valid') {throw 'Driver signature verification failed'}
Copy-Item $sys -Destination $PSScriptRoot
Copy-Item (Join-Path $pkg 'x64/WinDivert.dll') -Destination $PSScriptRoot
