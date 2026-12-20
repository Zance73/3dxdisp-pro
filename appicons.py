#!/usr/bin/env python3
# This file is part of spacepilot-pro-lcd. License: GPL-3.0 (see LICENSE).
"""Application icons for the LCD header, found the way the desktop does.

The focused window's class names (from focuswatch) are matched against the
installed .desktop files (by file name or StartupWMClass, case-insensitive),
the entry's Icon= is looked up in the current icon theme, its parents and
hicolor, then /usr/share/pixmaps. PNG is loaded with Pillow; SVG, which most
Plasma themes use, is rasterized with rsvg-convert (librsvg) when available.

Lookups touch the disk, so they run in a background thread and are cached
(also on disk, in ~/.cache/spacepilot-lcd/icons); get() never blocks and
returns None until the icon is ready, then ready() tells the daemon to
redraw.
"""

import configparser
import glob
import os
import re
import shutil
import subprocess
import threading

from PIL import Image

CACHE_DIR = os.path.join(
    os.environ.get("XDG_CACHE_HOME", os.path.expanduser("~/.cache")),
    "spacepilot-lcd", "icons")


def _data_dirs():
    home = os.environ.get("XDG_DATA_HOME",
                          os.path.expanduser("~/.local/share"))
    dirs = [home] + os.environ.get(
        "XDG_DATA_DIRS", "/usr/local/share:/usr/share").split(":")
    dirs += [os.path.join(home, "flatpak/exports/share"),
             "/var/lib/flatpak/exports/share"]
    seen, out = set(), []
    for d in dirs:
        if d and d not in seen and os.path.isdir(d):
            seen.add(d)
            out.append(d)
    return out


def _read_ini(path):
    cp = configparser.ConfigParser(interpolation=None, strict=False)
    cp.optionxform = str
    try:
        cp.read(path, encoding="utf-8")
    except (configparser.Error, OSError, UnicodeDecodeError):
        return None
    return cp


def _icon_theme():
    cfg = os.path.join(os.environ.get("XDG_CONFIG_HOME",
                                      os.path.expanduser("~/.config")),
                       "kdeglobals")
    cp = _read_ini(cfg)
    if cp is not None and cp.has_option("Icons", "Theme"):
        return cp.get("Icons", "Theme")
    return "breeze"


class AppIcons:
    def __init__(self, size=20):
        self.size = size
        self._lock = threading.Lock()
        self._icons = {}           # key -> Image or None (not found)
        self._pending = set()
        self._ready = False
        self._desktop_index = None
        self._rsvg = shutil.which("rsvg-convert")

    def get(self, ids):
        """Icon for a window identified by ids (lower-case class names), or
        None if unknown or not loaded yet."""
        key = tuple(ids)
        if not key:
            return None
        with self._lock:
            if key in self._icons:
                return self._icons[key]
            if key not in self._pending:
                self._pending.add(key)
                threading.Thread(target=self._load, args=(key,),
                                 daemon=True).start()
        return None

    def ready(self):
        """True once after a background lookup has finished."""
        with self._lock:
            r, self._ready = self._ready, False
        return r

    def _load(self, key):
        try:
            img = self._find(key)
        except Exception:
            img = None
        with self._lock:
            self._icons[key] = img
            self._pending.discard(key)
            self._ready = True

    # --- lookup ------------------------------------------------------------

    def _index(self):
        """lower-case desktop id / StartupWMClass -> .desktop path."""
        if self._desktop_index is None:
            index = {}
            for base in reversed(_data_dirs()):   # earlier dirs win
                for path in glob.glob(os.path.join(base, "applications",
                                                   "**", "*.desktop"),
                                      recursive=True):
                    name = os.path.basename(path)[:-len(".desktop")].lower()
                    index[name] = path
                    cp = _read_ini(path)
                    if cp is not None and cp.has_option("Desktop Entry",
                                                        "StartupWMClass"):
                        wm = cp.get("Desktop Entry", "StartupWMClass").lower()
                        index.setdefault(wm, path)
            self._desktop_index = index
        return self._desktop_index

    def _find(self, ids):
        index = self._index()
        names = []
        for i in ids:
            path = index.get(i) or index.get(i.split(".")[-1])
            if path:
                cp = _read_ini(path)
                if cp is not None and cp.has_option("Desktop Entry", "Icon"):
                    names.append(cp.get("Desktop Entry", "Icon").strip())
        names += list(ids)            # many apps name their icon after the class
        for name in names:
            img = self._load_icon(name)
            if img is not None:
                return img
        return None

    def _load_icon(self, name):
        if not name:
            return None
        safe = re.sub(r"[^A-Za-z0-9._-]", "_", name)
        cached = os.path.join(CACHE_DIR, f"{safe}-{self.size}.png")
        if os.path.exists(cached):
            return self._open(cached)
        path = name if os.path.isabs(name) else self._lookup(name)
        if not path or not os.path.exists(path):
            return None
        os.makedirs(CACHE_DIR, exist_ok=True)
        if path.endswith(".svg") or path.endswith(".svgz"):
            if not self._rsvg:
                return None
            px = str(self.size * 2)
            r = subprocess.run([self._rsvg, "-w", px, "-h", px, "-o", cached,
                                path], capture_output=True, timeout=10)
            if r.returncode != 0:
                return None
            return self._open(cached)
        img = self._open(path)
        if img is not None:
            img.save(cached)
        return img

    def _open(self, path):
        try:
            img = Image.open(path).convert("RGBA")
        except Exception:
            return None
        img.thumbnail((self.size, self.size), Image.LANCZOS)
        return img

    def _lookup(self, name):
        """Icon file for name: current theme, its parents, hicolor,
        pixmaps. Prefers PNG at the largest size up to 128 px, else SVG."""
        bases = _data_dirs()
        themes, queue = [], [_icon_theme()]
        while queue:                       # theme + Inherits chain
            t = queue.pop(0)
            if t in themes:
                continue
            themes.append(t)
            for b in bases:
                cp = _read_ini(os.path.join(b, "icons", t, "index.theme"))
                if cp is not None and cp.has_option("Icon Theme", "Inherits"):
                    queue += [x.strip() for x in cp.get(
                        "Icon Theme", "Inherits").split(",") if x.strip()]
        if "hicolor" not in themes:
            themes.append("hicolor")
        for theme in themes:
            pngs, svgs = [], []
            for b in bases:
                root = os.path.join(b, "icons", theme)
                if not os.path.isdir(root):
                    continue
                for ext in ("png", "svg", "svgz"):
                    for p in glob.glob(os.path.join(root, "**",
                                                    f"{name}.{ext}"),
                                       recursive=True):
                        (pngs if ext == "png" else svgs).append(p)
            if pngs:
                def size(p):
                    m = re.search(r"/(\d+)(?:x\d+)?(?:@\d+x?)?/", p)
                    s = int(m.group(1)) if m else 48
                    return (s <= 128, s if s <= 128 else -s)
                return max(pngs, key=size)
            if svgs:
                # Themes draw simplified variants for tiny sizes: take the
                # apps/ variant closest to 24 px ("scalable" counts as 48).
                def closeness(p):
                    m = re.search(r"/(\d+)(?:x\d+)?(?:@\d+x?)?/", p)
                    return ("/apps/" not in p,
                            abs((int(m.group(1)) if m else 48) - 24), p)
                return min(svgs, key=closeness)
        for b in bases:
            for ext in ("png", "svg", "xpm"):
                p = os.path.join(b, "pixmaps", f"{name}.{ext}")
                if os.path.exists(p):
                    return p
        return None
