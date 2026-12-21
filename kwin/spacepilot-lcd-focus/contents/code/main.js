// This file is part of spacepilot-pro-lcd. License: GPL-3.0 (see LICENSE).
// Reports the active window to the 3dxdisp-pro daemon (focuswatch.py) over
// D-Bus, so it can switch the SpaceMouse button profile per application.
// It only reads the window's class names; nothing else leaves KWin.

function report(window) {
    if (!window || window.desktopWindow || window.dock || window.specialWindow) {
        return; // the desktop, panels, popups: keep the current profile
    }
    callDBus("org.spacepilotlcd.Focus", "/Focus", "org.spacepilotlcd.Focus",
             "WindowActivated",
             String(window.resourceClass || ""),
             String(window.desktopFileName || ""),
             String(window.resourceName || ""));
}

workspace.windowActivated.connect(report);
report(workspace.activeWindow);
