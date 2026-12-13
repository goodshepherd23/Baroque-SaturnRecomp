# Builds Baroque.exe and the release files: dist\Baroque-SaturnRecomp-v<version>-windows-x64.zip and -linux-x64.tar.gz
# Needs Python 3 and a MinGW-w64 gcc (MSYS2 mingw64). Usage: powershell -File tools\package.ps1 [-Gcc C:\msys64\mingw64\bin\gcc.exe]
param([string]$Gcc = 'C:\msys64\mingw64\bin\gcc.exe')
$ErrorActionPreference = 'Stop'
$repo = Split-Path -Parent $PSScriptRoot
$version = (Get-Content -LiteralPath "$repo\kit\kit-version.txt" -Raw).Trim()
$runtimeVersion = (Get-Content -LiteralPath "$repo\kit\runtime-version.txt" -Raw).Trim()
$stage = "$repo\dist\stage"
$zip = "$repo\dist\Baroque-SaturnRecomp-v$version-windows-x64.zip"

if (Test-Path -LiteralPath $stage) { Remove-Item -LiteralPath $stage -Recurse -Force }
New-Item -ItemType Directory -Force -Path $stage | Out-Null
$env:PATH = (Split-Path -Parent $Gcc) + ';' + $env:PATH
function Build-Launcher($runtime) {
    & $Gcc -O2 -std=c11 -Wall -Wextra -municode -mwindows -static "-DKIT_VER=$version" "-DRUNTIME_VER=$runtime" `
        "$repo\launcher\baroque_launcher.c" -ladvapi32 -o "$stage\Baroque.exe"
    if ($LASTEXITCODE -ne 0) { throw 'launcher build failed' }
}
Build-Launcher $runtimeVersion

Copy-Item -LiteralPath "$repo\kit" -Destination "$stage\kit" -Recurse
Remove-Item -LiteralPath "$stage\kit\setup.log", "$stage\kit\runtime-version-linux.txt", "$stage\kit\setup_linux.py", "$stage\kit\pgo-linux", "$stage\kit\__pycache__" -Recurse -ErrorAction SilentlyContinue
Copy-Item -LiteralPath "$repo\README.md", "$repo\LICENSE" -Destination $stage
Copy-Item -LiteralPath "$repo\recomplauncher.json", "$repo\prepare-baroque.cmd" -Destination $stage

if (Test-Path -LiteralPath $zip) { Remove-Item -LiteralPath $zip }
Compress-Archive -Path "$stage\*" -DestinationPath $zip

# The Linux package: the same patches and settings, with its own setup in place of the Windows one. Its runtime has
# its own version, so a fix to just the Linux build does not make every Windows player rebuild: raise
# kit\runtime-version-linux.txt for that, and also whenever kit\runtime-version.txt goes up.
$tar = "$repo\dist\Baroque-SaturnRecomp-v$version-linux-x64.tar.gz"
Remove-Item -LiteralPath "$stage\prepare-baroque.cmd", "$stage\kit\prepare.ps1", "$stage\kit\setup.ps1", "$stage\kit\pgo" -Recurse
Copy-Item -LiteralPath "$repo\prepare-linux.sh" -Destination $stage
Copy-Item -LiteralPath "$repo\kit\setup_linux.py", "$repo\kit\pgo-linux" -Destination "$stage\kit" -Recurse
Copy-Item -LiteralPath "$repo\kit\runtime-version-linux.txt" -Destination "$stage\kit\runtime-version.txt" -Force
Build-Launcher (Get-Content -LiteralPath "$repo\kit\runtime-version-linux.txt" -Raw).Trim()
python -I "$repo\tools\package_linux.py" $stage $tar
if ($LASTEXITCODE -ne 0) { throw 'the Linux package failed' }
Get-Item -LiteralPath $zip | Select-Object Name, Length
