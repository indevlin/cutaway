#!/usr/bin/env bash
# Makes the speech environment in the config's voice_env, and downloads the models to its models.
#
#   scripts/install-voices.sh             everything
#   scripts/install-voices.sh --no-models the environment only; models arrive on first use
#
# Needs uv. Python 3.12 is fetched by uv when the system has none.
set -euo pipefail

ROOT=$(cd "$(dirname "$0")/.." && pwd)
MODELS=1
case "${1:-}" in
    '') ;;
    --no-models) MODELS=0 ;;
    -h|--help) sed -n '2,7p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "unknown option: $1" >&2; exit 2 ;;
esac

command -v uv >/dev/null || { echo 'uv not found' >&2; exit 1; }
CUTAWAY=$(command -v cutaway || true)
[ -n "$CUTAWAY" ] || CUTAWAY="$HOME/.local/bin/cutaway"
[ -x "$CUTAWAY" ] || { echo 'cutaway not found; run scripts/install.sh first' >&2; exit 1; }
ENV=$("$CUTAWAY" config get voice_env) || { echo 'voice_env is not set: cutaway config set voice_env FOLDER' >&2; exit 1; }
CACHE=$("$CUTAWAY" config get models) || CACHE=''
[ -z "$CACHE" ] || export HF_HUB_CACHE="$CACHE"
[ -x "$ENV/bin/python" ] || uv venv --python 3.12 "$ENV"
UV_HTTP_TIMEOUT=600 uv pip install --python "$ENV/bin/python" -r "$ROOT/scripts/voice-requirements.txt"

"$ENV/bin/python" - <<'PY'
import torch
print('torch', torch.__version__, '| CUDA', torch.version.cuda)
if torch.cuda.is_available():
    gpu = torch.cuda.get_device_properties(0)
    print(f'{gpu.name}, {gpu.total_memory / 1e9:.1f} GB')
else:
    print('warning: no CUDA device; voices will run on the CPU, slowly')
PY

if [ "$MODELS" = 1 ]; then
    for m in Qwen3-TTS-12Hz-1.7B-VoiceDesign Qwen3-TTS-12Hz-1.7B-Base; do
        "$ENV/bin/hf" download "Qwen/$m"
    done
fi
echo "voices ready in $ENV"
