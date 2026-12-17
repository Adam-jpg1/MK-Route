#Requires -RunAsAdministrator
$ErrorActionPreference = 'Stop'
& "$PSScriptRoot/verify.ps1"
& "$PSScriptRoot/components.ps1"
# Never run a cached interpreter found beside an elevated script.
$folder=Join-Path $PSScriptRoot ("mk-test-"+[guid]::NewGuid())
New-Item -ItemType Directory -Path $folder | Out-Null
$zip=Join-Path $folder 'python.zip'
$log=Join-Path $PSScriptRoot 'validation.log'
try {
    Invoke-WebRequest -UseBasicParsing 'https://www.python.org/ftp/python/3.13.12/python-3.13.12-embed-amd64.zip' -OutFile $zip
    if ((Get-FileHash $zip).Hash -ne '76f238f606250c87c6beac75dccd35ee99070a13490555936abb6cb64ecce3d0') {throw 'Python digest mismatch'}
    Expand-Archive $zip -DestinationPath "$folder/runtime"
    "MK Route 0.4  OS $([Environment]::OSVersion.Version)  UTC $([datetime]::UtcNow)" | Tee-Object -FilePath $log
    foreach ($family in 'ipv4','ipv6') {
        & "$folder/runtime/python.exe" -I -u "$PSScriptRoot/test.py" "--$family" | Tee-Object -FilePath $log -Append
        if ($LASTEXITCODE) { throw "$family capture validation failed" }
    }
    'PASS' | Add-Content $log
} catch {
    'FAIL' | Add-Content $log
    throw
} finally {
    Remove-Item -LiteralPath $folder -Recurse -Force
}
