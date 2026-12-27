#!/bin/bash
# Only runs on explicit launch. Closing SSH leaves no detached chat renderer.
exec ssh -t -o StrictHostKeyChecking=yes -o HostName=100.83.106.102 -o HostKeyAlias=192.168.0.109 pi 'exec ~/astra-resident/start-chat'
