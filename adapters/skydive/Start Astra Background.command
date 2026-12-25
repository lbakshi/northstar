#!/bin/zsh
# Explicitly start one supervised physical queue that outlives this terminal.
set -eu
exec "${0:A:h}/Run Astra Arm.command" --background "$@"
