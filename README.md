<p align="center">
  <img src="assets/logo.svg" alt="WaveDisp Logo" width="150" />
</p>

<p align="center">
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-blue?style=for-the-badge" alt="License: MIT" /></a>
  <img src="https://img.shields.io/badge/Python-3.11+-3776AB?style=for-the-badge&logo=python&logoColor=white" alt="Python" />
  <img src="https://img.shields.io/badge/FastAPI-009688?style=for-the-badge&logo=fastapi&logoColor=white" alt="FastAPI" />
  <img src="https://img.shields.io/badge/React-19-61DAFB?style=for-the-badge&logo=react&logoColor=black" alt="React" />
  <img src="https://img.shields.io/badge/Vite-8-646CFF?style=for-the-badge&logo=vite&logoColor=white" alt="Vite" />
  <img src="https://img.shields.io/badge/Raspberry%20Pi-A22846?style=for-the-badge&logo=raspberrypi&logoColor=white" alt="Raspberry Pi" />
  <img src="https://img.shields.io/badge/Spotify-1DB954?style=for-the-badge&logo=spotify&logoColor=white" alt="Spotify" />
</p>

# WaveDisp

WaveDisp is a comprehensive UI and control dashboard for Raspberry Pi LED matrix displays, built and tested for the Waveshare RGB-Matrix-Px-64x64 P2.5 64x64 HUB75 panel. It pairs a FastAPI backend with a Vite/React frontend dashboard, allowing you to seamlessly switch display modes, tune rendering settings, draw pixels, generate QR codes, and show Spotify album art directly from any browser.

The backend leverages `hzeller/rpi-rgb-led-matrix` to drive the Raspberry Pi hardware, while the interactive UI dashboard can be built and accessed from any network-connected device.

## Features

- **Live Control Dashboard:** React-based UI served by FastAPI or Vite during development for real-time matrix control.
- **Display Modes:** Clock, warning sign, smiley, alarm, matrix rain, Game of Life, Bad Apple, QR code, drawing canvas, Spotify album art, animated Christmas scenes (tree, snowflakes, snowman, sleigh, fireplace, wreath, gift box, gingerbread, and snow globe), and Gaussian light orbs (drift, orbit, lava lamp, pulse, bounce, spiral, aurora, and fireflies).
- **10-Slot Preset Memory:** Save, load, and manage up to 10 distinct configuration presets instantly via the UI.
- **Advanced Clock Layouts:** Configurable 12/24-hour formats, manual vs. stacked positioning, and millisecond rendering options.
- **Hardware Integration:** Persistent JSON config with debounced writes to reduce SD card churn, plus an MJPEG preview stream mirroring the matrix framebuffer.
- **Security & Deployment:** Optional HTTPS, and a streamlined SSH/systemd deployment pipeline for Raspberry Pi.

## Hardware

Tested target:

- Raspberry Pi Zero 2 W
- [Waveshare RGB-Matrix-Px-64x64, P2.5 64x64 variant](https://docs.waveshare.com/RGB-Matrix-Px-64x64?variant=P2.5-64x64)
- Adafruit RGB Matrix Bonnet or compatible wiring
- 5V power supply sized for your panel

Install and configure the matrix driver from the upstream project:

- https://docs.waveshare.com/RGB-Matrix-Px-64x64?variant=P2.5-64x64
- https://github.com/hzeller/rpi-rgb-led-matrix
- https://github.com/hzeller/rpi-rgb-led-matrix/blob/master/wiring.md

If the panel flickers or shows artifacts, increase `gpio_slowdown` in the dashboard UI. Pi Zero 2 W and newer boards often need `2` or higher.

## Backend Setup

Create a Python environment and install the app dependencies:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

On Raspberry Pi hardware, also install the Python bindings for `hzeller/rpi-rgb-led-matrix`. That dependency is intentionally not in `requirements.txt` because it is built from the hardware driver project.

Copy the example environment file:

```bash
cp .env.example .env
```

Start the backend:

```bash
sudo .venv/bin/python backend/main.py
```

The API listens on port `5000` by default.

### Running without a Pi (emulator)

Set `WAVEDISP_EMULATE_MATRIX=true` to replace the hardware driver with an in-process stand-in. Everything renders exactly as on the panel and is visible through the dashboard's live preview, which is handy for UI work, screenshots, and testing on a laptop:

```bash
WAVEDISP_EMULATE_MATRIX=true .venv/bin/python backend/main.py
```

### Tests

```bash
pip install -r requirements-dev.txt
pytest
```

The suite covers config validation, presets, the API (including the security checks), and the render loop (frame skipping, fades, error recovery) using the emulator, so it runs anywhere.

## Architecture

```
main process                                   matrix process (owns the panel)
 ├─ FastAPI / Uvicorn  ─┐                       ├─ render loop (120 Hz cap)
 ├─ scheduler thread    ├─▶ StateStore ─ snapshot ─▶│   skips frames whose content
 └─ Spotify poller     ─┘   (validates,   (shared   │   hasn't changed
                             persists)     memory)  └─ hzeller refresh thread (C++)
        ◀──────────────── latest frame (shared memory) ─ for the live preview
```

- **One writer, shared-memory snapshots.** All config writes happen in the main process through `backend/state.py`, which validates, persists (debounced, atomic writes), and publishes a snapshot to the renderer through `backend/channels.py`. There is no `multiprocessing.Manager` round-trip on the hot path.
- **Frame skipping.** Each mode reports a `frame_key` that changes only when its picture would change. A plain clock redraws once per second, static modes (QR, drawing, album art, off) only on config changes. On a Pi Zero 2 W this took the render thread from ~75% to ~1% CPU for the clock.
- **Supervision.** A failing frame is logged and blanked rather than killing the renderer. If the render process does die, the service exits so systemd restarts it, instead of leaving a healthy-looking dashboard in front of a frozen panel. On shutdown the panel is cleared.

## Configuration Reference (`.env`)

WaveDisp relies on environment variables for deployment and backend configuration. 

| Variable | Default Value | Description |
|---|---|---|
| `WAVEDISP_HOST` | `0.0.0.0` | IP address for the FastAPI backend to listen on. |
| `WAVEDISP_PORT` | `5000` | Port for the backend API and Dashboard. |
| `WAVEDISP_USE_HTTPS` | `false` | Set to `true` to enable HTTPS. Requires cert/key files. |
| `WAVEDISP_CERT_FILE` | `certs/cert.pem` | Path to the HTTPS certificate (if enabled). |
| `WAVEDISP_KEY_FILE` | `certs/key.pem` | Path to the HTTPS private key (if enabled). |
| `WAVEDISP_DASHBOARD_DIST` | `dashboard/dist` | Path to the compiled React dashboard frontend. |
| `WAVEDISP_CONFIG_FILE` | `backend/config.json` | Path where persistent matrix state is saved. |
| `SPOTIFY_REDIRECT_URI` | `http://127.0.0.1:5000/callback` | OAuth redirect URI for Spotify integrations. |
| `RGB_MATRIX_FONTS_DIR` | *(empty)* | Optional path to custom `.bdf` fonts. Overrides default font lookup. |
| `WAVEDISP_FONT_CACHE_DIR` | `backend/.font_cache` | Where compiled `.bdf` fonts are cached. |
| `WAVEDISP_EMULATE_MATRIX` | `false` | Run without LED hardware (see *Running without a Pi*). |
| `WAVEDISP_CORS_ORIGINS` | *(empty)* | Comma-separated extra origins allowed to call the API from a browser. The bundled dashboard does not need this. |
| `PI_USER` | `nick` | SSH user for `deploy.sh` script. |
| `PI_HOST` | `192.168.0.208` | SSH host/IP for `deploy.sh` script. |
| `PI_APP_DIR` | `/opt/wavedisp` | Target remote directory for `deploy.sh` script. |
| `PI_SERVICE_NAME` | `wavedisp` | Target systemd service name for `deploy.sh` script. |

## Dashboard UI Setup

For dashboard development:

```bash
cd dashboard
npm install
npm run dev
```

The dev server proxies `/api` to `http://127.0.0.1:5000`. Point it at the Pi (or an emulator instance) with `WAVEDISP_BACKEND=https://raspberrypi.local:5000 npm run dev`.

For production/static serving through FastAPI:

```bash
cd dashboard
npm run build
```

The backend serves `dashboard/dist` when it exists. Change `WAVEDISP_DASHBOARD_DIST` if your build output lives somewhere else.

## Optional HTTPS

HTTP is the default. To enable HTTPS, create your own cert and key, then update `.env`:

```dotenv
WAVEDISP_USE_HTTPS=true
WAVEDISP_CERT_FILE=certs/cert.pem
WAVEDISP_KEY_FILE=certs/key.pem
```

WaveDisp will exit with a clear error if HTTPS is enabled and either file is missing. Do not commit real certificates or private keys.

## Spotify Mode

Spotify mode uses the Spotify Developer API and stores tokens in `backend/.spotify_caches/`, which is ignored by Git.

By default, register this redirect URI in your Spotify app:

```text
http://127.0.0.1:5000/callback
```

If you enable HTTPS or change the backend port, update `SPOTIFY_REDIRECT_URI` in `.env` and register the exact same URI in the Spotify Developer dashboard.

## Bad Apple Mode

`backend/bad_apple.bin` is generated data and is not committed. To regenerate it locally, you will need `yt-dlp` installed on your system in addition to OpenCV:

```bash
pip install opencv-python numpy
# Make sure yt-dlp is installed and available in your PATH!
python scripts/generate_bad_apple.py
```

If the binary is missing, Bad Apple mode stays blank and logs a message instead of crashing the renderer.

## Deployment

`deploy.sh` is an optional SSH/systemd script to deploy WaveDisp to a remote Raspberry Pi. It assumes you have already prepared Python, Node, the matrix driver, and a virtual environment on the Pi.

1. Ensure your `.env` contains the required deployment variables (`PI_USER`, `PI_HOST`, `PI_APP_DIR`, `PI_SERVICE_NAME`).
2. Copy the service template:
   ```bash
   cp wavedisp.service.example wavedisp.service
   ```
3. Edit your local `wavedisp.service` to point to the correct deployment paths on your Pi.
4. Run the script:
   ```bash
   ./deploy.sh
   ```

   Optional flags:
   - `./deploy.sh --upgrade` (or `-u`): Upgrades remote Python packages to their latest versions.
   - `./deploy.sh --skip-deps`: Skips npm dependency installation locally and pip installation on the Pi for fast code-only deploys.
   - `./deploy.sh --skip-dashboard`: Skips building the React frontend dashboard.

The script never overwrites device-local state on the Pi (`backend/config.json`, Spotify tokens, compiled fonts).

## Security

WaveDisp is designed for a trusted home network and has no login. Within that model:

- The Spotify client secret is stored on the device but never returned by the API.
- Browser requests that change state are only accepted from the dashboard's own origin, so a web page you happen to visit cannot drive the display or read its config. Scripts and automations without an `Origin` header (curl, Home Assistant) are unaffected.
- Every config write is validated (ranges, enums, font file names), so bad input is rejected with `422` instead of reaching the renderer.

If the device is reachable from outside your LAN, put it behind a VPN or an authenticating reverse proxy.

## Home Assistant

WaveDisp can appear in Home Assistant as a light (on/off and brightness) and a mode select, with a ready-made dashboard page. See [docs/HOME_ASSISTANT.md](docs/HOME_ASSISTANT.md).

## API

See [docs/API.md](docs/API.md) for the full API reference and curl examples.

Quick examples:

```bash
curl http://wavedisp.local:5000/api/config
curl -X PATCH http://wavedisp.local:5000/api/config \
  -H "Content-Type: application/json" \
  -d '{"mode":"clock","brightness":35}'
curl -X POST http://wavedisp.local:5000/api/presets/load/slot_1
```

FastAPI also serves interactive OpenAPI docs at `/docs` while the backend is running.

## License

MIT
