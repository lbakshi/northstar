"""One boot, 15 minutes. Inspect Linux USB metadata only. Never open a tty."""
import datetime
import json
import os
from pathlib import Path
import time


def snapshot(root=Path('/sys/bus/usb/devices'), dev=Path('/dev')):
    result = {}
    for usb in sorted(root.iterdir()):
        if not usb.name[0].isdigit() or ':' in usb.name:
            continue
        try:
            vid = (usb/'idVendor').read_text().strip()
            pid = (usb/'idProduct').read_text().strip()
            if (usb/'bDeviceClass').read_text().strip() == '09':
                continue
            ports = {}
            for item in usb.resolve().rglob('tty*'):
                if item.name.startswith(('ttyUSB', 'ttyACM')):
                    node = dev/item.name
                    if node.exists():
                        ports[item.name] = os.access(node, os.R_OK | os.W_OK)
            result[usb.name] = dict(usb_id=vid+':'+pid, serial_access=ports)
        except OSError:
            continue  # Device may have been removed during enumeration.
    return result


def observe():
    folder = Path.home()/'.local/state/northstar-usb'
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    boot = Path('/proc/sys/kernel/random/boot_id').read_text().strip()
    start = time.monotonic()
    previous = None
    with (folder/(boot+'.jsonl')).open('a') as log:
        while True:
            elapsed = round(time.monotonic()-start, 1)
            current = snapshot()
            if current != previous or elapsed >= 900:
                row = dict(utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
                           elapsed_s=elapsed, devices=current, done=elapsed >= 900)
                print(json.dumps(row), file=log, flush=True)
                os.fsync(log.fileno())
                previous = current
            if elapsed >= 900:
                return
            time.sleep(1)


if __name__ == '__main__':
    observe()
