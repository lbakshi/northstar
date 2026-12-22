#!/bin/bash
set -eu
cd "$(dirname "$0")"
if [[ -f Saved/pi-usb ]]; then
  read -r CANOPY_PI_USB CANOPY_PI_INTERFACE < Saved/pi-usb
  export CANOPY_PI_USB CANOPY_PI_INTERFACE
fi
exec ./Canopy.command '/Engine/Maps/Entry?game=/Script/Canopy.ArmMonitor' -Bench "$@"
