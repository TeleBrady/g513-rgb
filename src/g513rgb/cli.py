"""g513-rgb command line. With no arguments, opens the app."""
from __future__ import annotations

import argparse
import sys

from . import __version__, config, system
from .effects import FX_DEFAULTS, FX_TYPES, HW_EFFECTS
from .engine import apply_once, engine_running, read_status, run
from .layout import SECTION_KEYS, SECTIONS
from .presets import PRESET_MAP, PRESETS, build_preset
from .protocol import ALL_KEYS, DeviceError, parse_color, resolve_key, to_hex

EPILOG = """examples:
  g513-rgb                                  open the app
  g513-rgb all ff0000                       every key red
  g513-rgb keys w,a,s,d=00ff00 esc=ff0000
  g513-rgb section arrows 0000ff
  g513-rgb brightness 75                    dim overall lighting to 75%
  g513-rgb preset apply cyberpunk           load a built-in theme
  g513-rgb profile save gaming              save current layout as a profile
  g513-rgb profile load gaming              switch to a saved profile
  g513-rgb add-effect wave fkeys --color 00e1ff --period 3000
  g513-rgb effect breathing --color 00ffff --period 3000
  g513-rgb effect none                      back to per-key colors

Changes are saved and survive restarts. If the engine is running (app open or background
service), it applies them; otherwise they are applied directly.
"""


def _color(value: str) -> str:
    try:
        return to_hex(parse_color(value))
    except ValueError as e:
        raise argparse.ArgumentTypeError(str(e)) from None


def _brightness_arg(value: str) -> int:
    try:
        n = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError(f"brightness must be an integer 0-100, got {value!r}") from None
    if not 0 <= n <= 100:
        raise argparse.ArgumentTypeError(f"brightness must be between 0 and 100, got {n}")
    return n


def _resolve_target_keys(spec: str) -> list[str]:
    low = spec.strip().lower()
    if low == "all":
        return list(ALL_KEYS)
    if low in SECTION_KEYS:
        return list(SECTION_KEYS[low])
    keys = []
    seen = set()
    for part in spec.split(","):
        k = resolve_key(part)
        if k not in seen:
            seen.add(k)
            keys.append(k)
    return keys


def _commit(cfg: dict) -> None:
    config.save(cfg)
    if engine_running():
        return
    try:
        apply_once()
    except DeviceError as e:
        sys.exit(f"Saved, but could not apply: {e}")


def _print_status(cfg: dict) -> None:
    running = engine_running()
    st = read_status()
    if running and st:
        conn = "Connected" if st.get("ok") else f"Error ({st.get('msg', 'unknown')})"
    elif running:
        conn = "Engine running"
    else:
        conn = "Engine idle (not running)"
    svc = "enabled" if system.service_enabled() else "disabled"
    hw = cfg["hardware"]
    hw_str = f"{HW_EFFECTS[hw['effect']]} ({hw['period']} ms)" if hw else "None (per-key)"
    print(f"g513-rgb {__version__}")
    print(f"  Keyboard:   {conn}")
    print(f"  Service:    {svc}")
    print(f"  Profile:    {cfg.get('active_profile') or '(custom)'}")
    print(f"  Brightness: {cfg.get('brightness', 100)}%")
    print(f"  Built-in:   {hw_str}")
    if cfg["effects"]:
        print(f"  Effects:    {len(cfg['effects'])} layer(s)")
        for i, fx in enumerate(cfg["effects"], 1):
            state = "" if fx.get("enabled", True) else " [muted]"
            print(f"    {i}. {FX_TYPES[fx['type']]} · {len(fx['keys'])} keys · {fx['period']} ms{state}")
    else:
        print("  Effects:    None")


def main(argv: list[str] | None = None) -> None:
    argv = sys.argv[1:] if argv is None else argv
    if not argv:
        from .gui import main as gui_main
        gui_main()
        return

    ap = argparse.ArgumentParser(prog="g513-rgb", description="Logitech G513 lighting control.",
                                 epilog=EPILOG, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--version", action="version", version=f"g513-rgb {__version__}")
    sub = ap.add_subparsers(dest="cmd", metavar="command")

    sub.add_parser("gui", help="open the app (default)")
    p = sub.add_parser("all", help="set every key to one color")
    p.add_argument("color", type=_color)
    p = sub.add_parser("keys", help="set keys: name[,name...]=RRGGBB ...")
    p.add_argument("specs", nargs="+", metavar="KEYS=COLOR")
    p = sub.add_parser("section", help="set a section: " + ", ".join(SECTION_KEYS))
    p.add_argument("section", choices=list(SECTION_KEYS))
    p.add_argument("color", type=_color)
    p = sub.add_parser("brightness", help="get or set global brightness (0-100)")
    p.add_argument("level", nargs="?", type=_brightness_arg, metavar="0-100")

    p = sub.add_parser("add-effect", help="add a per-key effect layer: " + ", ".join(FX_TYPES))
    p.add_argument("type", choices=list(FX_TYPES))
    p.add_argument("target", help="keys (w,a,s,d), section name, or 'all'")
    p.add_argument("--period", type=int, help="cycle length in ms")
    p.add_argument("--color", type=_color, help="secondary color (RRGGBB)")
    p.add_argument("--spread", type=float, help="spatial spread for wave/rainbow (0-4)")
    sub.add_parser("clear-effects", help="remove all per-key effect layers")

    p = sub.add_parser("effect", help="built-in effect: " + ", ".join([*HW_EFFECTS, "none"]))
    p.add_argument("effect", choices=[*HW_EFFECTS, "none"])
    p.add_argument("--color", type=_color, help="breathing color (RRGGBB)")
    p.add_argument("--period", type=int, help="cycle length in ms (default 5000)")

    p = sub.add_parser("preset", help="list or apply built-in lighting presets")
    p_sub = p.add_subparsers(dest="preset_cmd", required=True)
    p_sub.add_parser("list", help="list built-in presets")
    pa = p_sub.add_parser("apply", help="apply a built-in preset")
    pa.add_argument("name", choices=list(PRESET_MAP))

    p = sub.add_parser("profile", help="manage saved lighting profiles")
    pr_sub = p.add_subparsers(dest="profile_cmd", required=True)
    pr_sub.add_parser("list", help="list saved profiles")
    ps = pr_sub.add_parser("save", help="save current lighting as a profile")
    ps.add_argument("name")
    pl = pr_sub.add_parser("load", help="load a saved profile")
    pl.add_argument("name")
    pd = pr_sub.add_parser("delete", help="delete a saved profile")
    pd.add_argument("name")

    sub.add_parser("status", help="show current lighting and engine status")
    sub.add_parser("apply", help="apply the saved lighting once")
    sub.add_parser("list", help="list key, section, and preset names")
    sub.add_parser("engine", help="run the lighting engine in the foreground")
    p = sub.add_parser("service", help="background service that keeps effects running")
    p.add_argument("state", choices=["on", "off", "status"])
    sub.add_parser("install-udev", help="allow your user to control the keyboard without sudo")
    sub.add_parser("install-desktop", help="add G513 RGB to your app launcher")

    a = ap.parse_args(argv)
    cfg = config.load()

    if a.cmd == "gui":
        from .gui import main as gui_main
        gui_main()
    elif a.cmd == "all":
        cfg["keys"] = {k: a.color for k in ALL_KEYS}
        _commit(cfg)
    elif a.cmd == "keys":
        for spec in a.specs:
            names, sep, col = spec.partition("=")
            if not sep:
                ap.error(f"expected KEYS=COLOR, got {spec!r}")
            try:
                color = _color(col)
                for n in names.split(","):
                    cfg["keys"][resolve_key(n)] = color
            except (ValueError, argparse.ArgumentTypeError) as e:
                ap.error(str(e))
        _commit(cfg)
    elif a.cmd == "section":
        for k in SECTION_KEYS[a.section]:
            cfg["keys"][k] = a.color
        _commit(cfg)
    elif a.cmd == "brightness":
        if a.level is None:
            print(f"{cfg.get('brightness', 100)}%")
        else:
            cfg["brightness"] = a.level
            _commit(cfg)
    elif a.cmd == "add-effect":
        try:
            keys = _resolve_target_keys(a.target)
        except ValueError as e:
            ap.error(str(e))
        defaults = FX_DEFAULTS[a.type]
        layer: dict = {
            "type": a.type,
            "keys": keys,
            "period": max(50, a.period if a.period is not None else defaults["period"]),
            "enabled": True,
        }
        if "color" in defaults:
            layer["color"] = a.color or defaults["color"]
        if "spread" in defaults:
            layer["spread"] = max(0.0, min(4.0, a.spread if a.spread is not None else defaults["spread"]))
        cfg["effects"].append(layer)
        _commit(cfg)
    elif a.cmd == "clear-effects":
        cfg["effects"] = []
        _commit(cfg)
    elif a.cmd == "effect":
        if a.effect == "none":
            cfg["hardware"] = None
        else:
            old = cfg["hardware"] or {"color": config.DEFAULT_COLOR, "period": 5000}
            cfg["hardware"] = {
                "effect": a.effect,
                "color": a.color or old["color"],
                "period": max(100, a.period if a.period is not None else old["period"]),
            }
        _commit(cfg)
    elif a.cmd == "preset":
        if a.preset_cmd == "list":
            for pid, label, desc, _, _ in PRESETS:
                print(f"  {pid:<12} {label:<16} {desc}")
        elif a.preset_cmd == "apply":
            config.apply_snapshot(cfg, build_preset(a.name))
            cfg["active_profile"] = None
            _commit(cfg)
    elif a.cmd == "profile":
        if a.profile_cmd == "list":
            profiles = cfg.get("profiles") or {}
            if not profiles:
                print("No saved profiles.")
            else:
                active = cfg.get("active_profile")
                for name in sorted(profiles):
                    marker = "*" if name == active else " "
                    print(f" {marker} {name}")
        elif a.profile_cmd == "save":
            try:
                saved = config.save_profile(cfg, a.name)
            except ValueError as e:
                ap.error(str(e))
            config.save(cfg)
            print(f"Saved profile {saved!r}")
        elif a.profile_cmd == "load":
            if not config.load_profile(cfg, a.name):
                sys.exit(f"Profile not found: {a.name!r}")
            _commit(cfg)
        elif a.profile_cmd == "delete":
            if not config.delete_profile(cfg, a.name):
                sys.exit(f"Profile not found: {a.name!r}")
            config.save(cfg)
            print(f"Deleted profile {a.name!r}")
    elif a.cmd == "status":
        _print_status(cfg)
    elif a.cmd == "apply":
        try:
            apply_once()
        except DeviceError as e:
            sys.exit(str(e))
    elif a.cmd == "list":
        print("keys:", " ".join(ALL_KEYS))
        print("sections:")
        for sid, label, keys in SECTIONS:
            print(f"  {sid:<12} {label}: {' '.join(keys)}")
        print("presets:")
        for pid, label, desc, _, _ in PRESETS:
            print(f"  {pid:<12} {label}: {desc}")
    elif a.cmd == "engine":
        run()
    elif a.cmd == "service":
        if a.state == "status":
            print("enabled" if system.service_enabled() else "disabled")
        else:
            try:
                system.set_service(a.state == "on")
            except RuntimeError as e:
                sys.exit(str(e))
    elif a.cmd == "install-udev":
        if not system.install_udev_rule():
            sys.exit("Could not install automatically. Run:\n  " + system.udev_manual_command())
        print("Installed. Replug the keyboard if it is not picked up immediately.")
    elif a.cmd == "install-desktop":
        print(f"Added {system.install_desktop_entry()}")
    else:
        ap.print_help()
