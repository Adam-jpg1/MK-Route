#Requires -RunAsAdministrator
param([switch]$Remove)
$ErrorActionPreference='Stop'
$dir='C:\Program Files\MK Route Capture'
if (Get-Process MKCapture -ErrorAction SilentlyContinue) { throw "Disable capture first" }
$files='MKCapture.exe','WinDivert.dll','WinDivert64.sys'
if (Test-Path -LiteralPath $dir) {
  if ((Get-Item -LiteralPath $dir -Force).Attributes -band [IO.FileAttributes]::ReparsePoint) {
    throw 'Unexpected capture directory link'
  }
}
if ($Remove) {
  if (!(Test-Path -LiteralPath $dir)) {return}
  $sys=Join-Path $dir 'WinDivert64.sys'
  if (Test-Path -LiteralPath $sys) {
    # WinDivert may remain loaded after the last handle closes. Never
    # stop a different installation or delete a shared service registration.
    foreach ($driver in (Get-CimInstance Win32_SystemDriver -Filter "Name LIKE 'WinDivert%'")) {
      $image=([string]$driver.PathName).Trim('"') -replace '^\\\?\?\\',''
      if ($image -eq $sys -and $driver.State -eq 'Running' -and $driver.Name -match '^WinDivert[0-9.]*$') {
        Write-Host "Requesting unload of MK Route driver $($driver.Name)"
        & "$env:SystemRoot\System32\sc.exe" stop $driver.Name
        if ($LASTEXITCODE -ne 0) {Write-Warning "Driver stop returned $LASTEXITCODE. Checking file lock."}
      }
    }
    for ($attempt=0;$attempt -lt 20;$attempt++) {
      try { Remove-Item -LiteralPath $sys -ErrorAction Stop; break }
      catch {
        if ($attempt -eq 19) {throw 'Driver busy. Close capture tools, reboot and rerun install.ps1 -Remove.'}
        Start-Sleep -Milliseconds 500
      }
    }
  }
  foreach ($f in 'MKCapture.exe','WinDivert.dll') {
    $path=Join-Path $dir $f
    if (Test-Path -LiteralPath $path) {Remove-Item -LiteralPath $path}
  }
  [IO.Directory]::Delete($dir)
  $global:LASTEXITCODE=0
  return
}
& "$PSScriptRoot/verify.ps1"
& "$PSScriptRoot/components.ps1"
# Keep a partially copied executable out of the known elevation path.
$staging=$dir+'.stage-'+[guid]::NewGuid()
New-Item -ItemType Directory -Path $staging | Out-Null
try {
  foreach ($f in $files) {
    $source=Join-Path $PSScriptRoot $f
    Copy-Item -LiteralPath $source -Destination $staging
    if ((Get-FileHash -LiteralPath $source).Hash -ne (Get-FileHash -LiteralPath (Join-Path $staging $f)).Hash) {
      throw "Incomplete helper copy for $f"
    }
  }
  $manifest=Get-Content -Raw -LiteralPath (Join-Path $PSScriptRoot 'checksums.json') | ConvertFrom-Json
  if ((Get-FileHash -LiteralPath (Join-Path $staging 'MKCapture.exe')).Hash -ne $manifest.'MKCapture.exe') {
    throw 'Staged helper checksum failed'
  }
  [IO.Directory]::Move($staging,$dir)
} finally {
  if (Test-Path -LiteralPath $staging) {Remove-Item -LiteralPath $staging -Recurse -Force}
}
