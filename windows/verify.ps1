$ErrorActionPreference='Stop'
$manifest=Get-Content -Raw -LiteralPath (Join-Path $PSScriptRoot 'checksums.json') | ConvertFrom-Json
foreach ($file in 'MKCapture.exe','mk-route.exe','test.py','components.ps1') {
    $hash=(Get-FileHash -LiteralPath (Join-Path $PSScriptRoot $file)).Hash
    if ($hash -ne $manifest.$file) {throw "Package verification failed for $file"}
}
