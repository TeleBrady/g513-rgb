"""Desktop integration: udev permission rule, background service, app launcher entry."""
from __future__ import annotations

import os
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

PACKAGE_DIR = Path(__file__).resolve().parent
UDEV_RULE = PACKAGE_DIR / "data" / "99-g513.rules"
ICON_SRC = PACKAGE_DIR / "data" / "g513-rgb.svg"
UDEV_DEST = Path("/etc/udev/rules.d/99-g513.rules")

SERVICE = "g513-rgb"
_XDG_CONFIG = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
_XDG_DATA = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")
UNIT = _XDG_CONFIG / "systemd" / "user" / f"{SERVICE}.service"
DESKTOP = _XDG_DATA / "applications" / "g513-rgb.desktop"
ICON_DEST = _XDG_DATA / "icons" / "hicolor" / "scalable" / "apps" / "g513-rgb.svg"


def launch_command(*args: str) -> tuple[list[str], dict[str, str]]:
    """Command (and extra environment) that runs `g513-rgb <args>` from any context.

    Prefers the installed entry point; falls back to `python -m g513rgb` with PYTHONPATH set,
    so running from a source checkout works too."""
    exe = shutil.which("g513-rgb")
    if exe:
        return [exe, *args], {}
    return [sys.executable, "-m", "g513rgb", *args], {"PYTHONPATH": str(PACKAGE_DIR.parent)}


def engine_env() -> dict[str, str]:
    merged = dict(os.environ)
    merged["PYTHONPATH"] = os.pathsep.join(filter(None, [str(PACKAGE_DIR.parent), os.environ.get("PYTHONPATH")]))
    return merged


# --- udev ---------------------------------------------------------------------
def udev_rule_installed() -> bool:
    return UDEV_DEST.exists()


def install_udev_rule() -> bool:
    """Install the permission rule via pkexec (graphical password prompt). Returns success."""
    cmd = (f"install -m 644 {shlex.quote(str(UDEV_RULE))} {shlex.quote(str(UDEV_DEST))} "
           "&& udevadm control --reload && udevadm trigger --subsystem-match=hidraw")
    try:
        return subprocess.run(["pkexec", "sh", "-c", cmd]).returncode == 0
    except FileNotFoundError:  # no pkexec
        return False


def udev_manual_command() -> str:
    return (f"sudo install -m 644 {shlex.quote(str(UDEV_RULE))} {UDEV_DEST} && "
            "sudo udevadm control --reload && sudo udevadm trigger --subsystem-match=hidraw")


# --- systemd user service -----------------------------------------------------
def _systemctl(*args: str) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(["systemctl", "--user", *args], capture_output=True, text=True)
    except FileNotFoundError:
        return subprocess.CompletedProcess(args, 1, "", "systemctl not found")


def service_enabled() -> bool:
    return _systemctl("is-enabled", SERVICE).returncode == 0


def set_service(enabled: bool) -> None:
    """Install + enable (starts now and at every login), or disable + stop + remove."""
    if enabled:
        argv, env = launch_command("engine")
        env_line = "".join(f"Environment={k}={v}\n" for k, v in env.items())
        UNIT.parent.mkdir(parents=True, exist_ok=True)
        UNIT.write_text(
            "[Unit]\nDescription=Logitech G513 keyboard lighting (g513-rgb)\n\n"
            f"[Service]\nExecStart={shlex.join(argv)}\n{env_line}"
            "Restart=on-failure\nRestartSec=3\n\n"
            "[Install]\nWantedBy=default.target\n")
        _systemctl("daemon-reload")
        r = _systemctl("enable", "--now", SERVICE)
    else:
        r = _systemctl("disable", "--now", SERVICE)
        UNIT.unlink(missing_ok=True)
        _systemctl("daemon-reload")
    if r.returncode != 0:
        raise RuntimeError(r.stderr.strip() or "systemctl failed")


# --- launcher entry -----------------------------------------------------------
def install_desktop_entry() -> Path:
    icon_name = "input-keyboard"
    if ICON_SRC.exists():
        ICON_DEST.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ICON_SRC, ICON_DEST)
        icon_name = "g513-rgb"

    argv, env = launch_command()
    exec_line = shlex.join(argv)
    if env:
        exec_line = "env " + " ".join(f"{k}={shlex.quote(v)}" for k, v in env.items()) + " " + exec_line
    DESKTOP.parent.mkdir(parents=True, exist_ok=True)
    DESKTOP.write_text(
        "[Desktop Entry]\nType=Application\nName=G513 RGB\n"
        "Comment=Per-key lighting for the Logitech G513 keyboard\n"
        f"Exec={exec_line}\nIcon={icon_name}\nTerminal=false\n"
        "StartupWMClass=g513-rgb\n"
        "Categories=Settings;HardwareSettings;\nKeywords=keyboard;rgb;led;logitech;lighting;\n")
    return DESKTOP
