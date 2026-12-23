"""Exercise offline behavior without changing the host network."""
from pathlib import Path
import os
import subprocess
import tempfile
import unittest

HERE = Path(__file__).resolve().parent


class Travel(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def run_mock(self, mode, saved=False):
        (self.root/'northstar-mode.txt').write_text(mode+'\r\n')
        (self.root/'northstar-country.txt').write_text('US\n')
        # An active AP exits the mock at the watchdog sleep. A saved Wi-Fi
        # connection exits the mock during the monitoring interval.
        mock = r"""
iw() { echo "radio $*"; }
rfkill() { :; }
nmcli() {
    case "$*" in
        *CON-UUID*) cat active 2>/dev/null || true ;;
        *"up uuid"*) echo "$uuid" > active; echo activate ;;
    esac
}
ip() { if [[ $SAVED == 1 ]]; then echo ' inet 192.0.2.1'; fi; }
dnsmasq() { echo "dhcp $*"; }
sleep() {
    if [[ $1 == 15 || -f active ]]; then exit 0; fi
    return 0
}
"""
        script = (HERE/'northstar-travel').read_text().replace('boot=/boot/firmware', 'boot=.\n'+mock)
        return subprocess.check_output(['bash','-c',script], cwd=self.root, text=True,
                                       env=dict(os.environ,SAVED=str(int(saved))),timeout=4)

    def test_force(self):
        output = self.run_mock('hotspot',True)
        self.assertIn('radio reg set US', output)
        self.assertIn('activate', output)
        self.assertIn('--interface=wlan0', output)

    def test_auto(self):
        self.assertNotIn('activate', self.run_mock('auto', True))
        self.assertIn('activate', self.run_mock('auto'))

    def test_off(self):
        self.assertEqual(self.run_mock('off'), '')

    def test_restore(self):
        original = 'root=test rootwait\n'
        (self.root/'northstar-travel-original.txt').write_text(original)
        (self.root/'cmdline.txt').write_text('systemd.run=northstar-install.sh\n')
        script = (HERE/'northstar-install.sh').read_text().replace(
            'cd /boot/firmware','cd .\nsync(){ :; }\nsystemctl(){ return 1; }')
        subprocess.run(['bash','-c',script],cwd=self.root,check=True)
        self.assertEqual((self.root/'cmdline.txt').read_text(), original)
        self.assertIn('exit code 1', (self.root/'northstar-travel.log').read_text())


if __name__ == '__main__':
    unittest.main()
