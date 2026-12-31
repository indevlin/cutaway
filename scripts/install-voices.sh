#!/usr/bin/env bash
# Makes the speech environment in ~/.local/share/cutaway/voice, and downloads the models beside it.
#
#   scripts/install-voices.sh             what speaks the lines, and designs voices
#   scripts/install-voices.sh --voxcpm    a second model that designs voices
#   scripts/install-voices.sh --chatterbox  a model that speaks lines with more acting
#   scripts/install-voices.sh --library   recordings to cast from: donated voices, and many accents
#   scripts/install-voices.sh --all       all of them
#   ... --no-models                       the environments only; models arrive on first use
#
# Needs uv. Python 3.12 is fetched by uv when the system has none.
set -euo pipefail

ROOT=$(cd "$(dirname "$0")/.." && pwd)
MODELS=1 QWEN='' VOXCPM='' CHATTERBOX='' LIBRARY=''
for a in "$@"; do
    case "$a" in
        --voxcpm) VOXCPM=1 ;;
        --chatterbox) CHATTERBOX=1 ;;
        --library) LIBRARY=1 ;;
        --all) QWEN=1 VOXCPM=1 CHATTERBOX=1 LIBRARY=1 ;;
        --no-models) MODELS=0 ;;
        -h|--help) sed -n '2,11p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
        *) echo "unknown option: $a" >&2; exit 2 ;;
    esac
done
[ -n "$VOXCPM$CHATTERBOX$LIBRARY" ] || QWEN=1

command -v uv >/dev/null || { echo 'uv not found' >&2; exit 1; }
CUTAWAY=$(command -v cutaway || true)
[ -n "$CUTAWAY" ] || CUTAWAY="$HOME/.local/bin/cutaway"
[ -x "$CUTAWAY" ] || { echo 'cutaway not found; run scripts/build.sh --install first' >&2; exit 1; }
HOME_DIR=$("$CUTAWAY" config get home)
ENV=$HOME_DIR/voice
HF_HOME=$("$CUTAWAY" config get models)
export HF_HOME UV_HTTP_TIMEOUT=600

# environment FOLDER REQUIREMENTS
# Lines marked '# override' win over what the model packages ask for; voice-excludes.txt is left out.
environment() {
    [ -x "$1/bin/python" ] || uv venv --python 3.12 "$1"
    local over
    over=$(mktemp)
    grep '# override' "$ROOT/scripts/$2" | sed 's/ *#.*//' > "$over" || true
    uv pip install --python "$1/bin/python" -r "$ROOT/scripts/$2" --override "$over" --excludes "$ROOT/scripts/voice-excludes.txt"
    rm -f "$over"
}

# The recordings are read, compared and spoken from by this one.
if [ -n "$QWEN" ] || [ ! -x "$ENV/bin/hf" ]; then
    environment "$ENV" voice-requirements.txt
    "$ENV/bin/python" - <<'PY'
import torch
print('torch', torch.__version__, '| CUDA', torch.version.cuda)
if torch.cuda.is_available():
    gpu = torch.cuda.get_device_properties(0)
    print(f'{gpu.name}, {gpu.total_memory / 1e9:.1f} GB')
else:
    print('warning: no CUDA device; voices will run on the CPU, slowly')
PY
fi
if [ -n "$QWEN" ] && [ "$MODELS" = 1 ]; then
    for m in Qwen3-TTS-12Hz-1.7B-VoiceDesign Qwen3-TTS-12Hz-1.7B-Base; do
        "$ENV/bin/hf" download "Qwen/$m"
    done
fi
if [ -n "$VOXCPM" ]; then
    environment "$HOME_DIR/voice-voxcpm" voxcpm-requirements.txt
    [ "$MODELS" = 0 ] || "$ENV/bin/hf" download openbmb/VoxCPM2
fi
if [ -n "$CHATTERBOX" ]; then
    environment "$HOME_DIR/voice-chatterbox" chatterbox-requirements.txt
    [ "$MODELS" = 0 ] || "$ENV/bin/hf" download ResembleAI/chatterbox
fi
if [ -n "$LIBRARY" ]; then
    "$ENV/bin/hf" download kyutai/tts-voices --include 'voice-donations/*.wav' 'vctk/*.wav' --local-dir "$HF_HOME/library"
    [ "$MODELS" = 0 ] || "$ENV/bin/hf" download openai/whisper-large-v3-turbo
fi
"$CUTAWAY" voice sources
