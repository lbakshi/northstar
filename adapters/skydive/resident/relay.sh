#!/bin/bash
set -eo pipefail
cd "$(dirname "$0")"
/opt/homebrew/bin/python3 -B mirror.py feed | /usr/bin/ssh -T -o BatchMode=yes -o StrictHostKeyChecking=yes -o HostKeyAlias=192.168.0.109 -o HostName=100.83.106.102 -o ConnectTimeout=5 -o ServerAliveInterval=5 -o ServerAliveCountMax=2 pi 'cd astra-resident && exec python3 -B resident.py receive'
