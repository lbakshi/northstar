#!/bin/zsh
# The two loopback pages have no Skydive login and no motor interface.
set -eu
cd "${0:A:h}/../.."
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
python3 -B -m adapters.skydive.astra demo &
examples=$!
trap 'kill "$examples" 2>/dev/null || true' EXIT
python3 -B -m adapters.skydive.astra watch
