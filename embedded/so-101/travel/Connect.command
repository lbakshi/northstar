#!/bin/bash
# Join Northstar-Travel first. Check the previously paired Pi host key on every path.
set -eu
cd "$(dirname "$0")"
host=${CANOPY_PI_HOST:-pi}
name=$(ssh -G "$host" 2>/dev/null | awk '$1=="hostname" {print $2}')
for addr in 10.77.194.1 169.254.194.1 10.12.194.1 "$name"; do
    opts=(-o "Hostname=$addr" -o "HostKeyAlias=$name" -o BatchMode=yes -o StrictHostKeyChecking=yes -o ConnectTimeout=3)
    if ssh "${opts[@]}" "$host" 'test -f /boot/firmware/northstar-travel.log'; then
        echo "Verified paired Pi at $addr"
        case "${1:-status}" in
            status) exec ssh "${opts[@]}" "$host" 'hostname; uptime; ip -br -4 addr; tail -6 /boot/firmware/northstar-travel.log; tail -4 /boot/firmware/northstar-usb.log; lsusb; ls -l /dev/serial/by-id/ 2>/dev/null || true' ;;
            shell) exec ssh "${opts[@]}" "$host" ;;
            camera)
                export CANOPY_PI_USB="$addr" CANOPY_PI_INTERFACE=""
                cd ../../../sim/Canopy
                exec ./Canopy.command '/Engine/Maps/Entry?game=/Script/Canopy.ArmMonitor' -Bench -PiLive ;;
            *) echo 'Expected status, shell or camera'; exit 2 ;;
        esac
    fi
done
echo "No verified connection. Check the Wi-Fi network, then northstar-travel.log on bootfs."
exit 1
