#!/bin/bash
set -eu
cd "$(dirname "$0")"
exec ./Canopy.command '/Engine/Maps/Entry?game=/Script/Canopy.YuleMode' "$@"
