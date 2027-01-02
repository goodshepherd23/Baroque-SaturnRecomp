# Baroque (SaturnRecomp) setup.
#
# Builds the SaturnRecomp runtime on this PC from the author's public source,
# with the Baroque fixes applied, and points it at YOUR disc and BIOS. Nothing
# from SaturnRecomp, the BIOS or the game is shipped in this kit.
#
# Run by Baroque.exe when needed; safe to re-run. -Root is the app folder (the
# one with kit\). Your files and everything setup downloads (game\, bios\,
# settings.ini, tools\, build\, runtime\) go in -Data, which Baroque.exe sets to
# %LOCALAPPDATA%\Baroque-SaturnRecomp so app updates leave them alone. Without
# -Data they stay in the app folder.
param(
    [Parameter(Mandatory = $true)][string]$Root,
    [string]$Data,
    [string]$Disc,
    [string]$Bios,
    [switch]$Rebuild,
    [switch]$LauncherProgress   # prepare.ps1: also print RecompLauncher's "progress <0-1> <text>" lines
)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'   # Invoke-WebRequest crawls with a progress bar on PowerShell 5.1
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$Root = (Resolve-Path -LiteralPath $Root).ProviderPath
if (-not $Data) { $Data = $Root }
New-Item -ItemType Directory -Force -Path $Data | Out-Null
$Data = (Resolve-Path -LiteralPath $Data).ProviderPath
$KitVersion   = (Get-Content -LiteralPath "$Root\kit\runtime-version.txt" -Raw).Trim()   # bumped only when the patched runtime changes
$SaturnCommit = '26c9715e5493054b8a205aa31d73d8f125fdd8f5'
$SaturnZip    = "https://codeload.github.com/sonsegajp/SaturnRecomp/zip/$SaturnCommit"
$MsysUrl      = 'https://github.com/msys2/msys2-installer/releases/download/2026-09-27/msys2-base-x86_64-20260927.sfx.exe'
$MsysSha256   = 'ad336cccfda47758b5e15cda993fbba421115cb0b126697daef1ee4dfe37209f'
$Packages     = 'mingw-w64-x86_64-gcc mingw-w64-x86_64-SDL2 mingw-w64-x86_64-vulkan-headers mingw-w64-x86_64-vulkan-loader mingw-w64-x86_64-shaderc patch'
# pl_mpeg (MIT, one header) decodes the cleaned-up movies inside the runtime.
$PlMpegCommit = 'c871f2be022ece7ef4f64230b4fb8e1fb9eb6023'
$PlMpegSha256 = '3a8cb30c83c2a1147719c30fe0c8b93da2987aa43140077c575b39aaa75fc2c9'
# ffmpeg (and Python to drive it) make the cleaned-up movies from your disc at setup; not part of the runtime.
# From MSYS2's ucrt64 packages: its mingw64 ones no longer include ffmpeg.
$MoviePackages = 'mingw-w64-ucrt-x86_64-ffmpeg mingw-w64-ucrt-x86_64-python'

$kit     = "$Root\kit"
$tools   = "$Data\tools"
$msys    = "$tools\msys64"
$bash    = "$msys\usr\bin\bash.exe"
$mingw   = "$msys\mingw64\bin"
$build   = "$Data\build"
$src     = "$build\SaturnRecomp"
$runtime = "$Data\runtime"
$game    = "$Data\game"

New-Item -ItemType Directory -Force -Path $tools, $build, $runtime, $game, "$Data\bios" | Out-Null
Start-Transcript -LiteralPath "$Data\setup.log" -Force | Out-Null

function Step([string]$m) { Write-Host ''; Write-Host "== $m" -ForegroundColor Cyan }
# How far along setup is, for RecompLauncher. ("$at" always writes a decimal point; -f would follow the PC's language.)
function Progress([double]$at, [string]$m) { if ($LauncherProgress) { Write-Host "progress $at $m" } }
# Native tools write warnings to stderr (MSYS2 complains about some time zones);
# under 'Stop', PowerShell 5.1 would turn those into fatal errors.
function Native([scriptblock]$b) { $old = $ErrorActionPreference; $ErrorActionPreference = 'Continue'; try { & $b } finally { $ErrorActionPreference = $old } }
function Fail([string]$m) { Write-Host ''; Write-Host "SETUP FAILED: $m" -ForegroundColor Red; Stop-Transcript | Out-Null; exit 1 }

# Current MSYS2 ships SDL2 as sdl2-compat, which loads SDL3.dll at run time (not an import, so it has to
# be named here); SDL3 in turn imports libiconv-2.dll. Copy every MinGW DLL the runtime needs by following
# import tables, so a newer MSYS2 cannot leave the game unable to start. Called on every setup, which also
# repairs installs made before this was added. Does nothing if the build tools are not present.
function Install-RuntimeDlls {
    if (-not (Test-Path -LiteralPath "$mingw\objdump.exe") -or -not (Test-Path -LiteralPath "$runtime\saturnwin.exe")) { return }
    $queue = New-Object System.Collections.Generic.Queue[string]
    $seen = @{}
    $queue.Enqueue("$runtime\saturnwin.exe")
    if (Test-Path -LiteralPath "$runtime\chdcheck.exe") { $queue.Enqueue("$runtime\chdcheck.exe") }
    if (Test-Path -LiteralPath "$mingw\SDL3.dll") { $queue.Enqueue("$mingw\SDL3.dll") }
    while ($queue.Count) {
        $f = $queue.Dequeue()
        $key = [IO.Path]::GetFileName($f).ToLowerInvariant()
        if ($seen.ContainsKey($key)) { continue }
        $seen[$key] = 1
        if ($f.StartsWith($mingw, [StringComparison]::OrdinalIgnoreCase)) { Copy-Item -LiteralPath $f -Destination $runtime -Force }
        $imports = Native { & "$mingw\objdump.exe" -p $f 2>$null }
        foreach ($line in $imports) {
            # vulkan-1.dll is the system loader installed with the GPU driver: never shadow it with MSYS2's
            if ("$line" -match 'DLL Name:\s*(\S+)' -and $Matches[1] -ne 'vulkan-1.dll' -and
                (Test-Path -LiteralPath "$mingw\$($Matches[1])")) { $queue.Enqueue("$mingw\$($Matches[1])") }
        }
    }
    Write-Host ('Runtime DLLs: ' + ((Get-ChildItem -LiteralPath $runtime -Filter *.dll | ForEach-Object Name) -join ', '))
}

function Pick-File([string]$title, [string]$filter) {
    Add-Type -AssemblyName System.Windows.Forms
    $owner = New-Object System.Windows.Forms.Form -Property @{ TopMost = $true; ShowInTaskbar = $false }
    $dlg = New-Object System.Windows.Forms.OpenFileDialog -Property @{ Title = $title; Filter = $filter }
    try { if ($dlg.ShowDialog($owner) -eq 'OK') { return $dlg.FileName } } finally { $owner.Dispose() }
    return $null
}

# ---------------------------------------------------------------- game data
Step 'Your Saturn BIOS'
$biosDst = "$Data\bios\saturn.bin"
if (-not $Bios -and -not (Test-Path -LiteralPath $biosDst)) {
    Write-Host 'Choose your own 512 KB Sega Saturn BIOS dump (a Japanese BIOS is recommended for Baroque).'
    $Bios = Pick-File 'Choose your Sega Saturn BIOS (512 KB)' 'Saturn BIOS (*.bin)|*.bin|All files (*.*)|*.*'
    if (-not $Bios) { Fail 'No BIOS chosen.' }
}
if ($Bios) {
    if ((Get-Item -LiteralPath $Bios).Length -ne 524288) { Fail "That BIOS is not 524,288 bytes: $Bios" }
    Copy-Item -LiteralPath $Bios -Destination $biosDst -Force
}
Write-Host "BIOS: $biosDst"


# Cue sheets come as UTF-8 (with or without a byte-order mark), UTF-16 or the ANSI code page.
# PowerShell 5.1's Get-Content takes unmarked UTF-8 for ANSI, which garbles names like a Japanese one.
function Read-CueText([string]$path) {
    $b = [IO.File]::ReadAllBytes($path)
    if ($b.Length -ge 2 -and $b[0] -eq 0xFF -and $b[1] -eq 0xFE) { return [Text.Encoding]::Unicode.GetString($b, 2, $b.Length - 2) }
    if ($b.Length -ge 2 -and $b[0] -eq 0xFE -and $b[1] -eq 0xFF) { return [Text.Encoding]::BigEndianUnicode.GetString($b, 2, $b.Length - 2) }
    try { return (New-Object Text.UTF8Encoding($false, $true)).GetString($b).TrimStart([char]0xFEFF) }
    catch { return [Text.Encoding]::Default.GetString($b) }
}

function Test-BaroqueCue([string]$cue) {
    $cue = (Resolve-Path -LiteralPath $cue -ErrorAction Stop).Path
    $dir = [System.IO.Path]::GetDirectoryName($cue)

    # Parse FILE entries without relying on Select-String's MatchInfo objects.
    $text = Read-CueText $cue
    $files = @(
        foreach ($line in $text -split '\r?\n') {
            if ($line -match '^\s*FILE\s+(?:"([^"]+)"|(\S.*?))\s+(?:BINARY|MOTOROLA)\s*$') {
                if ($Matches[1]) {
                    $Matches[1]
                } else {
                    $Matches[2]
                }
            }
        }
    )

    if ($files.Count -eq 0) {
        throw "No valid FILE entries found in $cue"
    }

    foreach ($f in $files) {
        $path = Join-Path -Path $dir -ChildPath $f

        if (-not (Test-Path -LiteralPath $path -PathType Leaf)) {
            throw "The CUE references a missing file: $path"
        }
    }

    $first = Join-Path -Path $dir -ChildPath $files[0]

    $raw = $text -match 'MODE1/2352|MODE2/2352'

    $fs = [IO.File]::OpenRead($first)

    try {
        $buf = New-Object byte[] 64
        $fs.Position = $(if ($raw) { 16 } else { 0 })
        [void]$fs.Read($buf, 0, 64)
    } finally {
        $fs.Close()
    }

    $hdr = [Text.Encoding]::ASCII.GetString($buf)

    if (-not $hdr.StartsWith('SEGA SEGASATURN')) {
        throw 'This is not a Sega Saturn disc image.'
    }

    if ($hdr.Substring(0x20, 8) -ne 'T-33901G') {
        throw "This disc is $($hdr.Substring(0x20, 10).Trim()), not Baroque (T-33901G)."
    }
}

function Test-ChdMagic([string]$p) {
    $fs = [IO.File]::OpenRead($p)
    try { $b = New-Object byte[] 8; [void]$fs.Read($b, 0, 8) } finally { $fs.Close() }
    return [Text.Encoding]::ASCII.GetString($b) -eq 'MComprHD'
}

# A .chd is read by the runtime itself (libchdr, see kit\patches). chdcheck.exe, built with it,
# says whether the image is Baroque; the wrong game is refused here, before anything long runs.
function Test-ChdIsBaroque([string]$exe) {
    $out = Native { & $exe $Disc 'T-33901G' 2>&1 | ForEach-Object { "$_" } }
    if ($LASTEXITCODE -ne 0) { Remove-Item -LiteralPath $toml -ErrorAction SilentlyContinue; Fail ($out -join ' ') }
    Write-Host 'The CHD is Baroque (T-33901G).'
}

# Cleaned-up movies (optional): ffmpeg decodes every movie on the disc and keeps a cleaned, upscaled MPEG-1
# copy in movies\. The runtime shows it in place of the game's own decode (setting "Movies"). Nothing here
# can stop the game: a movie that is not made is shown as on the disc.
function Read-Marker([string]$p) { if (Test-Path -LiteralPath $p) { "$(Get-Content -LiteralPath $p -Raw -Encoding UTF8)".Trim() } else { '' } }
function Invoke-Movies {
    try {
        $movies = "$Data\movies"
        $marker = "$movies\.made"
        $want = (Get-FileHash -LiteralPath "$kit\movies.py" -Algorithm SHA256).Hash + ' ' + $discFull
        if ((Read-Marker $marker) -eq $want) { Step 'The cleaned-up movies are already made.'; return }
        if ($isChd) {
            Write-Host 'Cleaned-up movies are made from a .cue or .iso disc image; with a .chd the game shows its own movies.' -ForegroundColor Yellow
            return
        }
        if (-not (Test-Path -LiteralPath $bash)) { Write-Host 'No build tools here; the game shows its own movies.' -ForegroundColor Yellow; return }
        Step 'Cleaning up the movies (MPEG-1, a couple of minutes the first time, about 200 MB)'
        Progress 0.85 'Cleaning up the movies'
        $movieBin = "$msys\ucrt64\bin"
        $ffmpeg = "$movieBin\ffmpeg.exe"; $python = "$movieBin\python.exe"
        $ffMarker = "$tools\.packages-movies"
        if (-not (Test-Path -LiteralPath $ffmpeg) -or -not (Test-Path -LiteralPath $python) -or (Read-Marker $ffMarker) -ne $MoviePackages) {
            Write-Host 'Installing ffmpeg into the build tools...'
            Native { & $bash -lc "pacman -S --needed --noconfirm $MoviePackages" 2>&1 | Select-Object -Last 3 | ForEach-Object { "$_" } }
            if (-not (Test-Path -LiteralPath $ffmpeg) -or -not (Test-Path -LiteralPath $python)) {
                # The package list from the first install can be too old to download from: update, then retry.
                Native { & $bash -lc 'pacman -Syu --noconfirm' 2>&1 | Out-Null }
                Native { & $bash -lc 'pacman -Syu --noconfirm' 2>&1 | Out-Null }
                Native { & $bash -lc "pacman -S --needed --noconfirm $MoviePackages" 2>&1 | Select-Object -Last 3 | ForEach-Object { "$_" } }
            }
            if ((Test-Path -LiteralPath $ffmpeg) -and (Test-Path -LiteralPath $python)) { Set-Content -LiteralPath $ffMarker -Value $MoviePackages -Encoding UTF8 }
        }
        if (-not (Test-Path -LiteralPath $ffmpeg) -or -not (Test-Path -LiteralPath $python)) {
            Write-Host 'ffmpeg could not be installed; the game shows its own movies. Run setup again to retry.' -ForegroundColor Yellow; return
        }
        $env:PATH = "$movieBin;$env:PATH"
        Native { & $python -I -X utf8 "$kit\movies.py" --out $movies --ext CAK --ffmpeg $ffmpeg --disc $discFull 2>&1 | ForEach-Object { "$_" } }
        if ($LASTEXITCODE -eq 0) { Set-Content -LiteralPath $marker -Value $want -Encoding UTF8 }
        else { Write-Host 'Some movies could not be cleaned up; those show as the original. Setup tries again next time.' -ForegroundColor Yellow }
    } catch {
        Write-Host "The movies could not be cleaned up ($($_.Exception.Message)); the game shows its own." -ForegroundColor Yellow
    }
}

Step 'Your Baroque disc'
$toml = "$game\game.toml"
if (-not $Disc -and (Test-Path -LiteralPath $toml)) {
    $m = Select-String -LiteralPath $toml -Pattern '^disc\s*=\s*"(.+)"'
    if ($m) {
        $existing = $m.Matches[0].Groups[1].Value -replace '/', '\'
        if (-not [IO.Path]::IsPathRooted($existing)) { $existing = Join-Path $game $existing }   # relative to game.toml
        if (Test-Path -LiteralPath $existing) { $Disc = (Resolve-Path -LiteralPath $existing).Path }
    }
}
if (-not $Disc) {   # a disc\ folder, or the disc right beside Baroque.exe
    $local = Get-ChildItem -LiteralPath "$Root\disc", "$Data\disc", $Root -ErrorAction SilentlyContinue | Where-Object { $_.Extension -in '.cue', '.chd' } | Select-Object -First 1
    if ($local) { $Disc = $local.FullName }
}
if (-not $Disc) {
    Write-Host 'Choose your Baroque (Japan) disc image: its .cue file, or a .chd. The English fan translation is supported.'
    $Disc = Pick-File 'Choose your Baroque disc (.cue or .chd)' 'Disc image (*.cue;*.chd)|*.cue;*.chd|CUE sheet (*.cue)|*.cue|CHD image (*.chd)|*.chd'
    if (-not $Disc) { Fail 'No disc chosen.' }
}
$isChd = $Disc -match '\.chd$'
try {
    if ($isChd) { if (-not (Test-ChdMagic $Disc)) { throw 'That file is not a CHD disc image.' } }
    else { Test-BaroqueCue $Disc }
} catch { Fail $_.Exception.Message }
$discFull = (Resolve-Path -LiteralPath $Disc).Path
# A disc inside the data folder (in portable mode, the app folder) is written relative
# to game.toml, so the folder keeps working when it is moved or used under Wine.
if ($discFull.StartsWith("$Data\", [StringComparison]::OrdinalIgnoreCase)) {
    $discToml = '../' + ($discFull.Substring($Data.Length + 1) -replace '\\', '/')
} else {
    $discToml = $discFull -replace '\\', '/'
}
[IO.File]::WriteAllText($toml, (Get-Content -LiteralPath "$kit\game\game.toml.in" -Raw).Replace('@DISC@', $discToml),
    (New-Object Text.UTF8Encoding($false)))
Write-Host "Disc: $Disc"

foreach ($f in 'cheats.txt', 'console.bin') {
    if (-not (Test-Path -LiteralPath "$game\$f")) { Copy-Item -LiteralPath "$kit\game\$f" -Destination "$game\$f" }
}
if (-not (Test-Path -LiteralPath "$Data\settings.ini")) { Copy-Item -LiteralPath "$kit\game\settings.ini" -Destination "$Data\settings.ini" }

$stamp = "$runtime\.kit-version"
if (-not $Rebuild -and (Test-Path -LiteralPath "$runtime\saturnwin.exe") -and (Test-Path -LiteralPath $stamp) -and
    (Get-Content -LiteralPath $stamp -Raw).Trim() -eq $KitVersion) {
    if ($isChd -and (Test-Path -LiteralPath "$runtime\chdcheck.exe")) { Test-ChdIsBaroque "$runtime\chdcheck.exe" }
    Step 'The runtime is already built for this version.'
    Install-RuntimeDlls
    Invoke-Movies
    Stop-Transcript | Out-Null; exit 0
}

# ---------------------------------------------------------------- toolchain
Step 'Build tools (portable MSYS2, about 1 GB, kept in tools\)'
$marker = "$tools\.packages"
if (-not (Test-Path -LiteralPath "$mingw\gcc.exe") -or -not (Test-Path -LiteralPath $marker) -or
    (Get-Content -LiteralPath $marker -Raw).Trim() -ne $Packages) {
    if (-not (Test-Path -LiteralPath $bash)) {
        $sfx = "$tools\msys2-base.sfx.exe"
        Write-Host 'Downloading MSYS2 2026-09-27...'
        Progress 0.1 'Downloading the build tools'
        Invoke-WebRequest $MsysUrl -OutFile $sfx -UseBasicParsing
        if ((Get-FileHash -LiteralPath $sfx -Algorithm SHA256).Hash -ne $MsysSha256) { Remove-Item -LiteralPath $sfx; Fail 'MSYS2 download failed its checksum.' }
        Progress 0.13 'Unpacking the build tools'
        Native { & $sfx -y "-o$tools" | Out-Null }
        Remove-Item -LiteralPath $sfx
        if (-not (Test-Path -LiteralPath $bash)) { Fail 'MSYS2 did not extract.' }
    }
    Write-Host 'Installing the compiler and libraries (this is the slow part)...'
    # On its first start MSYS2 makes its package keyring, then asks a public key server to refresh each key, with no
    # time limit: a server that accepts the connection and stays silent held setup here for good. The keys that come
    # with MSYS2, and later with its keyring package, are enough to check the packages, so leave the refresh out.
    $keyPost = "$msys\etc\post-install\07-pacman-key.post"
    if (Test-Path -LiteralPath $keyPost) {
        $post = [IO.File]::ReadAllText($keyPost)
        [IO.File]::WriteAllText($keyPost, ($post -replace '(?m)^[^\n]*pacman-key --refresh-keys[^\n]*\n', ''))
    }
    Progress 0.18 'Starting the build tools for the first time'
    Native { & $bash -lc 'true' 2>&1 | ForEach-Object { "$_" } }
    Progress 0.2 'Updating the build tools (download)'
    Native { & $bash -lc 'pacman -Syu --noconfirm' 2>&1 | Out-Null }
    Native { & $bash -lc 'pacman -Syu --noconfirm' 2>&1 | Out-Null }
    Progress 0.3 'Installing the compiler (large download, the slowest part)'
    Native { & $bash -lc "pacman -S --needed --noconfirm $Packages" 2>&1 | Select-Object -Last 3 | ForEach-Object { "$_" } }
    foreach ($exe in 'gcc.exe', 'glslc.exe', 'SDL2.dll') { if (-not (Test-Path -LiteralPath "$mingw\$exe")) { Fail "The build tools are missing $exe." } }
    Set-Content -LiteralPath $marker -Value $Packages
}

# ---------------------------------------------------------------- source
Step "SaturnRecomp source ($($SaturnCommit.Substring(0, 7)), from github.com/sonsegajp/SaturnRecomp)"
Progress 0.55 'Downloading the runtime source'
$zip = "$build\SaturnRecomp.zip"
$tmp = "$build\extract"
Write-Host 'Downloading...'
Invoke-WebRequest $SaturnZip -OutFile $zip -UseBasicParsing
if (Test-Path -LiteralPath $tmp) { Remove-Item -LiteralPath $tmp -Recurse -Force }
Expand-Archive -LiteralPath $zip -DestinationPath $tmp
if (Test-Path -LiteralPath $src) { Remove-Item -LiteralPath $src -Recurse -Force }
Move-Item -LiteralPath "$tmp\SaturnRecomp-$SaturnCommit" -Destination $src
Remove-Item -LiteralPath $tmp, $zip -Recurse -Force
Write-Host 'Applying the Baroque fixes...'
foreach ($p in Get-ChildItem -LiteralPath "$kit\patches" -Filter *.patch | Sort-Object Name) {
    Native { & "$msys\usr\bin\patch.exe" -p1 --forward --no-backup-if-mismatch -d $src -i $p.FullName 2>&1 | ForEach-Object { "$_" } }
    if ($LASTEXITCODE -ne 0) { Fail "Patch $($p.Name) did not apply." }
}

# ---------------------------------------------------------------- libchdr (.chd images)
# kit\libchdr.sha256 pins libchdr's commit and the SHA-256 of every file the build uses.
Step 'libchdr (for .chd disc images)'
$chdrList = Get-Content -LiteralPath "$kit\libchdr.sha256"
$chdrCommit = [regex]::Match($chdrList[0], '@ ([0-9a-f]{40})').Groups[1].Value
$chdrFiles = @($chdrList | Where-Object { $_ -match '^[0-9a-f]{64}  ' } | ForEach-Object { , @($_.Substring(0, 64), $_.Substring(66)) })
if (-not $chdrCommit -or -not $chdrFiles.Count) { Fail 'kit\libchdr.sha256 is not in the expected format.' }
$chdr = "$tools\libchdr"
function Test-Libchdr {
    foreach ($e in $chdrFiles) {
        $f = Join-Path $chdr $e[1]
        if (-not (Test-Path -LiteralPath $f) -or (Get-FileHash -LiteralPath $f -Algorithm SHA256).Hash.ToLowerInvariant() -ne $e[0]) { return $false }
    }
    return $true
}
if (-not (Test-Libchdr)) {
    Write-Host "Downloading libchdr $($chdrCommit.Substring(0, 7))..."
    $dl = "$build\libchdr-download"
    if (Test-Path -LiteralPath $dl) { Remove-Item -LiteralPath $dl -Recurse -Force }
    New-Item -ItemType Directory -Force -Path $dl | Out-Null
    Invoke-WebRequest "https://codeload.github.com/rtissera/libchdr/zip/$chdrCommit" -OutFile "$dl\libchdr.zip" -UseBasicParsing
    Expand-Archive -LiteralPath "$dl\libchdr.zip" -DestinationPath "$dl\x"
    $top = (Get-ChildItem "$dl\x" -Directory | Select-Object -First 1).FullName
    if (Test-Path -LiteralPath $chdr) { Remove-Item -LiteralPath $chdr -Recurse -Force }
    foreach ($e in $chdrFiles) {
        $from = Join-Path $top $e[1]
        if (-not (Test-Path -LiteralPath $from) -or (Get-FileHash -LiteralPath $from -Algorithm SHA256).Hash.ToLowerInvariant() -ne $e[0]) {
            Remove-Item -LiteralPath $dl -Recurse -Force
            Fail "libchdr failed its checksum: $($e[1])"
        }
        $to = Join-Path $chdr $e[1]
        New-Item -ItemType Directory -Force -Path (Split-Path -Parent $to) | Out-Null
        Copy-Item -LiteralPath $from -Destination $to
    }
    Remove-Item -LiteralPath $dl -Recurse -Force
}
New-Item -ItemType Directory -Force -Path "$src\external" | Out-Null
Copy-Item -LiteralPath $chdr -Destination "$src\external\libchdr" -Recurse -Force

# ---------------------------------------------------------------- pl_mpeg (cleaned-up movies)
Step 'pl_mpeg'
$plm = "$tools\pl_mpeg\pl_mpeg.h"
if (-not (Test-Path -LiteralPath $plm) -or (Get-FileHash -LiteralPath $plm -Algorithm SHA256).Hash.ToLowerInvariant() -ne $PlMpegSha256) {
    Write-Host "Downloading pl_mpeg $($PlMpegCommit.Substring(0, 7))..."
    New-Item -ItemType Directory -Force -Path (Split-Path -Parent $plm) | Out-Null
    Invoke-WebRequest "https://raw.githubusercontent.com/phoboslab/pl_mpeg/$PlMpegCommit/pl_mpeg.h" -OutFile "$plm.part" -UseBasicParsing
    if ((Get-FileHash -LiteralPath "$plm.part" -Algorithm SHA256).Hash.ToLowerInvariant() -ne $PlMpegSha256) { Remove-Item -LiteralPath "$plm.part"; Fail 'pl_mpeg failed its checksum.' }
    Move-Item -LiteralPath "$plm.part" -Destination $plm -Force
}
New-Item -ItemType Directory -Force -Path "$src\external\pl_mpeg" | Out-Null
Copy-Item -LiteralPath $plm -Destination "$src\external\pl_mpeg\pl_mpeg.h" -Force

# The CHD checker: libchdr plus the runtime's CHD reader, a few seconds to build.
$env:PATH = "$mingw;$env:PATH"   # gcc needs the DLLs next to it
$chk = "$build\chdcheck.exe"
$lc = "$src\external\libchdr"
$chkSrc = @(Get-ChildItem "$lc\src" -Filter 'libchdr_*.c' | ForEach-Object FullName) + "$lc\deps\lzma-26.02\src\LzmaDec.c" + "$src\recompiler\src\disc_chd.c" + "$src\tools\chdcheck.c"
Native { & "$mingw\gcc.exe" -O1 -DCHDR_SYSTEM_ZLIB -DCHDR_SYSTEM_ZSTD "-I$src\recompiler\include" "-I$lc\include" "-I$lc\deps\lzma-26.02\include" @chkSrc '-Wl,-Bstatic' -lzstd -lz '-Wl,-Bdynamic' -o $chk 2>&1 | Out-Null }
if (-not (Test-Path -LiteralPath $chk)) { Fail 'The CHD checker did not build.' }
if ($isChd) { Test-ChdIsBaroque $chk }

# ---------------------------------------------------------------- build
Step 'Building the runtime (a few minutes)'
Progress 0.6 'Building the runtime'
$env:PATH = "$mingw;$env:PATH"
$env:SATURN_MINGW_BIN = $mingw
foreach ($s in 'vdp1.comp', 'vdp2.comp', 'postprocess.comp', 'game_overlay.vert', 'game_overlay.frag') {
    Native { & "$mingw\glslc.exe" "$src\runner\shaders\$s" -O -o "$src\runner\shaders\$s.spv" }
    if ($LASTEXITCODE -ne 0) { Fail "Shader $s did not compile." }
}
# The profile from the kit author's gameplay run makes the CPU interpreter
# noticeably faster. GCC files it under the build folder's absolute path.
$pgoDir = "$src\out\runtime-build\profile\" + (($src -replace ':', '~') -replace '/', '\')
New-Item -ItemType Directory -Force -Path $pgoDir | Out-Null
foreach ($g in Get-ChildItem -LiteralPath "$kit\pgo" -Filter *.gcda) {
    Copy-Item -LiteralPath $g.FullName -Destination "$pgoDir\out#runtime-build#obj#$($g.Name)"
}
Push-Location $src
try {
    Native { & powershell -NoProfile -ExecutionPolicy Bypass -File "$src\tools\build_runtime.ps1" -Profile use 2>&1 | Out-Null }
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath "$src\out\runtime-build\saturnwin.exe")) {
        Write-Host 'The optimized build did not match this compiler; building the standard version instead.' -ForegroundColor Yellow
        Remove-Item -LiteralPath "$src\out\runtime-build" -Recurse -Force -ErrorAction SilentlyContinue
        Native { & powershell -NoProfile -ExecutionPolicy Bypass -File "$src\tools\build_runtime.ps1" -Profile off 2>&1 | Select-Object -Last 3 | ForEach-Object { "$_" } }
    } else { Write-Host 'Optimized (PGO) build OK.' }
} finally { Pop-Location }
if (-not (Test-Path -LiteralPath "$src\out\runtime-build\saturnwin.exe")) { Fail "The runtime did not build. See $Data\setup.log." }

# ---------------------------------------------------------------- install
Step 'Installing'
New-Item -ItemType Directory -Force -Path "$runtime\shaders" | Out-Null
Copy-Item -LiteralPath "$src\out\runtime-build\saturnwin.exe" -Destination $runtime -Force
Copy-Item -LiteralPath $chk -Destination $runtime -Force
Copy-Item -Path "$src\runner\shaders\*.spv" -Destination "$runtime\shaders" -Force
Install-RuntimeDlls
Set-Content -LiteralPath $stamp -Value $KitVersion
Invoke-Movies
Write-Host ''
Write-Host 'Setup complete. Starting Baroque...' -ForegroundColor Green
Stop-Transcript | Out-Null
exit 0
