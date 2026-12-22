#!/bin/bash
set -eu
cd "$(dirname "$0")"
bash Physics/build.sh -dynamiclib -o Saved/libCanopyRig.dylib
python3 Physics/visuals.py
exec ./Canopy.command '/Engine/Maps/Entry?game=/Script/Canopy.YuleMode' -X6 "$@"
