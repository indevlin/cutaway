#!/usr/bin/env bash
# Builds the application for this computer. Everything made goes in dist/.
#
#   scripts/build.sh              build, test that it starts, and pack it
#   scripts/build.sh --deps       install what building needs first
#   scripts/build.sh --check      run the tests first
#   scripts/build.sh --clean      remove build/ and dist/ first
#   scripts/build.sh --no-archive leave out the archive and its checksum
#   scripts/build.sh --install [--prefix DIR]
#                                 and install it: the command in ~/.local/bin or DIR
#
# Python: $PYTHON, else the active virtual environment, else python3.
set -euo pipefail

ROOT=$(cd "$(dirname "$0")/.." && pwd)
case " $* " in
    *' -h '*|*' --help '*) sed -n '2,13p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
esac
if [ -n "${PYTHON:-}" ]; then PY=$PYTHON
elif [ -n "${VIRTUAL_ENV:-}" ]; then PY="$VIRTUAL_ENV/bin/python"
else PY=$(command -v python3 || true); fi
[ -n "$PY" ] || { echo 'python3 not found' >&2; exit 1; }
exec "$PY" "$ROOT/scripts/build.py" "$@"
