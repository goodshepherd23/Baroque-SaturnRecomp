"""Cleaned-up movies for SaturnRecomp.

Reads the movies straight from your own disc images, and for each one writes, into --out:
  <id>.fp   a tiny fingerprint of every original frame (the runtime matches the frame the game draws)
  <id>.mpg  a cleaned copy: denoised, deblocked, debanded and upscaled 2x, as high-quality MPEG-1
  movies.txt  the index the runtime loads.
Movies are keyed by content (SHA-1), so a movie that appears on several discs or under several names is made
once. Anything that fails is left out; the game then shows its own decode of that movie.

    python movies.py --out DIR --ext AVI --disc "game.cue" [--disc "disc2.cue" ...] [--ffmpeg ffmpeg.exe]

A disc may be a .cue (MODE1/2352 or MODE1/2048 data track 1) or an .iso (2048-byte sectors).
"""
import argparse
import concurrent.futures
import hashlib
import os
import re
import shutil
import struct
import subprocess
import sys

VERSION = 1              # bump when the fingerprint or the encode changes; every movie is then made again
FP_W, FP_H = 12, 8       # must match MOVIE_FP_W / MOVIE_FP_H in runner/include/movie_replace.h
FP_BYTES = FP_W * FP_H * 3
SCALE = 2

# Per codec: TrueMotion 1 smears and bands (predictive, no blocks); Cinepak is 4x4 vector-quantised.
CLEAN = {
    'truemotion1': 'hqdn3d=1.5:1.5:3:3,scale={w}:{h}:flags=lanczos,gradfun=1.5:16',
    'cinepak': 'hqdn3d=2:1.5:3:3,deblock=filter=weak:block=4,scale={w}:{h}:flags=lanczos,gradfun=1.5:16',
}
DEFAULT_CLEAN = 'hqdn3d=1.5:1.5:3:3,scale={w}:{h}:flags=lanczos,gradfun=1.5:16'
ENCODE = ['-c:v', 'mpeg1video', '-q:v', '3', '-g', '30', '-bf', '0', '-mbd', 'rd', '-trellis', '2', '-f', 'mpeg']
SETTINGS = f'v{VERSION} fp{FP_W}x{FP_H} x{SCALE} ' + ' '.join(ENCODE) + ' ' + repr(sorted(CLEAN.items()))
STAMP = hashlib.sha1(SETTINGS.encode()).hexdigest()[:12]


def say(msg):
    print(msg, flush=True)


def data_track(path):
    """(image file, sector size) of the disc's first data track."""
    if path.lower().endswith('.iso'):
        return path, 2048
    text = open(path, encoding='utf-8', errors='replace').read()
    m = re.search(r'^\s*FILE\s+(?:"([^"]+)"|(\S+))\s+\S+\s*$\s*TRACK\s+\d+\s+MODE1/(2352|2048)', text, re.M | re.I)
    if not m:
        raise ValueError(f'no MODE1 data track in {path}')
    img = os.path.join(os.path.dirname(os.path.abspath(path)), m.group(1) or m.group(2))
    return img, int(m.group(3))


def iso_root(img, ss):
    """Root directory of an ISO9660 image: {name: (lba, size)}."""
    off = 16 if ss == 2352 else 0

    def sec(n):
        img.seek(n * ss + off)
        return img.read(2048)
    pvd = sec(16)
    if pvd[1:6] != b'CD001':
        raise ValueError('not an ISO9660 data track')
    lba, size = struct.unpack('<I', pvd[158:162])[0], struct.unpack('<I', pvd[166:170])[0]
    data = b''.join(sec(lba + i) for i in range((size + 2047) // 2048))
    out, i = {}, 0
    while i < len(data):
        ln = data[i]
        if ln == 0:
            i = (i // 2048 + 1) * 2048
            continue
        name = data[i + 33:i + 33 + data[i + 32]].decode('latin1').split(';')[0]
        if name not in ('\0', '\1') and not data[i + 25] & 2:
            out[name] = (struct.unpack('<I', data[i + 2:i + 6])[0], struct.unpack('<I', data[i + 10:i + 14])[0])
        i += ln
    return out


def read_file(img, ss, lba, size):
    off = 16 if ss == 2352 else 0
    buf = bytearray()
    for i in range((size + 2047) // 2048):
        img.seek((lba + i) * ss + off)
        buf += img.read(2048)
    return bytes(buf[:size])


def probe(ffprobe, path):
    r = subprocess.run([ffprobe, '-v', 'error', '-select_streams', 'v:0', '-show_entries',
                        'stream=codec_name,width,height', '-of', 'csv=p=0', path], capture_output=True, text=True)
    parts = r.stdout.strip().split(',')
    if r.returncode or len(parts) < 3:
        raise RuntimeError('ffprobe could not read the movie')
    return parts[0], int(parts[1]), int(parts[2])


def count_pictures(ffprobe, path):
    r = subprocess.run([ffprobe, '-v', 'error', '-select_streams', 'v:0', '-count_packets', '-show_entries',
                        'stream=nb_read_packets', '-of', 'csv=p=0', path], capture_output=True, text=True)
    return int(r.stdout.strip().split(',')[0]) if r.returncode == 0 and r.stdout.strip() else -1


def make_one(ffmpeg, ffprobe, src, out, mid):
    """Fingerprint and cleaned copy of one movie. Returns the movies.txt line."""
    codec, w, h = probe(ffprobe, src)
    # Fingerprint: the decoded frame in the Saturn's 15-bit colour, area-averaged to FP_W x FP_H.
    # Every decoded frame once: -fps_mode since ffmpeg 5.1, -vsync before it (Ubuntu 22.04 has 4.4).
    for keep in (['-fps_mode', 'passthrough'], ['-vsync', 'passthrough']):
        r = subprocess.run([ffmpeg, '-v', 'error', '-i', src, '-an'] + keep + ['-vf',
                            f'format=rgb555le,scale={FP_W}:{FP_H}:flags=area,format=rgb24',
                            '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'], capture_output=True)
        if r.returncode == 0:
            break
    fp = r.stdout
    if r.returncode or not fp or len(fp) % FP_BYTES:
        raise RuntimeError('ffmpeg could not decode the movie')
    frames = len(fp) // FP_BYTES
    ow, oh = w * SCALE, h * SCALE
    vf = CLEAN.get(codec, DEFAULT_CLEAN).format(w=ow, h=oh)
    tmp = os.path.join(out, mid + '.mpg.part')
    # One MPEG-1 picture per original frame, numbered at 30 per second (MPEG-1 has no 15 fps).
    # The rate goes on the input: an output rate would make ffmpeg duplicate a picture.
    try:
        r = subprocess.run([ffmpeg, '-v', 'error', '-y', '-r', '30', '-i', src, '-an', '-vf', vf] + ENCODE + [tmp],
                           capture_output=True, text=True)
        if r.returncode:
            raise RuntimeError('ffmpeg could not encode the movie: ' + r.stderr.strip()[-300:])
        got = count_pictures(ffprobe, tmp)
        if got != frames:
            raise RuntimeError(f'the cleaned copy has {got} pictures, the original {frames}')
        with open(os.path.join(out, mid + '.fp'), 'wb') as f:
            f.write(fp)
        os.replace(tmp, os.path.join(out, mid + '.mpg'))
    except BaseException:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise
    return f'{mid} {w} {h} {frames} {ow} {oh}'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', required=True)
    ap.add_argument('--ext', required=True, help='movie file extension on the disc, e.g. AVI or CAK')
    ap.add_argument('--disc', action='append', required=True)
    ap.add_argument('--ffmpeg', default='ffmpeg')
    ap.add_argument('--ffprobe', default='')
    ap.add_argument('--jobs', type=int, default=max(1, min(8, (os.cpu_count() or 2) // 2)))
    a = ap.parse_args()
    ffprobe = a.ffprobe or os.path.join(os.path.dirname(a.ffmpeg), 'ffprobe' + os.path.splitext(a.ffmpeg)[1])
    if not os.path.dirname(a.ffmpeg):
        ffprobe = a.ffprobe or 'ffprobe'
    for tool in (a.ffmpeg, ffprobe):
        if not shutil.which(tool) and not os.path.isfile(tool):
            say(f'ERROR: {tool} not found')
            return 1
    os.makedirs(a.out, exist_ok=True)
    work = os.path.join(a.out, 'work')
    os.makedirs(work, exist_ok=True)

    # What was made before, with the same settings, is kept.
    index, header = {}, f'# movies {STAMP}'
    try:
        lines = open(os.path.join(a.out, 'movies.txt'), encoding='utf-8').read().splitlines()
        if lines and lines[0] == header:
            for ln in lines[1:]:
                p = ln.split()
                if len(p) == 6 and all(os.path.isfile(os.path.join(a.out, p[0] + e)) for e in ('.fp', '.mpg')):
                    index[p[0]] = ln
    except OSError:
        pass

    todo, seen, skipped = [], set(), 0
    ext = '.' + a.ext.upper().lstrip('.')
    for disc in a.disc:
        if not disc:
            continue
        try:
            path, ss = data_track(disc)
            with open(path, 'rb') as img:
                for name, (lba, size) in sorted(iso_root(img, ss).items()):
                    if not name.upper().endswith(ext) or size < 4096:
                        continue
                    data = read_file(img, ss, lba, size)
                    mid = hashlib.sha1(data).hexdigest()[:20]
                    if mid in seen:
                        continue
                    seen.add(mid)
                    if mid in index:
                        continue
                    src = os.path.join(work, mid + ext)
                    with open(src, 'wb') as f:
                        f.write(data)
                    todo.append((name, mid, src))
        except (OSError, ValueError) as e:
            say(f'Skipping the movies of {disc}: {e}')
            skipped += 1
    say(f'Movies: {len(seen)} found, {len(seen) - len(todo)} already made, {len(todo)} to make.')

    done, failed = 0, 0
    with concurrent.futures.ThreadPoolExecutor(a.jobs) as pool:
        jobs = {pool.submit(make_one, a.ffmpeg, ffprobe, src, a.out, mid): (name, mid, src) for name, mid, src in todo}
        for fut in concurrent.futures.as_completed(jobs):
            name, mid, src = jobs[fut]
            try:
                index[mid] = fut.result()
            except Exception as e:  # one bad movie must not stop the rest
                failed += 1
                say(f'  {name}: left as the original ({e})')
            done += 1
            if done % 10 == 0 or done == len(todo):
                say(f'  {done}/{len(todo)} movies cleaned')
            try:
                os.remove(src)
            except OSError:
                pass

    # Only movies still on the given discs are listed; files of others stay until the folder is deleted.
    keep = [index[m] for m in sorted(index) if m in seen]
    tmp = os.path.join(a.out, 'movies.txt.part')
    with open(tmp, 'w', encoding='utf-8', newline='\n') as f:
        f.write(header + '\n' + ''.join(ln + '\n' for ln in keep))
    os.replace(tmp, os.path.join(a.out, 'movies.txt'))
    shutil.rmtree(work, ignore_errors=True)
    say(f'Movies ready: {len(keep)} cleaned' + (f', {failed} left as the original.' if failed else '.'))
    # Not all done: a non-zero exit keeps setup from marking the step finished, so it tries
    # again next time (what was made is kept).
    return 1 if failed or skipped else 0


if __name__ == '__main__':
    sys.exit(main())
