"""Makes the Linux package from the Windows one's files: the same kit and Baroque.exe (Proton runs it), plus
prepare-linux.sh, with the run permission a zip made on Windows cannot carry. Run by package.ps1.
Usage: python tools/package_linux.py <stage folder> <output .tar.gz>"""
import gzip
import os
import sys
import tarfile

stage, out = sys.argv[1:3]
SCRIPTS = ('prepare-linux.sh', 'kit/setup_linux.py')
names = sorted(os.path.relpath(os.path.join(d, f), stage).replace(os.sep, '/') for d, _, fs in os.walk(stage) for f in fs)
missing = set(SCRIPTS) - set(names)
if missing:
    sys.exit('not in the stage folder: ' + ', '.join(sorted(missing)))
with open(out, 'wb') as raw, gzip.GzipFile('', 'wb', 9, raw, 0) as z, tarfile.open(fileobj=z, mode='w') as t:
    for name in names:
        path = os.path.join(stage, name)
        if name in SCRIPTS and b'\r' in open(path, 'rb').read():
            sys.exit(name + ' has Windows line endings, which Linux cannot run')
        info = tarfile.TarInfo(name)
        info.size = os.path.getsize(path)
        info.mode = 0o755 if name in SCRIPTS or name.endswith('.exe') else 0o644
        info.mtime = int(os.path.getmtime(path))
        with open(path, 'rb') as f:
            t.addfile(info, f)
print('%s  %d bytes, %d files' % (os.path.basename(out), os.path.getsize(out), len(names)))
