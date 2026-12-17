$ErrorActionPreference = 'Stop'
$zip = Join-Path $env:TEMP ("windivert-" + [guid]::NewGuid() + ".zip")
$unpack=Join-Path $env:TEMP ("mk-driver-"+[guid]::NewGuid())
try {
Invoke-WebRequest -UseBasicParsing -TimeoutSec 120 'https://github.com/basil00/WinDivert/releases/download/v2.2.2/WinDivert-2.2.2-A.zip' -OutFile $zip
if ((Get-FileHash $zip).Hash -ne '63cb41763bb4b20f600b6de04e991a9c2be73279e317d4d82f237b150c5f3f15') {throw "Unexpected archive"}
Expand-Archive -LiteralPath $zip -DestinationPath $unpack
$pkg=Join-Path $unpack 'WinDivert-2.2.2-A'
$sys=Join-Path $pkg 'x64/WinDivert64.sys'
if ((Get-AuthenticodeSignature $sys).Status -ne 'Valid') {throw 'Driver signature verification failed'}
if ($env:GITHUB_ACTIONS -eq "true" -and !(Test-Path "$PSScriptRoot/WinDivert-2.2.2-A")) { Copy-Item -LiteralPath $pkg -Destination $PSScriptRoot -Recurse }
foreach ($name in 'WinDivert64.sys','WinDivert.dll') {
    $file=Join-Path $pkg "x64/$name"
    $dest=Join-Path $PSScriptRoot $name
    if (Test-Path -LiteralPath $dest) {
        if ((Get-FileHash -LiteralPath $dest).Hash -ne (Get-FileHash -LiteralPath $file).Hash) {
            throw "Existing $name differs from the pinned release. Use a clean directory."
        }
    } else {
        Copy-Item -LiteralPath $file -Destination $dest
    }
}
} finally {
    if (Test-Path -LiteralPath $unpack) {Remove-Item -LiteralPath $unpack -Recurse -Force}
    if (Test-Path -LiteralPath $zip) {Remove-Item -LiteralPath $zip}
}
