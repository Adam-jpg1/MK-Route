@echo off
setlocal
set "MK_TEST_DIR=%~dp0"
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -NonInteractive -Command "$ErrorActionPreference='Stop'; $p=Join-Path $env:MK_TEST_DIR 'test.ps1'; $r=Start-Process (Join-Path $PSHOME 'powershell.exe') -Verb RunAs -Wait -PassThru -ArgumentList ('-NoProfile -NonInteractive -File '+[char]34+$p+[char]34); exit $r.ExitCode"
set "MK_RESULT=%ERRORLEVEL%"
if not "%MK_RESULT%"=="0" (echo Validation failed or cancelled. Check the log timestamp and Windows policy.) else (echo Validation passed. See validation.log.)
pause
exit /b %MK_RESULT%
