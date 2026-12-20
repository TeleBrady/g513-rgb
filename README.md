# g513-rgb

Per-key RGB lighting for the **Logitech G513** keyboard on Linux: a desktop app with a sculpted 3D clickable keyboard map, layered animated effects, one-click lighting presets and profiles, live built-in hardware effect previews, and a scriptable CLI. No Logitech software needed (G HUB doesn't run on Linux anyway).

![G513 RGB app](docs/screenshot.png)

## Features

- **Sculpted 3D keyboard map:** click, Shift/Ctrl-click, or drag to box-select with live highlight preview; right-click any key to sample its color (eyedropper); hover any key to inspect its name, hex color, and attached effects.
- **Bespoke color controls:** anti-aliased color wheel with live hue-matched brightness gradient bar, hex entry, 16 curated hardware swatches, and a **global brightness** slider that dims or brightens your entire setup without overwriting per-key colors.
- **Per-key effects:** **Blink**, **Pulse**, **Wave**, **Rainbow**, and **Sparkle**, layered on any set of keys with mute/unmute, reorder, and key reassignment. The on-screen map animates in sync with the keyboard.
- **Built-in effects with live preview:** breathing, color cycle, and three wave directions run by the keyboard itself, previewed live right on the keyboard map.
- **Presets, profiles & undo/redo:** 7 curated starter themes (*Cyberpunk*, *Gaming FPS*, *Aurora*, *Sunset Glow*, *Starlight*, *Spectrum Wave*, *Studio White*), named user profiles, and `Ctrl+Z` / `Ctrl+Shift+Z` undo/redo.
- **Keeps your lighting:** settings are saved atomically, live-synced between CLI and GUI, re-applied at login (optional background service), and restored automatically after unplug/replug.
- **CLI** for scripts and keybindings: `g513-rgb keys w,a,s,d=00ff00`, `g513-rgb preset apply cyberpunk`, `g513-rgb brightness 60`.
- Pure Python standard library. Talks to the keyboard directly over `hidraw`, with no external daemons or third-party dependencies.

## Supported hardware

| Device | USB ID | Status |
|---|---|---|
| Logitech G513 Carbon / G513 RGB | `046d:c33c` | Supported (US layout map) |

Other Logitech keyboards in the same family (G512, G610, G810, G Pro) use a very similar protocol, but they are **untested and not enabled**. Pull requests with confirmed testing are welcome.

ISO and ABNT layouts work through the CLI (`nonus_hash`, `nonus_backslash`, `abnt_slash`), but the on-screen map is drawn as US layout.

## Install

Requires Linux and Python 3.9+ with tkinter.

```bash
# 1. tkinter, if your distro packages it separately
sudo dnf install python3-tkinter      # Fedora
sudo apt install python3-tk           # Debian / Ubuntu
sudo pacman -S tk                     # Arch

# 2. the app
pipx install git+https://github.com/TeleBrady/g513-rgb
#    or from a clone:  pipx install .

# 3. let your user access the keyboard without sudo (asks for your password once)
g513-rgb install-udev

# 4. optional: add it to your app launcher (with custom icon)
g513-rgb install-desktop
```

The app also offers to install the udev rule the first time it can't access the keyboard. To install it by hand, copy [`src/g513rgb/data/99-g513.rules`](src/g513rgb/data/99-g513.rules) to `/etc/udev/rules.d/`, then run `sudo udevadm control --reload && sudo udevadm trigger`.

## Usage

### App

```bash
g513-rgb
```

1. **Select keys:** click a key, **Shift/Ctrl-click** to toggle, **drag** to box-select, or use the section chips (Shift-click adds, Ctrl-click toggles) and quick **WASD / Invert / Clear** buttons. **Ctrl+A** selects all and **Esc** clears.
2. **Pick colors:** drag the wheel and live brightness bar, type a hex value, click a swatch, or **right-click any key** on the keyboard map to pick its color. Use **Ctrl+Z / Ctrl+Shift+Z** anytime to undo/redo.
3. **Layer effects:** add **Blink / Pulse / Wave / Rainbow / Sparkle** to your selection, reorder layers (`▲`/`▼`), mute/unmute, or update a layer's keys with **Set keys**.
4. **Presets & profiles:** apply a built-in theme from **Presets ▾**, save your own layouts as named **Profiles**, and adjust overall intensity with the header **Brightness** slider.
5. **Background service:** tick **Keep running in background** so effects keep running after you close the window and your lighting comes back at login.

### Command line

```text
g513-rgb all ff0000                               every key red
g513-rgb keys w,a,s,d=00ff00 esc=ff0000           individual keys
g513-rgb section numpad 0040ff                    a whole section (see: g513-rgb list)
g513-rgb brightness 75                            set (or inspect) global brightness 0-100
g513-rgb add-effect wave fkeys --color 00e1ff     layer a per-key effect
g513-rgb clear-effects                            remove per-key effect layers
g513-rgb effect breathing --color 00ffff --period 3000
g513-rgb effect none                              back to per-key colors
g513-rgb preset list | apply cyberpunk            built-in lighting presets
g513-rgb profile list | save | load | delete      saved user profiles
g513-rgb status                                   show current lighting & engine status
g513-rgb apply                                    re-apply saved lighting
g513-rgb service on|off|status                    background service
```

CLI changes are saved to the same config as the app. If the app or background service is running, both the keyboard and the open GUI pick them up automatically.

## How it works

- **Protocol:** the G513 exposes vendor HID reports on USB interface 1. Report `0x12` (64 bytes) sets up to 14 key colors at a time, report `0x11` (20 bytes) commits them or starts a built-in effect. See [`protocol.py`](src/g513rgb/protocol.py).
- **Engine:** `g513-rgb engine` is the only process that writes to the keyboard. It renders the saved config at 25 fps when effects are active (relaxing to low-overhead polling once static colors settle), sends only keys that changed, reloads the config whenever it changes, and reconnects after a replug. A lock file in `$XDG_RUNTIME_DIR` ensures only one engine runs at a time: the app starts one while it's open, and the background service (`~/.config/systemd/user/g513-rgb.service`) takes over when the app closes.
- **Config:** `~/.config/g513-rgb/config.json`.
- **Volatile lighting:** per-key colors live in the keyboard's RAM and are lost when it loses power. That's why the engine re-applies them.

## Troubleshooting

| Problem | Fix |
|---|---|
| "No write access to /dev/hidrawN" | `g513-rgb install-udev`, then replug the keyboard |
| "G513 keyboard not found" | Check `lsusb` for `046d:c33c`. Wireless/other models aren't supported |
| Colors flicker or get overwritten | Another tool (OpenRGB, g810-led, …) is also writing to the keyboard. Run only one |
| Effects stop when the window closes | Enable **Keep running in background** or run `g513-rgb service on` |
| Service logs | `journalctl --user -u g513-rgb` |

## Development

```bash
git clone https://github.com/TeleBrady/g513-rgb && cd g513-rgb
python3 -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"
pytest
ruff check .
```

The tests don't need a keyboard. They check protocol packets byte by byte, rendering, presets, profiles, undo/redo history, config migration, CLI subcommands, and the engine against a fake device.

## Credits

The report layouts were worked out with the help of [g810-led](https://github.com/MatMoul/g810-led) by MatMoul (GPL-3.0). g513-rgb is an independent implementation and contains no code from that project.

## License

[MIT](LICENSE)

Not affiliated with or endorsed by Logitech. Logitech and G513 are trademarks of Logitech International S.A.
