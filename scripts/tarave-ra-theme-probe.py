#!/usr/bin/env python3
"""Isolated, manual PlayStation-X RetroAchievements compatibility probe for Tarave.
No Batocera installer, no persistent API key, no modifications to RetroArch.
"""
import argparse
import getpass
import importlib.util
import os
from pathlib import Path
import subprocess
import sys
import urllib.request

ROOT = Path.home() / ".local/share/batocera-es-test/.emulationstation"
THEME = ROOT / "themes/PlayStation-X-RA-test"
CFG = Path("/opt/retropie/configs/all/retroarch.cfg")
URL = "https://github.com/pajarorrojo/es-theme-PlayStation-X.git"

def account():
    values = {}
    with CFG.open(encoding="utf-8") as stream:
        for line in stream:
            key, sep, value = line.partition("=")
            key = key.strip()
            if sep and key in ("cheevos_enable", "cheevos_username"):
                value = value.strip()
                if value.startswith('"'):
                    value = value[1:].split('"', 1)[0]
                else:
                    value = value.split("#", 1)[0].split(";", 1)[0].strip()
                values[key] = value
    return values.get("cheevos_enable", "").lower() in ("true", "1"), values.get("cheevos_username", "")

def prepare():
    if not ROOT.is_dir():
        raise RuntimeError("Tarave private configuration does not exist.")
    THEME.parent.mkdir(parents=True, exist_ok=True)
    if not THEME.exists():
        subprocess.run(["git", "clone", "--depth", "1", URL, str(THEME)], check=True)
    if not (THEME / "retroachievements-addons/ra-addon.py").is_file():
        raise RuntimeError("Test theme is incomplete; inspect the directory before retrying.")
    if (THEME / ".git").exists():
        subprocess.run(["git", "-C", str(THEME), "rev-parse", "--short", "HEAD"], check=True)
    print("Select PlayStation-X-RA-test in Tarave. Original theme is untouched.")

def request(path):
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open("http://127.0.0.1:1234" + path, timeout=3) as response:
        return response.status

def diagnose():
    print("Tarave directory:", ROOT)
    print("Test theme:", THEME.is_dir())
    enabled, username = account()
    print("RetroAchievements enabled:", enabled)
    print("RetroAchievements username configured:", bool(username))
    try:
        print("Tarave /isIdle HTTP:", request("/isIdle"))
    except OSError:
        print("HTTP service not ready; run this with Tarave open and idle.")
    import xml.etree.ElementTree as ET
    files = {p.parent.name: p for p in (Path.home() / "RetroPie/roms").glob("*/gamelist.xml")}
    files.update({p.parent.name: p for p in (ROOT / "gamelists").glob("*/gamelist.xml")})
    count = 0
    for path in files.values():
        try:
            count += sum(int(v.text or "0") > 0 for v in ET.parse(path).iter("cheevosId") if (v.text or "").isdigit())
        except (OSError, ET.ParseError, ValueError):
            print("Unreadable gamelist:", path.parent.name)
    print("Games with cheevosId:", count)

def profile():
    enabled, username = account()
    if not enabled or not username:
        raise RuntimeError("Enable RetroAchievements and set the username in RetroArch first.")
    addon = THEME / "retroachievements-addons/ra-addon.py"
    if not addon.is_file():
        raise RuntimeError("Run prepare first.")
    if not sys.stdin.isatty():
        raise RuntimeError("Run profile interactively in a terminal.")
    key = getpass.getpass("RetroAchievements Web API Key (not stored): ").strip()
    if not key:
        raise RuntimeError("No key entered.")
    # Load the user-installed upstream addon without invoking its Batocera main().
    sys.dont_write_bytecode = True
    spec = importlib.util.spec_from_file_location("playstation_x_ra", addon)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    try:
        module.validate_theme(THEME)
        data = module.fetch({"api_key": key, "username": username})
        module.render(addon.parent / "ra-counter.generated.xml", data, username)
    except Exception:
        # Upstream exceptions may include a URL with the key. Do not print them.
        raise RuntimeError("Profile fetch/render failed. Check the API key, network and upstream addon compatibility.") from None
    finally:
        del key
    print("Profile generated (Hardcore, Softcore and available rank/contacts).")
    print("Use Update Games Lists in Tarave, then enable the theme RA options.")
    print("No hooks installed; no game progress imported; API key not stored.")

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("prepare", "diagnose", "profile"))
    args = parser.parse_args()
    try:
        {"prepare": prepare, "diagnose": diagnose, "profile": profile}[args.action]()
    except (OSError, RuntimeError, subprocess.CalledProcessError):
        # Avoid printing secrets from external exceptions.
        print("Probe stopped. Check the requested action, paths and permissions.", file=sys.stderr)
        return 1
    return 0

if __name__ == "__main__":
    sys.exit(main())
