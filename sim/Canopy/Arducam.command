#!/bin/bash
set -eu
cd "$(dirname "$0")"
exec ./Canopy.command -Bench -Arducam "$@"
