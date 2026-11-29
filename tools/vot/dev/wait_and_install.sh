#!/bin/bash
# Wait for the Xiaomi stick to come back online, then install and test the VOT build.
ADB=~/Android/Sdk/platform-tools/adb
ART=/home/qwe/.hermes/artifacts/tizentube-vot/2026-11-27
for i in $(seq 1 240); do
  if timeout 10 ping -c1 -W2 192.168.0.146 >/dev/null 2>&1; then
    timeout 20 $ADB connect 192.168.0.146:5555 >/dev/null 2>&1
    if timeout 10 $ADB devices | grep -q "192.168.0.146:5555[[:space:]]*device"; then
      echo "device online after ${i} min"
      exec "$ART/install_and_test.sh" "$ART/tizentube-vot-2.0.3-arm.apk"
    fi
  fi
  sleep 60
done
echo "TIMEOUT: 192.168.0.146 did not come back within 4h"
