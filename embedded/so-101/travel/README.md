# Northstar travel Wi-Fi

The Pi 4 has one onboard Wi-Fi radio. In hotspot mode it hosts **Northstar-Travel** on 2.4 GHz channel 6. This is a local control link with no internet gateway. Joining on a Mac may disconnect its internet session. Use an independent internet connection if a remote pilot needs one. Keep the existing paired SSH account and host key. The hotspot password is separate from SSH credentials.

1. Boot on wall power. The initial installer restores cmdline.txt and reboots once. Later boots start the service normally.
2. Join Northstar-Travel in macOS Wi-Fi. The private passphrase file is on the provisioning Mac under sim/Canopy/Saved/northstar-travel. Store a backup in a password manager before clearing Saved.
3. Open [Connect.command](Connect.command) to inspect network and USB status or run it with `shell` for SSH or `camera` for Canopy live view. It checks the saved Pi key on each route. Direct SSH from the paired Mac is `ssh -o Hostname=10.77.194.1 -o HostKeyAlias=192.168.0.109 -o StrictHostKeyChecking=yes pi`.
4. The local address is 10.77.194.1. If DHCP is unavailable wait for a self-assigned address and try 169.254.194.1. A manual client IP of 10.77.194.2 with mask 255.255.255.0 and no router also works. Restore normal DHCP settings when done.

## Travel and recovery

Set northstar-country.txt on bootfs to the two-letter country code for the current location before using Wi-Fi abroad. The initial code is US. Set northstar-mode.txt to one of these values before a normal boot. You can edit these plain text files on the powered-down card or under /boot/firmware on the Pi before a clean reboot.

- `hotspot` starts the direct link even when a saved network is nearby.
- `auto` gives saved networks about 50 seconds to acquire IPv4, then starts the direct link if needed. A hotel network with a captive portal may still have an address. Use hotspot mode when unsure. A later loss of the address also triggers fallback.
- `off` leaves saved Wi-Fi profiles in charge. The travel profile does not autoconnect.

The USB gadget path remains 10.12.194.1. Check northstar-travel.log for startup diagnostics and northstar-usb.log for USB enumeration. Treat the card and logs as private. The temporary profile contains key material until installation. No credentials belong in Git. For an interrupted initial install, restore cmdline.txt from northstar-travel-original.txt. After install, disable the new service with off mode and reboot. The original Wi-Fi profiles are retained.
