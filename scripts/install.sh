#!/usr/bin/env bash
# Installs the cutaway command from this checkout.
#
#   scripts/install.sh [--prefix DIR] [--commands-only]
#
#   --prefix         the folder for the command (~/.local/bin)
#   --commands-only  leave out the window and the terminal interface
#
# Its Python environment goes in ~/.local/share/cutaway/app, or app in $CUTAWAY_HOME.
#
# The command runs the code in this checkout, so a git pull updates it.
set -euo pipefail

ROOT=$(cd "$(dirname "$0")/.." && pwd)
PREFIX="${HOME}/.local/bin"
ALL=1
ENV="${CUTAWAY_HOME:-${XDG_DATA_HOME:-$HOME/.local/share}/cutaway}/app"
while [ $# -gt 0 ]; do
    case "$1" in
        --prefix) PREFIX="${2:?--prefix needs a folder}"; shift ;;
        --commands-only) ALL=0 ;;
        -h|--help) sed -n '2,11p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
        *) echo "unknown option: $1" >&2; exit 2 ;;
    esac
    shift
done

command -v ffmpeg >/dev/null || { echo 'ffmpeg not found' >&2; exit 1; }
PY=$(command -v python3 || true)
[ -n "$PY" ] || { echo 'python3 not found' >&2; exit 1; }
"$PY" -c 'import sys; sys.exit(sys.version_info < (3, 11))' || { echo 'python 3.11+ required' >&2; exit 1; }

[ -x "$ENV/bin/python" ] || "$PY" -m venv "$ENV"
"$ENV/bin/python" -m pip install -q --disable-pip-version-check --upgrade pip
"$ENV/bin/python" -m pip install -q --disable-pip-version-check 'numpy>=1.26' 'scipy>=1.11' 'opencv-python-headless>=4.9' 'Pillow>=10.0' 'PyYAML>=6.0' 'rich>=13.0'
[ "$ALL" = 0 ] || "$ENV/bin/python" -m pip install -q --disable-pip-version-check 'PySide6-Essentials>=6.10.1' 'markdown-it-py>=3.0' 'textual>=0.80'

mkdir -p "$PREFIX"
printf '#!/bin/sh\nexec %q %q "$@"\n' "$ENV/bin/python" "$ROOT/run.py" > "$PREFIX/cutaway"
chmod 755 "$PREFIX/cutaway"
"$PREFIX/cutaway" --version
echo "installed $PREFIX/cutaway"
"$PREFIX/cutaway" config get root >/dev/null || echo "next: cutaway config set root FOLDER"
case ":$PATH:" in
    *":$PREFIX:"*) ;;
    *) echo "note: $PREFIX is not on PATH" ;;
esac
