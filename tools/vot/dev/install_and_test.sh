#!/bin/bash
# Install TizenTube VOT APK on Xiaomi Mi TV Stick 4K and smoke-test it.
# Usage: ./install_and_test.sh /path/to/Cobalt.apk
set -uo pipefail
ADB=~/Android/Sdk/platform-tools/adb
APK="${1:?apk path required}"
PKG=io.gh.reisxd.tizentube.cobalt.vot
ACT=dev.cobalt.app.MainActivity
LOG=/home/qwe/.hermes/artifacts/tizentube-vot/2026-11-27/logs/device-test.log

exec > >(tee -a "$LOG") 2>&1
echo "=== $(date) install $APK ==="

$ADB connect 192.168.0.146:5555 || exit 1
$ADB wait-for-device
echo "--- aapt2 badging"
~/Android/Sdk/build-tools/36.0.0/aapt2 dump badging "$APK" | grep -E "^package:|application-label|sdkVersion|native-code"

echo "--- install"
$ADB install -r "$APK" || { echo "INSTALL FAILED"; exit 1; }
echo "--- packages"
$ADB shell pm list packages | grep tizentube

echo "--- clear logcat and launch"
$ADB logcat -c
$ADB shell monkey -p "$PKG" -c android.intent.category.LEANBACK_LAUNCHER 1 >/dev/null 2>&1 \
  || $ADB shell am start -n "$PKG/$ACT"
sleep 25

echo "--- current focus"
$ADB shell dumpsys window | grep -m2 mCurrentFocus
echo "--- crash check"
$ADB logcat -d -b crash | tail -20
echo "--- VOT injection in log"
$ADB logcat -d | grep -iE "JS injection for filename|vot_android_tv|VOT" | tail -20
echo "--- cobalt errors"
$ADB logcat -d -s cobalt chromium | grep -iE "error|fatal|exception" | tail -20

echo "--- screenshot"
$ADB exec-out screencap -p > /home/qwe/.hermes/artifacts/tizentube-vot/2026-11-27/device-$(date +%H%M%S).png
ls -la /home/qwe/.hermes/artifacts/tizentube-vot/2026-11-27/device-*.png | tail -2
echo "=== done ==="
