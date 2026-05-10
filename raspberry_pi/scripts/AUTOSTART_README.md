# Auto-Start on Raspberry Pi Boot

This folder ships two files that together make `run_gui_simulation.py` launch automatically when the Pi's desktop session begins, plus a Shut Down button in the GUI for a clean power-off.

| File | Purpose |
|---|---|
| `start_app.sh` | Bash launcher: activates the venv, waits for the desktop to be up, runs the app, logs to `logs/autostart.log`, retries on crash. |
| `elderly-home.desktop` | XDG autostart entry pointing at `start_app.sh`. Works on both Wayfire (Bookworm default) and X11 / LXDE. |

## One-time install on the Pi

These commands assume the project lives at `/home/fypuser/elderly-home-automation/` (the path used elsewhere in this repo). If your username or path differs, edit `elderly-home.desktop`'s `Exec=` line accordingly.

```bash
cd ~/elderly-home-automation

# 1. Make the launcher executable.
chmod +x raspberry_pi/scripts/start_app.sh

# 2. Create the per-user autostart folder if it doesn't exist.
mkdir -p ~/.config/autostart

# 3. Drop the autostart entry where the desktop session looks for it.
cp raspberry_pi/scripts/elderly-home.desktop ~/.config/autostart/

# 4. (Sanity check) verify file modes.
ls -l raspberry_pi/scripts/start_app.sh ~/.config/autostart/elderly-home.desktop
```

That's it. The next time the Pi boots into the desktop, the GUI will launch automatically. The first run will be ~5 seconds delayed by `sleep 5` in `start_app.sh` so the compositor has time to initialise (avoids fullscreen-on-half-initialised-display glitches).

## Verifying it works

After rebooting:

```bash
# Tail the autostart log to see what happened
tail -f ~/elderly-home-automation/logs/autostart.log
```

You should see lines like:
```
[2026-05-10 03:12:01] Elderly Home Automation - autostart launcher
[2026-05-10 03:12:01] PROJECT_ROOT = /home/fypuser/elderly-home-automation
[2026-05-10 03:12:06] Starting run_gui_simulation.py (attempt 1/3)
```

## Disabling / removing autostart

```bash
rm ~/.config/autostart/elderly-home.desktop
```

The GUI will no longer launch automatically; you can still start it manually with `python raspberry_pi/run_gui_simulation.py` from inside the venv.

## Shut Down button

A small `Shut Down` button appears on the top-right of the status bar (next to the clock). Pressing it:

1. Asks for confirmation (Yes / No).
2. On Yes: queues `sudo shutdown -h now` then closes the Tk window. The existing cleanup in `run_gui_simulation.py`'s `finally:` block stops the sensor monitor, fan PWM, lighting GPIO. The Pi powers off cleanly within ~5-15 seconds.

### Passwordless sudo for shutdown

The button calls `sudo shutdown -h now`. On a stock Raspberry Pi OS Desktop install, the default user (`pi`, `fypuser`, etc.) has passwordless sudo enabled in `/etc/sudoers.d/010_pi-nopasswd`, so the command works as-is.

If your Pi has been hardened to require a sudo password and you want the button to keep working:

```bash
# As root: add a sudoers drop-in granting passwordless shutdown to fypuser only.
sudo visudo -f /etc/sudoers.d/020-elderly-home-shutdown
```

…and add this single line:

```
fypuser ALL=(root) NOPASSWD: /sbin/shutdown
```

Save and exit. The button will work without prompting for a password.

## Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| Nothing launches at boot | `elderly-home.desktop` not in `~/.config/autostart/`, or `Exec=` path is wrong | Re-run step 3 above; double-check the path in the .desktop file matches your username |
| `logs/autostart.log` says "required file not found: .../venv/bin/activate" | venv is at a different path than `<project>/venv` | Update `VENV_ACTIVATE` near the top of `start_app.sh` |
| GUI launches but immediately crashes | Run `python run_gui_simulation.py` manually in a terminal to see the traceback; same logs go to `logs/autostart.log` after the next reboot | Fix per-traceback |
| Shut Down button does nothing | `sudo` prompts for a password and there's no terminal to type it into | Apply the sudoers drop-in above |
| Shut Down button closes the app but the Pi stays on | `shutdown` command not in `PATH` for the python user, or wrong absolute path | The launcher uses `/sbin/shutdown` implicitly via `sudo shutdown` - make sure `/sbin` is on the user's PATH, or change the Python call in `_trigger_shutdown` to `['sudo', '/sbin/shutdown', '-h', 'now']` |
