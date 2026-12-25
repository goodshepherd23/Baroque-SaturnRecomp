@echo off
rem Headless setup step for RecompLauncher (see recomplauncher.json).
rem Wine and Proton ship a powershell.exe that does nothing and returns 0, so ask for a particular exit code.
powershell.exe -NoProfile -NonInteractive -Command "exit 42"
if not "%ERRORLEVEL%"=="42" goto nopowershell
powershell.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass -WindowStyle Hidden -File "%~dp0kit\prepare.ps1" %*
exit /b %ERRORLEVEL%

:nopowershell
rem A portable folder that was set up on Windows and copied here needs no setup.
if not exist "%~dp0portable.txt" goto cannot
if not exist "%~dp0runtime\saturnwin.exe" goto cannot
if not exist "%~dp0bios\saturn.bin" goto cannot
if not exist "%~dp0game\game.toml" goto cannot
rem Baroque.exe asks for setup again when the runtime is older than the kit.
set "have="
set "want="
if exist "%~dp0runtime\.kit-version" for /f "usebackq" %%v in ("%~dp0runtime\.kit-version") do set "have=%%v"
for /f "usebackq" %%v in ("%~dp0kit\runtime-version.txt") do set "want=%%v"
if not "%have%"=="%want%" goto cannot
echo progress 1 Already set up
exit /b 0

:cannot
echo Setup needs Windows PowerShell, which is missing or does not work here.
echo On Linux, install the Linux download of this game instead. It sets up without PowerShell. See README.md, under Linux.
exit /b 1
