#!/bin/zsh
set -eu
cd "${0:A:h}/../.."
exec sim/so101/Saved/venv/bin/python -B -m adapters.skydive.astra background status
