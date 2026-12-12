#!/bin/sh
# Setup for Linux. RecompLauncher runs this (see recomplauncher.json); to run it yourself:
#   ./prepare-linux.sh --disc /path/to/Baroque.cue --bios /path/to/saturn-bios.bin
# then start Baroque.exe with Proton or Wine. Needs Python 3.8 or newer and glibc 2.34 or newer.
# (Keep "baroque" out of this file's name: RecompLauncher would take it for the Linux Baroque.exe and Play it.)
here=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd) || exit 1
if ! command -v python3 >/dev/null 2>&1 || ! python3 -c 'import sys; sys.exit(sys.version_info < (3, 8))'; then
    echo "Setup needs Python 3.8 or newer. Install python3 with your system's package manager, then try again."
    exit 1
fi
exec python3 -I "$here/kit/setup_linux.py" "$@"
