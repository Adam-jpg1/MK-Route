#Requires -RunAsAdministrator
$ErrorActionPreference = 'Stop'
$log=Join-Path $PSScriptRoot 'validation.log'
if (Test-Path -LiteralPath $log) {
    $existing=Get-Item -LiteralPath $log -Force
    if ($existing.PSIsContainer -or $existing.LinkType -or ($existing.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
        throw 'Use a clean test folder without log links'
    }
}
# Start a fresh record before verification. Never leave a previous PASS after a failed download.
"MK Route test  OS $([Environment]::OSVersion.Version)  UTC $([datetime]::UtcNow.ToString('o'))" | Set-Content -LiteralPath $log -Encoding UTF8
$folder=Join-Path $PSScriptRoot ("mk-test-"+[guid]::NewGuid())
$stage='preflight'
try {
    if (![Environment]::Is64BitProcess) {throw 'Run validation from 64-bit Windows PowerShell'}
    if (Get-Process MKCapture -ErrorAction SilentlyContinue) {throw 'Disable existing capture first'}
    $stage='package checksum'
    & "$PSScriptRoot/verify.ps1"
    "Helper SHA256 $((Get-FileHash -LiteralPath (Join-Path $PSScriptRoot 'MKCapture.exe')).Hash)" | Add-Content -LiteralPath $log -Encoding UTF8
    $stage='WinDivert download or verification'
    & "$PSScriptRoot/components.ps1"
    'WinDivert archive checksum and driver signature passed' | Add-Content -LiteralPath $log -Encoding UTF8
    $stage='interpreter download or verification'
    # Never run a cached interpreter found beside an elevated script.
    New-Item -ItemType Directory -Path $folder | Out-Null
    $zip=Join-Path $folder 'python.zip'
    Invoke-WebRequest -UseBasicParsing 'https://www.python.org/ftp/python/3.13.12/python-3.13.12-embed-amd64.zip' -OutFile $zip -TimeoutSec 120
    if ((Get-FileHash $zip).Hash -ne '76f238f606250c87c6beac75dccd35ee99070a13490555936abb6cb64ecce3d0') {throw 'Python digest mismatch'}
    Expand-Archive -LiteralPath $zip -DestinationPath "$folder/runtime"
    foreach ($family in 'ipv4','ipv6') {
        $stage="$family live capture"
        & "$folder/runtime/python.exe" -I -u "$PSScriptRoot/test.py" "--$family" | ForEach-Object {
            Add-Content -LiteralPath $log -Encoding UTF8 -Value $_
            Write-Output $_
        }
        if ($LASTEXITCODE) { throw "$family capture validation failed" }
    }
    $stage='capture process cleanup'
    if (Get-Process MKCapture -ErrorAction SilentlyContinue) {throw 'A capture process remains running'}
} catch {
    "FAIL during $stage" | Add-Content -LiteralPath $log -Encoding UTF8
    throw
} finally {
    if (Test-Path -LiteralPath $folder) {Remove-Item -LiteralPath $folder -Recurse -Force}
}
'PASS' | Add-Content -LiteralPath $log -Encoding UTF8
