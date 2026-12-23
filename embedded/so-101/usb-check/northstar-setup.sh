#!/bin/bash
# Raspberry Pi OS bootfs, once only. Never reboot with the installer still armed.
set -eu
cd /boot/firmware
test -s northstar-original.txt
grep -q 'northstar-setup.sh' cmdline.txt
! grep -q 'systemd.run' northstar-original.txt || exit 1
cp northstar-original.txt northstar-restoring.txt
mv -f northstar-restoring.txt cmdline.txt
sync
cmp -s cmdline.txt northstar-original.txt
# Once restored, return success even on install failure so the normal boot proceeds.
trap 'echo "Setup exit code $?"; sync; exit 0' EXIT
exec >>northstar-setup.log 2>&1
echo "Restored normal boot"
systemctl --no-reload enable ssh.service
id pi
install -m 0644 northstar-observe.py /usr/local/lib/northstar-observe.py
install -m 0644 northstar-usb.service /etc/systemd/system/northstar-usb.service
systemctl --no-reload enable northstar-usb.service
echo "USB observer enabled"
