# Builds Baroque.exe and the release files: dist\Baroque-SaturnRecomp-v<version>-windows-x64.zip and -linux-x64.tar.gz
# <version> is kit\kit-version.txt. Raising it does not make players rebuild the runtime; kit\runtime-version.txt does,
# so only raise that one when the built runtime changes.
# Releases are built by .github\workflows\release.yml. Needs Python 3 and llvm-mingw's clang and llvm-windres.
# Usage: powershell -File tools\package.ps1 [-Clang C:\llvm-mingw\bin\clang.exe]
param([string]$Clang = 'clang.exe')
$ErrorActionPreference = 'Stop'
$repo = Split-Path -Parent $PSScriptRoot
$version = (Get-Content -LiteralPath "$repo\kit\kit-version.txt" -Raw).Trim()
if ($version -notmatch '^(\d+)\.(\d+)\.(\d+)$') { throw "bad version in kit\kit-version.txt: $version" }
$major, $minor, $patch = $Matches[1], $Matches[2], $Matches[3]
$runtimeVersion = (Get-Content -LiteralPath "$repo\kit\runtime-version.txt" -Raw).Trim()
$stage = "$repo\dist\stage"
$zip = "$repo\dist\Baroque-SaturnRecomp-v$version-windows-x64.zip"

if (Test-Path -LiteralPath $stage) { Remove-Item -LiteralPath $stage -Recurse -Force }
New-Item -ItemType Directory -Force -Path $stage | Out-Null
$res = "$repo\dist\baroque_launcher.res"
$windres = Join-Path (Split-Path -Parent (Get-Command $Clang).Source) 'llvm-windres.exe'
& $windres "-DREL_MAJOR=$major" "-DREL_MINOR=$minor" "-DREL_PATCH=$patch" "$repo\launcher\baroque_launcher.rc" -O coff -o $res
if ($LASTEXITCODE -ne 0) { throw 'launcher resources failed' }
function Build-Launcher($runtime) {
    # -s leaves out debug info; the source is public and the build is not packed.
    # --stack keeps the 2 MB that GCC gave earlier releases (lld gives 1 MB); the path buffers are large.
    & $Clang -O2 -s -std=c11 -Wall -Wextra -municode -mwindows -static '-Wl,--stack,2097152' "-DKIT_VER=$version" "-DRUNTIME_VER=$runtime" `
        "$repo\launcher\baroque_launcher.c" $res -ladvapi32 -o "$stage\Baroque.exe"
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
