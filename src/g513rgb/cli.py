"""g513-rgb command line. With no arguments, opens the app."""
from __future__ import annotations

import argparse
import sys

from . import __version__, config, system
from .effects import HW_EFFECTS
from .engine import apply_once, engine_running, run
from .layout import SECTION_KEYS, SECTIONS
from .protocol import ALL_KEYS, DeviceError, parse_color, resolve_key, to_hex

EPILOG = """examples:
  g513-rgb                              open the app
  g513-rgb all ff0000                   every key red
  g513-rgb keys w,a,s,d=00ff00 esc=ff0000
  g513-rgb section arrows 0000ff
  g513-rgb effect breathing --color 00ffff --period 3000
  g513-rgb effect none                  back to per-key colors

Changes are saved and survive restarts. If the engine is running (app open or background
service), it applies them; otherwise they are applied directly.
"""


def _color(value: str) -> str:
    try:
        return to_hex(parse_color(value))
    except ValueError as e:
        raise argparse.ArgumentTypeError(str(e)) from None


def _commit(cfg: dict) -> None:
    config.save(cfg)
    if engine_running():
        return
    try:
        apply_once()
    except DeviceError as e:
        sys.exit(f"Saved, but could not apply: {e}")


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
    p = sub.add_parser("effect", help="built-in effect: " + ", ".join([*HW_EFFECTS, "none"]))
    p.add_argument("effect", choices=[*HW_EFFECTS, "none"])
    p.add_argument("--color", type=_color, help="breathing color (RRGGBB)")
    p.add_argument("--period", type=int, help="cycle length in ms (default 5000)")
    p = sub.add_parser("clear-effects", help="remove all per-key effect layers")
    sub.add_parser("apply", help="apply the saved lighting once")
    sub.add_parser("list", help="list key and section names")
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
    elif a.cmd == "effect":
        if a.effect == "none":
            cfg["hardware"] = None
        else:
            old = cfg["hardware"] or {"color": config.DEFAULT_COLOR, "period": 5000}
            cfg["hardware"] = {"effect": a.effect, "color": a.color or old["color"],
                               "period": a.period or old["period"]}
        _commit(cfg)
    elif a.cmd == "clear-effects":
        cfg["effects"] = []
        _commit(cfg)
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
