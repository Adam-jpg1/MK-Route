$ErrorActionPreference='Stop'
$folder=Join-Path $env:RUNNER_TEMP "mk-install"
if (Test-Path $folder) {throw 'Test folder exists'}
for ($round=0;$round -lt 2;$round++) {
    $setup=Start-Process .\MKRoute-Setup.exe -ArgumentList "/S /D=$folder" -Wait -PassThru
    if ($setup.ExitCode -ne 0) {throw 'NSIS startup failed'}
    $bin=Join-Path $folder 'mk-route-desktop.exe'
    if ($round -eq 0) {
        if ($env:GITHUB_ACTIONS -ne 'true') {throw 'UI automation requires a disposable CI runner'}
        $policy='HKCU:\Software\Policies\Microsoft\Edge\WebView2\AdditionalBrowserArguments'
        $name=Split-Path $bin -Leaf
        if (!(Test-Path $policy)) {New-Item $policy -Force | Out-Null}
        if ((Get-Item $policy).GetValue($name) -ne $null) {throw 'Existing WebView policy'}
        try {
            New-ItemProperty -Path $policy -Name $name -Value '--remote-debugging-port=43891' -PropertyType String | Out-Null
            node windows/ui.mjs $bin
            if ($LASTEXITCODE) {throw 'Installed desktop control verification failed'}
        } finally {
            Remove-ItemProperty -Path $policy -Name $name
        }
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
