#!/usr/bin/env python3
# This file is part of spacepilot-pro-lcd. License: GPL-3.0 (see LICENSE).
"""Configuration for the SpacePilot Pro LCD daemon and settings app.

The config lives in ~/.config/spacepilot-lcd/config.json. The daemon watches
the file's mtime and hot-reloads it, so the settings app only needs to write
the file — no daemon restart required.
"""

import copy
import glob
import json
import os

VERSION = "1.1"
REPO_URL = "https://github.com/MiguelDLM/3dxdisp-pro"

CONFIG_DIR = os.path.join(
    os.environ.get("XDG_CONFIG_HOME", os.path.expanduser("~/.config")),
    "spacepilot-lcd")
CONFIG_FILE = os.path.join(CONFIG_DIR, "config.json")
# Runtime state written by the daemon (e.g. the profile activated from the
# bezel keys), kept apart so it never clashes with the settings app.
STATE_FILE = os.path.join(CONFIG_DIR, "state.json")

# Per-applet option defaults. The settings app builds its forms from these,
# so adding a key here makes it configurable everywhere.
APPLET_DEFAULTS = {
    "mappings": {
        "title": "Button mappings",
    },
    "clock": {
        "title": "Clock",
        "style": "digital",          # digital | analog
        "use_24h": True,
        "show_seconds": False,
        "show_date": True,
        "font": "DejaVuSans-Bold",
        "size": 72,
        "color": "#00ffff",
        "background": "#0a0a1e",
        "timezone": "",              # empty = local time
        "label": "",
        "second_timezone": "",       # non-empty = dual clock
        "second_label": "",
    },
    "calendar": {
        "title": "Calendar",
        "week_starts_monday": True,
        "color": "#ffffff",
        "highlight": "#00a0ff",
    },
    "system": {
        "title": "System monitor",
        "show_cpu": True,
        "show_ram": True,
        "show_gpu": True,
        "show_vram": True,
        "show_net": False,
        "refresh_seconds": 2,
    },
    "input": {
        "title": "6DOF input test",
        "axis_range": 350,
    },
    "profiles": {
        "title": "Profiles",
    },
    "active_profile": {
        "title": "Active profile",
        "layout": "windows",         # windows (3DxWare-like) | pad
    },
    # AI subscription quotas. Both providers report their real 5h/weekly
    # utilisation: Claude through the endpoint its /usage command calls,
    # Antigravity through `agy --print /usage --output-format json`.
    "ai_usage": {
        "title": "AI usage",
        "show_claude": True,
        "claude_source": "auto",     # auto | api | local
        "claude_block_tokens": 0,    # 5h budget for the local fallback
        "show_antigravity": True,
        "antigravity_command": "agy",
        "refresh_seconds": 180,      # the Claude endpoint rate-limits hard
        "background": "#0a0a1e",
    },
}

DEFAULT_CONFIG = {
    "brightness": 90,
    "osd_seconds": 1.8,
    "notifications": {"enabled": True, "seconds": 6},
    # Screen saver: after `minutes` without using the device (bezel keys,
    # SpaceMouse buttons or motion), apply `behavior`:
    #   "keep"  - stay on the current page (no change)
    #   "page"  - switch to the page at `page_index` (e.g. a clock)
    #   "image" - show the picture at `image` full-screen
    # Any interaction restores the previous page.
    "screensaver": {"enabled": False, "minutes": 10, "behavior": "page",
                    "page_index": 0, "image": ""},
    # Release watch: ask GitHub every `check_hours` whether a newer tag than
    # VERSION exists, and announce it once per release (on the LCD as an
    # overlay, on the desktop through notify-send). Installing is never
    # automatic — it is a button in the settings app, or updates.py
    # --install. See updates.py.
    "updates": {"enabled": True, "check_hours": 24, "notify_lcd": True,
                "notify_desktop": True},
    "pages": [
        {"type": "mappings"},
        {"type": "clock"},
        {"type": "system"},
    ],
    # Button profiles: when a profile other than "default" is active, its
    # bindings inject keyboard shortcuts (virtual keyboard) on SpaceMouse
    # button presses. "default" always exists and means: no injection.
    # profiles: [{"name": ..., "bindings": {"12": {"label": ..., "keys":
    # "ctrl+z"}, ...}}]
    "profiles": [],
    # Automatic profile switching (KDE Plasma, see focuswatch.py): a profile
    # whose "apps" list names the focused window's class is activated; any
    # other window activates "fallback". The focused windows are tracked as
    # soon as this is enabled (the settings app lists them), but profiles
    # only switch once at least one profile lists an application, so
    # manual-only setups are unaffected.
    "auto_profile": {"enabled": True, "fallback": "default"},
}

DEFAULT_PROFILE = "default"


def profile_names(cfg):
    """All selectable profile names; 'default' is always first."""
    return [DEFAULT_PROFILE] + [p["name"] for p in cfg.get("profiles", [])]


def get_profile(cfg, name):
    for p in cfg.get("profiles", []):
        if p["name"] == name:
            return p
    return None


def auto_profile_active(cfg):
    """True when automatic switching is on and some profile lists apps."""
    return bool((cfg.get("auto_profile") or {}).get("enabled")) and any(
        p.get("apps") for p in cfg.get("profiles", []))


def profile_for_app(cfg, ids):
    """Profile to activate for a window identified by ids (lower-case class
    names from focuswatch). Returns the fallback when nothing matches."""
    ids = {i.lower() for i in ids if i}
    for p in cfg.get("profiles", []):
        apps = {a.strip().lower() for a in p.get("apps", []) if a.strip()}
        if apps & ids:
            return p["name"]
    fallback = (cfg.get("auto_profile") or {}).get("fallback", DEFAULT_PROFILE)
    return fallback if fallback in profile_names(cfg) else DEFAULT_PROFILE


# --------------------------------------------------------------------------
# Profile files (import / export from the settings app)
# --------------------------------------------------------------------------
PROFILES_FORMAT = "spacepilot-lcd-profiles"
PROFILES_VERSION = 1
_MAX_FILE = 1 << 20          # an exported file is a few KiB
_MAX_PROFILES = 200
_MAX_APPS = 50


class ProfileFileError(ValueError):
    """The file cannot be imported (the message says why)."""


def export_profiles(path, profiles):
    """Write profiles (name, apps, bindings) to path as JSON."""
    data = {"format": PROFILES_FORMAT, "version": PROFILES_VERSION,
            "profiles": [_clean_profile(p) for p in profiles]}
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fp:
        json.dump(data, fp, indent=2, ensure_ascii=False)
        fp.write("\n")
    os.replace(tmp, path)


def _clean_profile(p):
    out = {"name": p["name"]}
    if p.get("apps"):
        out["apps"] = list(p["apps"])
    out["bindings"] = {k: {"label": b.get("label", ""),
                           "keys": b.get("keys", "")}
                       for k, b in sorted(p.get("bindings", {}).items(),
                                          key=lambda kv: (len(kv[0]), kv[0]))}
    return out


def _text(value, what, limit):
    if not isinstance(value, str):
        raise ProfileFileError(f"{what}: text expected")
    value = value.strip()
    if len(value) > limit or any(ord(c) < 32 for c in value):
        raise ProfileFileError(f"{what}: invalid text")
    return value


def _parse_profile(raw, n):
    if not isinstance(raw, dict):
        raise ProfileFileError(f"profile {n}: object expected")
    name = _text(raw.get("name"), f"profile {n} name", 64)
    if not name or name == DEFAULT_PROFILE:
        raise ProfileFileError(f"profile {n}: invalid name {name!r}")
    where = f"profile '{name}'"
    profile = {"name": name}
    apps = raw.get("apps", [])
    if isinstance(apps, str):
        apps = apps.split(",")
    if not isinstance(apps, list) or len(apps) > _MAX_APPS:
        raise ProfileFileError(f"{where}: invalid apps list")
    apps = [a for a in (_text(a, f"{where} app", 200) for a in apps) if a]
    if apps:
        profile["apps"] = apps
    bindings = raw.get("bindings", {})
    if not isinstance(bindings, dict):
        raise ProfileFileError(f"{where}: invalid bindings")
    profile["bindings"] = {}
    for button, b in bindings.items():
        if not (isinstance(button, str) and button.isdigit()
                and 1 <= int(button) <= 30):
            raise ProfileFileError(f"{where}: invalid button {button!r}")
        if not isinstance(b, dict):
            raise ProfileFileError(f"{where}, button {button}: object expected")
        label = _text(b.get("label", ""), f"{where} label", 100)
        keys = _text(b.get("keys", ""), f"{where} keys", 64)
        if label or keys:
            profile["bindings"][str(int(button))] = {"label": label,
                                                     "keys": keys}
    return profile


def read_profiles(path):
    """Profiles from a JSON file: an export from the settings app, any file
    with a "profiles" list (examples/profiles.json, config.json), a list of
    profiles or a single profile. Raises ProfileFileError."""
    try:
        if os.path.getsize(path) > _MAX_FILE:
            raise ProfileFileError("file too large for a profile file")
        with open(path, encoding="utf-8") as fp:
            data = json.load(fp)
    except ProfileFileError:
        raise
    except OSError as err:
        raise ProfileFileError(f"cannot read the file: {err.strerror}")
    except (ValueError, UnicodeDecodeError) as err:
        raise ProfileFileError(f"not a valid JSON file ({err})")
    if isinstance(data, dict) and "profiles" in data:
        version = data.get("version", PROFILES_VERSION)
        if data.get("format") == PROFILES_FORMAT and (
                not isinstance(version, int) or version > PROFILES_VERSION):
            raise ProfileFileError(
                "file made by a newer version of the settings app")
        data = data["profiles"]
    elif isinstance(data, dict) and "name" in data:
        data = [data]
    if not isinstance(data, list):
        raise ProfileFileError("no profiles found in this file")
    if len(data) > _MAX_PROFILES:
        raise ProfileFileError("too many profiles in this file")
    profiles = [_parse_profile(raw, n) for n, raw in enumerate(data, 1)]
    names = [p["name"] for p in profiles]
    if len(set(names)) != len(names):
        raise ProfileFileError("the file lists the same profile twice")
    if not profiles:
        raise ProfileFileError("no profiles found in this file")
    return profiles


def unique_profile_name(cfg, name):
    """name, or 'name (2)', 'name (3)'... if it is taken."""
    taken = set(profile_names(cfg))
    n, candidate = 2, name
    while candidate in taken:
        candidate = f"{name} ({n})"
        n += 1
    return candidate


def load_state():
    try:
        with open(STATE_FILE) as fp:
            return json.load(fp)
    except (OSError, ValueError):
        return {}


def save_state(state):
    """Merge state into the state file (other keys are kept)."""
    os.makedirs(CONFIG_DIR, exist_ok=True)
    merged = load_state()
    merged.update(state)
    tmp = STATE_FILE + ".tmp"
    with open(tmp, "w") as fp:
        json.dump(merged, fp)
    os.replace(tmp, STATE_FILE)


def applet_with_defaults(page):
    """Return a page dict with every option filled in from the defaults."""
    merged = copy.deepcopy(APPLET_DEFAULTS.get(page.get("type"), {}))
    merged.update(page)
    return merged


def load():
    try:
        with open(CONFIG_FILE) as fp:
            cfg = json.load(fp)
    except (OSError, ValueError):
        return copy.deepcopy(DEFAULT_CONFIG)
    merged = copy.deepcopy(DEFAULT_CONFIG)
    merged.update(cfg)
    merged["pages"] = [applet_with_defaults(p) for p in merged.get("pages", [])
                       if p.get("type") in APPLET_DEFAULTS]
    return merged


def save(cfg):
    os.makedirs(CONFIG_DIR, exist_ok=True)
    tmp = CONFIG_FILE + ".tmp"
    with open(tmp, "w") as fp:
        json.dump(cfg, fp, indent=2)
    os.replace(tmp, CONFIG_FILE)


def mtime():
    try:
        return os.path.getmtime(CONFIG_FILE)
    except OSError:
        return None


def available_fonts():
    """Map of font name -> .ttf path for the fonts we can rely on."""
    fonts = {}
    for pattern in ("/usr/share/fonts/truetype/dejavu/*.ttf",
                    "/usr/share/fonts/TTF/DejaVu*.ttf",
                    "/usr/share/fonts/truetype/liberation/*.ttf",
                    "/usr/share/fonts/liberation/*.ttf"):
        for path in glob.glob(pattern):
            name = os.path.splitext(os.path.basename(path))[0]
            if "Oblique" in name or "Italic" in name or "Math" in name:
                continue
            fonts[name] = path
    return dict(sorted(fonts.items()))


def font_path(name):
    return available_fonts().get(name) or available_fonts().get(
        "DejaVuSans-Bold")
