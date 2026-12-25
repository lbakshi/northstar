#!/bin/zsh
# Physical pilot. Keep the separate Astra Queue.command monitor free of pilot access.
set -eu
cd "${0:A:h}/../.."
export PATH="$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"
python=sim/so101/Saved/venv/bin/python
if [[ ! -x "$python" || ! -x adapters/vision/Saved/venv/bin/python ]] ||
   ! command -v gh >/dev/null || ! command -v codex >/dev/null; then
    echo "Set up both Python environments, gh and codex as described in docs/so101/Astra-Filming.md." >&2
    exit 1
fi
exec "$python" -B -m adapters.skydive.astra supervised --queue "$@"
