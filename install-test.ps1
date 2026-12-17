$ErrorActionPreference = 'Stop'
$folder = Join-Path $env:RUNNER_TEMP "mk-install"
if (Test-Path $folder) { throw "Test folder already exists" }
$setup = Start-Process -FilePath .\MKRoute-Setup.exe -ArgumentList "/S /D=$folder" -Wait -PassThru
if ($setup.ExitCode -ne 0) { throw "Installer failed" }
$bin = Join-Path $folder "mk-route-desktop.exe"
$app = Start-Process -FilePath $bin -PassThru
Start-Sleep -Seconds 6
$app.Refresh()
if ($app.HasExited) { throw "Early desktop exit" }
Stop-Process -Id $app.Id
$app.WaitForExit()
$uninstall = Join-Path $folder "uninstall.exe"
Start-Process -FilePath $uninstall -ArgumentList "/S" -Wait
Start-Sleep -Seconds 5
if (Test-Path $bin) { throw "Installed binary still present" }
