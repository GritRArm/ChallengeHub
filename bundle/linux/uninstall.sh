#!/bin/bash
# Removes Challenge Hub from this computer.
#   sudo ./uninstall.sh            removes the program, services and engine; KEEPS data and backups
#   sudo ./uninstall.sh --purge    removes everything including the data folder (asks you to type DELETE)
set -euo pipefail
INSTALL=/opt/challenge-hub
PURGE=0; YES=0
for a in "$@"; do case "$a" in --purge) PURGE=1 ;; --yes|-y) YES=1 ;; *) echo "unknown option $a" >&2; exit 2 ;; esac; done
[ "$(id -u)" = 0 ] || { echo "Run as administrator: sudo ./uninstall.sh" >&2; exit 1; }
[ -d "$INSTALL" ] || { echo "Challenge Hub is not installed."; exit 0; }
if [ "$PURGE" = 1 ] && [ "$YES" = 0 ]; then
  echo "This deletes ALL Challenge Hub data (accounts, images, labels, scores) in $INSTALL/data and the backups in $INSTALL/backups."
  read -r -p "Type DELETE to continue: " ans
  [ "$ans" = DELETE ] || { echo "Cancelled. Nothing was removed."; exit 1; }
fi
[ -x "$INSTALL/current/bin/chub" ] && "$INSTALL/current/bin/chub" stop >/dev/null 2>&1 || true
if command -v systemctl >/dev/null 2>&1 && [ -d /run/systemd/system ]; then
  systemctl disable --now chub-backup.timer challenge-hub.service chub-engine.service >/dev/null 2>&1 || true
fi
rm -f /etc/systemd/system/{chub-engine.service,challenge-hub.service,chub-backup.service,chub-backup.timer} \
      /etc/logrotate.d/challenge-hub /usr/local/bin/chub
command -v systemctl >/dev/null 2>&1 && systemctl daemon-reload >/dev/null 2>&1 || true
# the engine's own images and layers are not data you need
rm -rf "$INSTALL/engine" "$INSTALL/releases" "$INSTALL/current" "$INSTALL/previous" "$INSTALL/engine.env" "$INSTALL/state.json"
if [ "$PURGE" = 1 ]; then
  rm -rf "$INSTALL"
  userdel chub >/dev/null 2>&1 || true
  echo "Challenge Hub and all its data were removed."
else
  echo "Program removed. Your data is still in $INSTALL/data and $INSTALL/backups."
  echo "To bring it back: run install.sh again from the USB folder (data is kept), or delete the folder by hand."
fi
