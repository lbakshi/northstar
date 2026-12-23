#!/bin/bash
set -eu
cd "$(dirname "$0")"
host=${CANOPY_PI_HOST:-pi}
addr=${CANOPY_PI_USB:-10.12.194.1}
iface=${CANOPY_PI_INTERFACE:-en15}
aliasname=$(ssh -G "$host" 2>/dev/null | awk '$1=="hostname" {print $2}')
link=(ssh -T -B "$iface" -o "Hostname=$addr" -o "HostKeyAlias=$aliasname" -o BatchMode=yes -o StrictHostKeyChecking=yes -o ConnectTimeout=4 "$host")
case "${1:-status}" in
  status)
    "${link[@]}" 'python3 -c "import sys; exec(sys.stdin.read()); print(snapshot())"; tail -n 12 ~/.local/state/northstar-usb/*.jsonl 2>/dev/null || true' < <(sed '/^if __name__/,$d' observe.py)
    ;;
  install)
    "${link[@]}" 'set -eu
      umask 077
      mkdir -p ~/.local/state/northstar-usb
      cd ~/.local/state/northstar-usb
      cat > observe.tmp
      mv observe.tmp observe.py
      systemctl is-active --quiet cron
      test "$(id -un)" = pi
      printf "%s\n" "@reboot pi /usr/bin/python3 $HOME/.local/state/northstar-usb/observe.py" |
        sudo -n tee /etc/cron.d/northstar-usb-check >/dev/null
      nohup /usr/bin/python3 observe.py > observer.log 2>&1 </dev/null &
      echo "Started USB observer $!"' < observe.py
    ;;
  remove)
    "${link[@]}" 'sudo -n rm -f /etc/cron.d/northstar-usb-check'
    ;;
  *) exit 2 ;;
esac
