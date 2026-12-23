# Waveshare USB cable check

On the paired Mac run `./Check.command` for present devices and recent boot logs over USB networking. Use `./Check.command install` once to start a 15-minute watch now and on each boot. Requires the paired pi account, active cron and noninteractive sudo for a dedicated cron file. The watcher runs as pi. It reads Linux USB metadata without opening a serial port or sending servo commands. Logs stay on the Pi in ~/.local/state/northstar-usb, one file per boot. To disable future watches run `./Check.command remove`. A running watch finishes on its own.

With independent Pi power, disconnect the Mac data link and plug the Waveshare into a Pi USB host port using the suspect cable. Compare before and after connecting only that device. Allow several seconds, then reconnect the Mac and run `./Check.command`. If changing power sources, shut down cleanly before disconnecting power. The observer must already be installed for a standalone boot.

A new USB ID proves enumeration. A ttyUSB or ttyACM entry shows a serial driver bound, and true indicates read/write permission for pi. Neither proves servo communication. If nothing appears, repeat on the same port with a known data cable. An LED alone only indicates power. Do not infer board identity solely from a generic USB adapter ID.

## Prepared Pi 4 microSD

The prepared bootfs includes the SSH enable marker, the original cmdline.txt as northstar-original.txt and a one-time setup command. The installer restores the original boot command before enabling SSH and the observer. The first boot should reboot once. For recovery if the installer does not start, restore cmdline.txt from northstar-original.txt on the card. Check northstar-setup.log for the install result.

This path uses northstar-usb.service instead of cron. Do not install both. The service runs as pi for 15 minutes per boot. Inspect with `systemctl status northstar-usb.service` and `tail /boot/firmware/northstar-usb.log`. The same log is on bootfs for offline inspection after clean shutdown. It contains local IPv4 addresses, boot IDs and USB changes. Keep it private. Disable with `sudo systemctl disable --now northstar-usb.service`. Check.command remove only handles the cron variant. USB enumeration and permissions do not verify the servo bus.
