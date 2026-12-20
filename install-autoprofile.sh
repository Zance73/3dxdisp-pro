#!/usr/bin/env bash
# Installs automatic profile switching on KDE Plasma 6:
#   - the jeepney D-Bus library in the project's virtual environment,
#   - the KWin script that reports the active window (kwin/spacepilot-lcd-focus),
# then enables the script and restarts the daemon. No sudo needed.
# Undo: ./install-autoprofile.sh --uninstall
set -euo pipefail
cd "$(dirname "$0")"
ID=spacepilot-lcd-focus

need() { command -v "$1" >/dev/null || { echo "Missing command: $1 ($2)"; exit 1; }; }
need kpackagetool6 "KDE Plasma 6 is required"
need kwriteconfig6 "KDE Plasma 6 is required"
QDBUS=$(command -v qdbus6 || command -v qdbus-qt6 || command -v qdbus || true)

reload_kwin() {
    if [ -n "$QDBUS" ]; then "$QDBUS" org.kde.KWin /KWin reconfigure >/dev/null || true
    else echo "qdbus6 not found: log out and back in to apply."; fi
}

if [ "${1:-}" = "--uninstall" ]; then
    kwriteconfig6 --file kwinrc --group Plugins --key "${ID}Enabled" false
    kpackagetool6 --type KWin/Script --remove "$ID" || true
    reload_kwin
    echo "KWin script removed. Profiles keep their 'apps' lists, which are now ignored."
    exit 0
fi

if [ -x venv/bin/pip ]; then
    venv/bin/pip install --quiet jeepney
elif python3 -c "import jeepney" 2>/dev/null; then
    :
else
    echo "No venv/ here and python-jeepney is not installed: sudo pacman -S python-jeepney"
    exit 1
fi

if kpackagetool6 --type KWin/Script --show "$ID" >/dev/null 2>&1; then
    kpackagetool6 --type KWin/Script --upgrade "kwin/$ID"
else
    kpackagetool6 --type KWin/Script --install "kwin/$ID"
fi
kwriteconfig6 --file kwinrc --group Plugins --key "${ID}Enabled" true
reload_kwin

if systemctl --user is-enabled spacepilot-lcd.service >/dev/null 2>&1; then
    systemctl --user restart spacepilot-lcd.service
    echo "Daemon restarted."
fi
echo "Done. In the settings app (Profiles tab), list applications for each profile."
