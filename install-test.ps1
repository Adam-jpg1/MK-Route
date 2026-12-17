$ErrorActionPreference='Stop'
$folder=Join-Path $env:RUNNER_TEMP "mk-install"
if ($env:MK_UI_CI -eq "1") {$folder+="-ui"}
if (Test-Path $folder) {throw 'Test folder exists'}
for ($round=0;$round -lt 3;$round++) {

    Write-Host "Install and uninstall round $($round+1)"
    $setup=Start-Process .\MKRoute-Setup.exe -ArgumentList "/S /D=$folder" -Wait -PassThru
    if ($setup.ExitCode -ne 0) {throw 'NSIS startup failed'}
    $bin=Join-Path $folder 'mk-route-desktop.exe'
    if ($round -eq 0 -and $env:MK_UI_CI -eq '1') {
        node windows/ui.mjs $bin
        if ($LASTEXITCODE) {throw 'Installed desktop control verification failed'}
    } else {
        $app=Start-Process $bin -PassThru
        Start-Sleep 6
        if ($app.HasExited) {throw 'Early exit after reinstall'}
        Stop-Process -Id $app.Id
        $app.WaitForExit()
    }
    $uninstall=Join-Path $folder 'uninstall.exe'
    $result=Start-Process $uninstall -ArgumentList '/S' -PassThru -Wait
    Start-Sleep 4
    if ($result.ExitCode -ne 0 -or (Test-Path $bin)) {throw 'Uninstall failed'}
}
