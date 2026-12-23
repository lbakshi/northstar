#!/bin/bash
set -eu
cd /boot/firmware
test -s northstar-travel-original.txt
grep -q northstar-install.sh cmdline.txt
if grep -q systemd.run northstar-travel-original.txt; then exit 1; fi
cp northstar-travel-original.txt northstar-travel-restoring.txt
mv -f northstar-travel-restoring.txt cmdline.txt
sync
cmp -s cmdline.txt northstar-travel-original.txt
trap 'echo "Installer exit code $?"; sync; exit 0' EXIT
exec >>northstar-travel.log 2>&1
echo 'Normal boot restored'
systemctl --no-reload enable ssh.service
command -v nmcli
command -v iw
install -m 0600 northstar-profile.txt /etc/NetworkManager/system-connections/northstar-travel.nmconnection
rm northstar-profile.txt
install -m 0755 northstar-travel /usr/local/sbin/northstar-travel
install -m 0644 northstar-travel.service /etc/systemd/system/northstar-travel.service
systemctl --no-reload enable northstar-travel.service
echo 'Travel service enabled'
