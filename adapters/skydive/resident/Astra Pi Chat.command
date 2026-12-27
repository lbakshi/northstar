#!/bin/bash
# Only runs on explicit launch. Disconnecting leaves Astra running on the Pi.
exec ssh -t -o StrictHostKeyChecking=yes -o HostName=100.83.106.102 -o HostKeyAlias=192.168.0.109 pi 'exec ~/astra-resident/start-chat'
