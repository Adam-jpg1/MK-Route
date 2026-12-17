@echo off
setlocal
set "MK_TEST_DIR=%~dp0"
powershell.exe -NoProfile -Command "$p=Join-Path $env:MK_TEST_DIR 'test.ps1';$r=Start-Process powershell.exe -Verb RunAs -Wait -PassThru -ArgumentList ('-NoProfile -File '+[char]34+$p+[char]34);exit $r.ExitCode"
if errorlevel 1 (echo Validation failed. Check validation.log and Windows policy.) else (echo Validation passed. See validation.log.)
pause
