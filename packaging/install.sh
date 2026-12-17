#!/bin/sh
# Installs for the current user: the command in ~/.local/bin, or the folder given, with its menu entry and icon.
set -eu
cd "$(dirname "$0")"
BIN=${1:-"$HOME/.local/bin"}
SHARE="${XDG_DATA_HOME:-$HOME/.local/share}"
for entry in *.desktop; do
    for f in *; do
        case "$f" in install.sh|*.*) continue ;; esac
        if [ -f "$f" ] && [ -x "$f" ]; then NAME=$f; fi
    done
    mkdir -p "$BIN" "$SHARE/applications"
    install -m 755 "$NAME" "$BIN/$NAME"
    sed "s|@COMMAND@|\"$BIN/$NAME\"|" "$entry" > "$SHARE/applications/$entry"
done
for icon in *.png; do
    [ -f "$icon" ] || continue
    mkdir -p "$SHARE/icons/hicolor/512x512/apps"
    install -m 644 "$icon" "$SHARE/icons/hicolor/512x512/apps/$icon"
done
echo "installed $BIN/$NAME"
case ":$PATH:" in
    *":$BIN:"*) ;;
    *) echo "note: $BIN is not on PATH" ;;
esac
