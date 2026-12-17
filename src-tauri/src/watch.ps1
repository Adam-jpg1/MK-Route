# Runs at the desktop user's privilege level. Only the fixed helper requests UAC.
$ErrorActionPreference = 'Stop'
$hostApp = [Diagnostics.Process]::GetProcessById([int]$env:MK_UI_PID)
$signal = "Local\MKRoute-" + [guid]::NewGuid()
$stop = [Threading.EventWaitHandle]::new($false,'ManualReset',$signal)
$ready = [Threading.EventWaitHandle]::new($false,'ManualReset',"$signal-ready")
$argsForHelper = '"{0}" {1} {2} {3} {4}' -f $env:MK_GAME,$env:MK_ADDRESS,$env:MK_PORT,$PID,$signal
$worker = Start-Process -FilePath $env:MK_HELPER -WorkingDirectory (Split-Path $env:MK_HELPER) -ArgumentList $argsForHelper -Verb RunAs -PassThru
try {
    while (!$worker.HasExited -and !$hostApp.HasExited) {
        if ($ready.WaitOne(200)) {
            [Console]::WriteLine("ready")
            while (!$worker.HasExited -and !$hostApp.WaitForExit(200)) {}
            break
        }
    }
} finally {
    $stop.Set() | Out-Null
    $worker.WaitForExit(3000) | Out-Null
}
