#!/bin/bash
set -eu
cd "$(dirname "$0")"
UE="/Users/Shared/Epic Games/UE_5.8/Engine"
PROJECT="$PWD/Canopy.uproject"
if [[ ! -f Binaries/Mac/libUnrealEditor-Canopy.dylib || "${1:-}" == --build ]]; then
  bash "$UE/Build/BatchFiles/Mac/Build.sh" CanopyEditor Mac Development -Project="$PROJECT" -NoHotReload -MaxParallelActions=4
fi
if [[ "${1:-}" == --build ]]; then exit 0; fi
"$UE/Binaries/Mac/UnrealEditor.app/Contents/MacOS/UnrealEditor" "$PROJECT" -game -windowed -ResX="${CANOPY_WIDTH:-1280}" -ResY="${CANOPY_HEIGHT:-800}" -NoSplash -NoSound -unattended -NoLiveCoding -NoP4 -stdout -FullStdOutLogOutput "$@" > run.log 2>&1
