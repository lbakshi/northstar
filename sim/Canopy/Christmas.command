#!/bin/bash
set -eu
cd "$(dirname "$0")"
bash Physics/build.sh -dynamiclib -o Saved/libCanopyRig.dylib
exec ./Canopy.command '/Engine/Maps/Entry?game=/Script/Canopy.YuleMode' -X6 "$@"
