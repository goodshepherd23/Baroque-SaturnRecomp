#!/usr/bin/env python3
"""Baroque (SaturnRecomp) setup for Linux.

Wine and Proton have no working PowerShell, so setup.ps1 cannot run there. This
does the same job natively: it builds the Windows runtime on this PC from the
author's public source, with the Baroque fixes applied, and points it at YOUR
disc and BIOS. Baroque.exe then runs it through Proton. Nothing from
SaturnRecomp, the BIOS or the game is shipped in this kit.

Needs an x86-64 PC, glibc 2.34 or newer (any distro since 2022) and Python 3.8 or
newer, nothing else: no root, no packages, no compiler. Everything it downloads is pinned (by SHA-256, or by commit for the
SaturnRecomp source, as in setup.ps1) and goes in tools/ and build/ in the data
folder.

Run by prepare-linux.sh. Prints "progress <0-1> <text>" lines, and on a file
that is wrong "wrong-input <disc|bios> <reason>", as RecompLauncher expects.
"""
import argparse
import concurrent.futures
import hashlib
import http.client
import os
import platform
import re
import shutil
import struct
import subprocess
import sys
import tarfile
import time
import urllib.request
import zipfile
import zlib
try:
    import lzma
except ImportError:   # some self-built Pythons
    lzma = None

SATURN_COMMIT = '26c9715e5493054b8a205aa31d73d8f125fdd8f5'
SATURN_URL = 'https://codeload.github.com/sonsegajp/SaturnRecomp/zip/' + SATURN_COMMIT
CHDR_URL = 'https://codeload.github.com/rtissera/libchdr/zip/'
# pl_mpeg (MIT, one header) decodes the cleaned-up movies inside the runtime.
PLMPEG_URL = 'https://raw.githubusercontent.com/phoboslab/pl_mpeg/c871f2be022ece7ef4f64230b4fb8e1fb9eb6023/pl_mpeg.h'
PLMPEG_SHA256 = '3a8cb30c83c2a1147719c30fe0c8b93da2987aa43140077c575b39aaa75fc2c9'

# name: (url, sha256, the folder inside the archive)
DOWNLOADS = {
    'gcc': ('https://github.com/xpack-dev-tools/mingw-w64-gcc-xpack/releases/download/v15.2.0-2/'
            'xpack-mingw-w64-gcc-15.2.0-2-linux-x64.tar.gz',
            'daf373cbea59bb04cc610cdc26ef98828eb5c5eee3407d448d3b26272fa816d5', 'xpack-mingw-w64-gcc-15.2.0-2'),
    'glslang': ('https://github.com/KhronosGroup/glslang/releases/download/16.7.0/'
                'glslang-16.7.0-linux-x86_64-release.tar.gz',
                'd0b5b4e5c49555481787cbe609dc1852e5b3c2c077d2ff2c1c1286f2d8697b9c', None),
    'sdl2': ('https://github.com/libsdl-org/SDL/releases/download/release-2.32.10/SDL2-devel-2.32.10-mingw.tar.gz',
             '83a5d74012311edc3c0d40ea6faecbe57ad692aa033fa5dc273cc937e3938ff2', 'SDL2-2.32.10'),
    'vulkan': ('https://codeload.github.com/KhronosGroup/Vulkan-Headers/tar.gz/refs/tags/vulkan-sdk-1.4.363.0',
               '4a078be12bef21cfebc09d878b77a63cff9d68f899254a0b00d0e37ef73e7f7e', None),
    'zlib': ('https://github.com/madler/zlib/releases/download/v1.3.1/zlib-1.3.1.tar.gz',
             '9a93b2b7dfdac77ceba5a558a580e74667dd6fede4585b91eefb60f03b72df23', 'zlib-1.3.1'),
    'zstd': ('https://github.com/facebook/zstd/releases/download/v1.5.7/zstd-1.5.7.tar.gz',
             'eb33e51f49a15e023950cd7825ca74a4a2b43db8354825ac24fc1b7ee09e6fa3', 'zstd-1.5.7'),
}
# The hot loops, built with a speed profile (pgo-linux/, recorded with the compiler above playing the game).
PROFILED = ('sh2_interp', 'm68k', 'scsp', 'scsp_dsp')


class SetupError(Exception):
    pass


class WrongInput(SetupError):
    def __init__(self, which, reason):
        super().__init__(reason)
        self.which = which


def progress(p, text):
    print('progress %.2f %s' % (p, text), flush=True)


def say(text):
    print(text, flush=True)


# ---------------------------------------------------------------- downloads
def sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for block in iter(lambda: f.read(1 << 20), b''):
            h.update(block)
    return h.hexdigest()


def download(url, dest, digest=None):
    """Fetches url to dest, checked against digest when there is one."""
    part = dest + '.part'
    for attempt in range(1, 4):
        try:
            req = urllib.request.Request(url, headers={'User-Agent': 'Baroque-SaturnRecomp-setup'})
            with urllib.request.urlopen(req, timeout=60) as r, open(part, 'wb') as f:
                want = r.headers.get('Content-Length')
                shutil.copyfileobj(r, f, 1 << 20)
            if want and os.path.getsize(part) != int(want):
                raise OSError('the download stopped early')
            if digest and sha256(part) != digest:
                raise OSError('the download failed its checksum')
            os.replace(part, dest)
            return
        except (OSError, http.client.HTTPException) as e:   # URLError and timeouts are OSErrors
            if os.path.exists(part):
                os.remove(part)
            if attempt == 3:
                raise SetupError('Could not download %s: %s. Check your internet connection and try again.' % (url, e))
            time.sleep(2 * attempt)


def extract_tar(archive, to):
    with tarfile.open(archive) as t:
        if hasattr(tarfile, 'tar_filter'):
            t.extractall(to, filter='tar')
        else:
            t.extractall(to)


def fetch(name, tools):
    """The unpacked download, fetched once and kept in tools/."""
    url, digest, top = DOWNLOADS[name]
    home = os.path.join(tools, 'linux-' + name)
    mark = os.path.join(home, '.sha256')
    if not (os.path.isfile(mark) and open(mark).read() == digest):
        shutil.rmtree(home, ignore_errors=True)
        os.makedirs(home)
        archive = os.path.join(home, 'download')
        download(url, archive, digest)
        extract_tar(archive, home)
        os.remove(archive)
        with open(mark, 'w') as f:
            f.write(digest)
    if top is None:
        dirs = [d for d in os.listdir(home) if os.path.isdir(os.path.join(home, d))]
        top = dirs[0] if len(dirs) == 1 else ''
    return os.path.join(home, top)


# ---------------------------------------------------------------- patches
def apply_patch(tree, patch):
    """Applies a unified diff strictly: every hunk must match, at its line or nearby.
    A file with Windows line endings keeps them (the patches have Unix ones)."""
    with open(patch, 'rb') as f:
        lines = f.read().split(b'\n')
    i, name = 0, os.path.basename(patch)
    while i < len(lines):
        if not (lines[i].startswith(b'--- ') and i + 1 < len(lines) and lines[i + 1].startswith(b'+++ ')):
            i += 1
            continue
        old, new = (lines[i + k][4:].split(b'\t')[0].decode() for k in (0, 1))
        i += 2
        rel = (old if new == '/dev/null' else new).split('/', 1)[1]
        path = os.path.join(tree, rel)
        if old == '/dev/null':
            if os.path.exists(path):
                raise SetupError('Patch %s did not apply: %s already exists.' % (name, rel))
            text, crlf = [], False
        else:
            with open(path, 'rb') as f:
                body = f.read()
            crlf = b'\r\n' in body
            text = (body.replace(b'\r\n', b'\n') if crlf else body).split(b'\n')
        offset = 0
        while i < len(lines) and lines[i].startswith(b'@@ '):
            m = re.match(rb'@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@', lines[i])
            start, n_old, n_new = int(m.group(1)), int(m.group(2) or 1), int(m.group(4) or 1)
            i += 1
            before, after = [], []
            while len(before) < n_old or len(after) < n_new:
                tag, body = lines[i][:1], lines[i][1:]
                if tag in (b' ', b''):
                    before.append(body)
                    after.append(body)
                elif tag == b'-':
                    before.append(body)
                elif tag == b'+':
                    after.append(body)
                elif tag != b'\\':
                    raise SetupError('Patch %s is damaged.' % name)
                i += 1
            no_eol = i < len(lines) and lines[i].startswith(b'\\')
            if no_eol:
                i += 1
            at = (start - 1 if n_old else start) + offset
            for shift in sorted(range(-200, 201), key=abs):
                k = at + shift
                if k >= 0 and text[k:k + n_old] == before:
                    break
            else:
                raise SetupError('Patch %s did not apply to %s.' % (name, rel))
            text[k:k + n_old] = after
            offset += shift + n_new - n_old
            if old == '/dev/null' and not no_eol:
                text.append(b'')
        if new == '/dev/null':
            os.remove(path)
            continue
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'wb') as f:
            f.write((b'\r\n' if crlf else b'\n').join(text))


# ---------------------------------------------------------------- the player's files
def read_cue(path):
    """Cue sheets come as UTF-8 (with or without a byte-order mark), UTF-16 or an ANSI code page."""
    with open(path, 'rb') as f:
        b = f.read(1 << 20)
    if b[:2] in (b'\xff\xfe', b'\xfe\xff'):
        return b.decode('utf-16', 'replace')
    try:
        return b.decode('utf-8-sig')
    except UnicodeDecodeError:
        return b.decode('cp1252', 'replace')


def beside(folder, name):
    """The file called name in folder, whatever its case (Wine ignores case too), or None."""
    name = name.replace('\\', '/')
    path = os.path.join(folder, name)
    if os.path.isfile(path):
        return path
    folder, name = os.path.split(path)
    try:
        for f in os.listdir(folder):
            if f.lower() == name.lower() and os.path.isfile(os.path.join(folder, f)):
                return os.path.join(folder, f)
    except OSError:
        pass
    return None


def check_header(path, raw):
    with open(path, 'rb') as f:
        f.seek(16 if raw else 0)
        head = f.read(64)
    check_ip(head)


def check_ip(head):
    if not head.startswith(b'SEGA SEGASATURN'):
        raise WrongInput('disc', 'This is not a Sega Saturn disc image.')
    if head[0x20:0x28] != b'T-33901G':
        raise WrongInput('disc', 'This disc is %s, not Baroque (T-33901G).' % head[0x20:0x2a].decode('ascii', 'replace').strip())


def check_cue(cue):
    text = read_cue(cue)
    files = [m.group(1) or m.group(2) for m in re.finditer(
        r'^[ \t]*FILE[ \t]+(?:"([^"\r\n]+)"|(\S[^\r\n]*?))[ \t]+(?:BINARY|MOTOROLA)[ \t]*\r?$', text, re.M | re.I)]
    if not files:
        raise WrongInput('disc', 'No valid FILE entries found in %s.' % os.path.basename(cue))
    found = []
    for name in files:
        path = beside(os.path.dirname(cue), name)
        if not path:
            raise WrongInput('disc', 'The cue sheet names a file that is not beside it: %s' % name)
        found.append(path)
    check_header(found[0], re.search(r'MODE[12]/2352', text, re.I) is not None)


def check_chd(path):
    """What chdcheck.exe checks on Windows: a raw CD image of this game. True if it could be read in full."""
    def bad(why):
        return WrongInput('disc', 'That CHD is not a Sega Saturn disc image (%s).' % why)
    size = os.path.getsize(path)
    with open(path, 'rb') as f:
        head = f.read(124)
        if head[:8] != b'MComprHD':
            raise bad('it is not a CHD file')
        if len(head) < 124 or struct.unpack('>I', head[12:16])[0] != 5:
            return False   # an older CHD version: the game reads those, this check does not
        codecs = [head[k:k + 4] for k in range(16, 32, 4)]
        mapoffset, meta = struct.unpack('>QQ', head[40:56])
        hunk, unit = struct.unpack('>II', head[56:64])
        if unit != 2448 or not hunk or hunk % 2448:
            raise bad('it is not a CD image')
        tracks = 0
        for _ in range(500):   # a linked list of tags
            if not meta or meta + 16 > size:
                break
            f.seek(meta)
            tag, length, meta = struct.unpack('>4sIQ', f.read(16))
            if tag in (b'CHT2', b'CHTR'):
                tracks += 1
                kind = re.search(rb'TYPE:(\S+)', f.read(length & 0xffffff))
                kind = kind.group(1).decode('ascii', 'replace') if kind else '?'
                if kind not in ('AUDIO', 'MODE1_RAW', 'MODE2_RAW'):
                    raise bad('the CHD has a %s track; only raw (2352-byte) CD images are supported' % kind)
        if not tracks:
            raise bad('it holds no CD track metadata')
        # The first hunk is the first thing stored; its place is in the map.
        f.seek(mapoffset)
        place = f.read(16)
        if codecs[0] == b'\0\0\0\0':   # not compressed: the map is hunk numbers
            f.seek(struct.unpack('>I', place[:4])[0] * hunk)
            check_ip(f.read(80)[16:])
            return True
        f.seek(int.from_bytes(place[4:10], 'big'))
        raw = f.read(hunk)
    start = (hunk // 2448 + 7) // 8                       # the list of sectors whose error codes are left out,
    start += 2 if hunk < 65536 else 3                     # then the length of the sector data
    for codec in codecs:
        try:
            if codec == b'cdzl':
                sector = zlib.decompressobj(-15).decompress(raw[start:], 80)
            elif codec == b'cdlz' and lzma:
                sector = lzma.LZMADecompressor(lzma.FORMAT_RAW, None, [
                    {'id': lzma.FILTER_LZMA1, 'dict_size': 1 << 26, 'lc': 3, 'lp': 0, 'pb': 2}]).decompress(raw[start:], 80)
            else:
                continue
        except (zlib.error, lzma.LZMAError if lzma else zlib.error):
            continue
        if sector[16:].startswith(b'SEGA SEGASATURN'):
            check_ip(sector[16:])
            return True
    return False


def use_disc(disc, data):
    """Checks the disc and returns the path to write in game.toml."""
    if not os.path.isfile(disc):
        raise WrongInput('disc', 'The disc image is missing.')
    ext = os.path.splitext(disc)[1].lower()
    if ext == '.cue':
        check_cue(disc)
    elif ext == '.chd':
        if not check_chd(disc):
            say('Could not check that this CHD is Baroque (T-33901G). Going on with it.')
    elif ext == '.iso':   # a plain 2048-byte-sector image gets a one-track cue sheet
        check_header(disc, False)
        folder = os.path.join(data, 'disc')
        os.makedirs(folder, exist_ok=True)
        iso = os.path.join(folder, 'baroque-iso.iso')
        if not (os.path.exists(iso) and os.path.samefile(iso, disc)):
            if os.path.lexists(iso):
                os.remove(iso)
            try:
                os.link(os.path.realpath(disc), iso)
            except OSError:
                shutil.copyfile(disc, iso)
        disc = os.path.join(folder, 'baroque-iso.cue')
        with open(disc, 'w', newline='') as f:
            f.write('FILE "baroque-iso.iso" BINARY\r\n  TRACK 01 MODE1/2048\r\n    INDEX 01 00:00:00\r\n')
    else:
        raise WrongInput('disc', 'Pick a .cue, .chd or .iso disc image.')
    inside = os.path.relpath(disc, data)
    # Relative to game.toml inside the data folder; anywhere else, as Wine names it (Z: is /).
    toml = '../' + inside if not inside.startswith('..') else 'Z:' + disc
    if re.search(r'["\\*?<>|\x00-\x1f]', toml):
        raise WrongInput('disc', 'The disc\'s path has a character Wine cannot open (one of " \\ * ? < > |). Rename the file or folder.')
    return toml


# ---------------------------------------------------------------- build
class Build:
    def __init__(self, data, kit):
        self.data, self.kit = data, kit
        self.tools = os.path.join(data, 'tools')
        self.work = os.path.join(data, 'build')
        self.src = os.path.join(self.work, 'SaturnRecomp')
        self.out = os.path.join(self.src, 'out')
        self.log = open(os.path.join(data, 'setup.log'), 'a', encoding='utf-8')

    def run(self, cmd, what):
        p = subprocess.run(cmd, cwd=self.src, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                           universal_newlines=True, errors='replace')
        self.log.write('$ %s\n%s' % (' '.join(cmd), p.stdout))
        self.log.flush()
        if p.returncode:
            say(p.stdout[-1500:])
            raise SetupError('%s failed. The details are in %s' % (what, self.log.name))

    def source(self):
        progress(0.35, 'Getting the SaturnRecomp source')
        shutil.rmtree(self.src, ignore_errors=True)
        archive = os.path.join(self.work, 'SaturnRecomp.zip')
        download(SATURN_URL, archive)
        try:
            with zipfile.ZipFile(archive) as z:
                z.extractall(self.work)
        except zipfile.BadZipFile:
            raise SetupError('The SaturnRecomp download is damaged. Try again.')
        os.remove(archive)
        os.rename(os.path.join(self.work, 'SaturnRecomp-' + SATURN_COMMIT), self.src)
        patches = os.path.join(self.kit, 'patches')
        for p in sorted(os.listdir(patches)):
            if p.endswith('.patch'):
                apply_patch(self.src, os.path.join(patches, p))

    def libchdr(self):
        """libchdr for .chd images. kit/libchdr.sha256 pins its commit and every file used."""
        with open(os.path.join(self.kit, 'libchdr.sha256'), encoding='utf-8') as f:
            lines = f.read().splitlines()
        commit = re.search(r'@ ([0-9a-f]{40})', lines[0]).group(1)
        files = [(l[:64], l[66:].replace('\\', '/')) for l in lines if re.match(r'[0-9a-f]{64}  ', l)]
        archive = os.path.join(self.work, 'libchdr.zip')
        download(CHDR_URL + commit, archive)
        to = os.path.join(self.src, 'external', 'libchdr')
        with zipfile.ZipFile(archive) as z:
            top = z.namelist()[0].split('/')[0]
            for digest, name in files:
                body = z.read('%s/%s' % (top, name))
                if hashlib.sha256(body).hexdigest() != digest:
                    raise SetupError('libchdr failed its checksum: ' + name)
                path = os.path.join(to, name)
                os.makedirs(os.path.dirname(path), exist_ok=True)
                with open(path, 'wb') as f:
                    f.write(body)
        os.remove(archive)

    def pl_mpeg(self):
        to = os.path.join(self.src, 'external', 'pl_mpeg', 'pl_mpeg.h')
        os.makedirs(os.path.dirname(to), exist_ok=True)
        download(PLMPEG_URL, to)
        with open(to, 'rb') as f:
            if hashlib.sha256(f.read()).hexdigest() != PLMPEG_SHA256:
                raise SetupError('pl_mpeg failed its checksum.')

    def build(self):
        progress(0.05, 'Getting the compiler (the biggest download)')
        prefix = os.path.join(fetch('gcc', self.tools), 'bin', 'x86_64-w64-mingw32-')
        cc = prefix + 'gcc'
        progress(0.28, 'Getting the libraries')
        glslang, sdl, vulkan, zlib, zstd = (fetch(n, self.tools) for n in ('glslang', 'sdl2', 'vulkan', 'zlib', 'zstd'))
        sdl = os.path.join(sdl, 'x86_64-w64-mingw32')
        self.source()
        self.libchdr()
        self.pl_mpeg()

        progress(0.45, 'Compiling the shaders')
        shaders = os.path.join(self.src, 'runner', 'shaders')
        for s in ('vdp1.comp', 'vdp2.comp', 'postprocess.comp', 'game_overlay.vert', 'game_overlay.frag'):
            s = os.path.join(shaders, s)
            self.run([os.path.join(glslang, 'bin', 'glslang'), '-V', s, '-o', s + '.spv'], 'Compiling the shaders')

        # An import library for the system's vulkan-1.dll (Wine's own), made from the headers' function list.
        obj = os.path.join(self.out, 'obj')
        os.makedirs(obj, exist_ok=True)
        with open(os.path.join(vulkan, 'include', 'vulkan', 'vulkan_core.h'), encoding='utf-8') as f:
            names = sorted(set(re.findall(r'VKAPI_CALL (vk\w+)\(', f.read())))
        with open(os.path.join(obj, 'vulkan-1.def'), 'w') as f:
            f.write('LIBRARY vulkan-1.dll\nEXPORTS\n' + '\n'.join(names) + '\n')
        self.run([prefix + 'dlltool', '-d', obj + '/vulkan-1.def', '-l', obj + '/libvulkan-1.a'], 'Making the Vulkan library')

        # The same sources and flags as tools/build_runtime.ps1, plus one. This GCC (15.2) can place 32-byte AVX
        # values on Windows' 16-byte aligned stack and then use instructions that crash there: changing any
        # setting in the game did (issue #16). This makes the assembler write the unaligned forms instead.
        flags = ['-O3', '-march=native', '-mtune=native', '-std=c11', '-flto', '-Wa,-muse-unaligned-vector-move',
                 '-Irunner/include', '-Irecompiler/include', '-Iexternal/sh2-recomp-core/common', '-Iexternal/pl_mpeg',
                 '-DDISC_WITH_CHD', '-DCHDR_SYSTEM_ZLIB', '-DCHDR_SYSTEM_ZSTD', '-DWANT_RAW_DATA_SECTOR=1',
                 '-DWANT_SUBCODE=1', '-DVERIFY_BLOCK_CRC=1', '-Iexternal/libchdr/include',
                 '-Iexternal/libchdr/deps/lzma-26.02/include', '-I' + zlib, '-I' + os.path.join(zstd, 'lib'),
                 '-I' + os.path.join(sdl, 'include'), '-I' + os.path.join(sdl, 'include', 'SDL2'),
                 '-I' + os.path.join(vulkan, 'include')]
        sources = ['runner/src/%s.c' % n for n in (
            'bus scu_dsp sh2_interp bios cdblock vdp1 debugview vdp2 m68k m68k_bus scsp scsp_dsp sound png smpc '
            'window vulkan_renderer runtime_settings game_overlay game_overlay_vk movie_replace').split()]
        sources += ['recompiler/src/disc.c', 'recompiler/src/game_config.c', 'recompiler/src/disc_chd.c',
                    'external/sh2-recomp-core/common/sh2_decoder.c', 'external/libchdr/deps/lzma-26.02/src/LzmaDec.c']
        chd = os.path.join(self.src, 'external', 'libchdr', 'src')
        sources += ['external/libchdr/src/' + n for n in sorted(os.listdir(chd)) if n.endswith('.c')]
        lib = [os.path.join(zlib, n + '.c') for n in 'adler32 crc32 inffast inflate inftrees zutil'.split()]
        for d in ('common', 'decompress'):
            d = os.path.join(zstd, 'lib', d)
            lib += [os.path.join(d, n) for n in sorted(os.listdir(d)) if n.endswith('.c')]

        # GCC looks a profile up by the object's full path, below the folder it is given.
        pgo = os.path.join(self.out, 'pgo')
        use = ['-fprofile-use=' + pgo, '-fprofile-correction', '-Wno-error=coverage-mismatch']
        jobs = []
        for n, s in enumerate(sources + lib):
            name = os.path.splitext(os.path.basename(s))[0]
            o = '%s/%02d_%s.o' % (obj, n, name)
            own = [] if s in sources else ['-DZSTD_DISABLE_ASM', '-DZSTD_LEGACY_SUPPORT=0']
            if name in PROFILED:
                to = pgo + o[:-2] + '.gcda'
                os.makedirs(os.path.dirname(to), exist_ok=True)
                shutil.copyfile(os.path.join(self.kit, 'pgo-linux', name + '.gcda'), to)
                own += use
            jobs.append((o, [cc] + flags + own + ['-c', s, '-o', o]))
        progress(0.5, 'Building the runtime')
        with concurrent.futures.ThreadPoolExecutor(os.cpu_count() or 2) as pool:
            todo = [pool.submit(self.run, cmd, 'Building the runtime') for _, cmd in jobs]
            for n, t in enumerate(concurrent.futures.as_completed(todo), 1):
                t.result()
                progress(0.5 + 0.35 * n / len(todo), 'Building the runtime (%d of %d)' % (n, len(todo)))
        progress(0.86, 'Linking the runtime')
        exe = os.path.join(self.out, 'saturnwin.exe')
        self.run([cc] + flags + ['-Wl,--stack,67108864'] + [o for o, _ in jobs] +
                 ['-static-libgcc', '-L' + obj, '-L' + os.path.join(sdl, 'lib'), '-lmingw32', '-lSDL2main', '-lSDL2',
                  '-lvulkan-1', '-o', exe], 'Linking the runtime')

        progress(0.97, 'Installing')
        runtime = os.path.join(self.data, 'runtime')
        os.makedirs(os.path.join(runtime, 'shaders'), exist_ok=True)
        if os.path.exists(os.path.join(runtime, '.kit-version')):   # until here the old runtime still plays
            os.remove(os.path.join(runtime, '.kit-version'))
        for n in os.listdir(shaders):
            if n.endswith('.spv'):
                shutil.copyfile(os.path.join(shaders, n), os.path.join(runtime, 'shaders', n))
        shutil.copyfile(os.path.join(sdl, 'bin', 'SDL2.dll'), os.path.join(runtime, 'SDL2.dll'))
        shutil.copyfile(exe, os.path.join(runtime, 'saturnwin.exe'))


def text_of(path):
    try:
        with open(path, encoding='utf-8') as f:
            return f.read().strip()
    except OSError:
        return ''


def setup(a):
    kit = os.path.dirname(os.path.abspath(__file__))
    root = os.path.dirname(kit)
    # Baroque.exe looks in the same places: RecompLauncher's folder, or the app folder with portable.txt.
    data = os.path.abspath(a.data or os.environ.get('RECOMPLAUNCHER_DATA') or root)
    if data == root:
        open(os.path.join(root, 'portable.txt'), 'a').close()
    bios = os.path.join(data, 'bios', 'saturn.bin')
    game = os.path.join(data, 'game')
    runtime = os.path.join(data, 'runtime')
    stamp = os.path.join(runtime, '.kit-version')
    version = text_of(os.path.join(kit, 'runtime-version.txt'))

    progress(0.01, 'Checking the BIOS and disc')
    if not os.path.isfile(a.bios):
        raise WrongInput('bios', 'The BIOS file is missing.')
    if os.path.getsize(a.bios) != 524288:
        raise WrongInput('bios', 'That BIOS is not 512 KB. Pick a Sega Saturn BIOS dump (.bin).')
    for d in ('bios', 'game', 'runtime', 'tools', 'build'):
        os.makedirs(os.path.join(data, d), exist_ok=True)
    disc = use_disc(os.path.abspath(a.disc), data)

    if a.rebuild or text_of(stamp) != version or not os.path.isfile(os.path.join(runtime, 'saturnwin.exe')):
        if platform.machine() not in ('x86_64', 'AMD64'):
            raise SetupError('This needs a 64-bit Intel or AMD PC (this one is %s).' % platform.machine())
        libc, libc_version = platform.libc_ver()
        if libc != 'glibc' or [int(n) for n in re.findall(r'\d+', libc_version)[:2]] < [2, 34]:
            raise SetupError('This needs a Linux system with glibc 2.34 or newer, such as Ubuntu 22.04, Debian 12 or SteamOS '
                             '(this one has %s).' % (' '.join((libc, libc_version)).strip() or 'another C library'))
        Build(data, kit).build()
        with open(stamp, 'w') as f:
            f.write(version + '\n')

    if not (os.path.exists(bios) and os.path.samefile(bios, a.bios)):
        shutil.copyfile(a.bios, bios)
    with open(os.path.join(kit, 'game', 'game.toml.in'), encoding='utf-8') as f:
        toml = f.read().replace('@DISC@', disc)
    with open(os.path.join(game, 'game.toml'), 'w', encoding='utf-8', newline='') as f:
        f.write(toml)
    for name, to in (('cheats.txt', game), ('console.bin', game), ('settings.ini', data)):
        if not os.path.exists(os.path.join(to, name)):
            shutil.copyfile(os.path.join(kit, 'game', name), os.path.join(to, name))
    try:
        movies(kit, data, os.path.abspath(a.disc))
    except Exception as e:  # optional: never keeps the game from starting
        say('The movies could not be cleaned up (%s); the game shows its own.' % e)
    progress(1, 'Ready')


def movies(kit, data, disc):
    """Cleaned-up movies (optional): an MPEG-1 copy of every movie, made with this system's ffmpeg.
    Without ffmpeg, or with a .chd, the game shows its own movies."""
    out = os.path.join(data, 'movies')
    script = os.path.join(kit, 'movies.py')
    with open(script, 'rb') as f:
        want = hashlib.sha256(f.read()).hexdigest() + ' ' + disc
    if text_of(os.path.join(out, '.made')) == want:
        return
    ffmpeg = shutil.which('ffmpeg')
    if disc.lower().endswith('.chd'):
        say('Cleaned-up movies are made from a .cue or .iso disc image; with a .chd the game shows its own movies.')
        return
    if not ffmpeg or not shutil.which('ffprobe'):
        say('ffmpeg is not installed, so the game shows its own movies. Install ffmpeg and run setup again '
            'for the cleaned-up movies.')
        return
    progress(0.98, 'Cleaning up the movies (a couple of minutes)')
    p = subprocess.run([sys.executable, '-I', script, '--out', out, '--ext', 'CAK', '--ffmpeg', ffmpeg, '--disc', disc])
    if p.returncode == 0:
        with open(os.path.join(out, '.made'), 'w', encoding='utf-8') as f:
            f.write(want + '\n')
    else:
        say('Some movies could not be cleaned up; those show as the original. Setup tries again next time.')


def main():
    p = argparse.ArgumentParser(description='Sets up Baroque (SaturnRecomp) on Linux.')
    # The single-dash spellings are the ones recomplauncher.json passes to both systems' setup steps.
    p.add_argument('--disc', '-Disc', required=True, help='your Baroque (Japan) disc: .cue, .chd or .iso')
    p.add_argument('--bios', '-Bios', required=True, help='your Sega Saturn BIOS (512 KB)')
    p.add_argument('--data', help='the data folder (default: the one RecompLauncher gives, else the app folder)')
    p.add_argument('-Install', help=argparse.SUPPRESS)
    p.add_argument('-Local', help=argparse.SUPPRESS)
    p.add_argument('--rebuild', action='store_true', help='build the runtime again')
    try:
        setup(p.parse_args())
    except WrongInput as e:
        say('wrong-input %s %s' % (e.which, e))
        say(str(e))
        return 1
    except SetupError as e:
        say(str(e))
        return 1
    except OSError as e:
        say('Setup could not read or write a file: %s' % e)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
