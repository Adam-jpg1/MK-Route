@echo off
cd /d "%~dp0"
set D=WinDivert-2.2.2-A
cl /std:c++17 /O2 /guard:cf /sdl /MT /EHsc /W4 /I%D%\include capture.cpp /Fe:MKCapture.exe /link /guard:cf /DYNAMICBASE /NXCOMPAT /LIBPATH:%D%\x64
