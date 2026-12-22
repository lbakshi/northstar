#!/bin/bash
set -eu
cd "$(dirname "$0")/.."
mj="$PWD/Saved/mj/mujoco"
lib=libmujoco.3.4.0.dylib
if [[ ! -f "$mj/$lib" ]]; then
  python3 -m pip install --target Saved/mj --only-binary=:all: --no-deps --python-version 3.12 mujoco==3.4.0
fi
mkdir -p Saved/mj/mujoco.framework/Versions/A
ln -sf "$mj/$lib" "Saved/mj/mujoco.framework/Versions/A/$lib"
clang++ -std=c++17 -O2 -I"$mj/include" Physics/rig.cpp "$mj/$lib" -Wl,-rpath,"$PWD/Saved/mj" "$@"
