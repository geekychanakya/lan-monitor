# LAN Monitor

A local dashboard for your home network. It lists devices on the LAN, shows presence and WAN latency from this machine, and blocks or restores a device's internet access when the router driver supports it.

One Python process serves both the API and the built web UI on localhost. Nothing leaves your machine except requests to your own router.

## Prerequisites

- macOS. The `local_scan` driver uses `arp` and mDNS. The `mock` and `zte_f670` drivers run anywhere.
- Python 3.9 or newer
- Node.js 20 or newer

## Install

From the repository root:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r backend/requirements.txt

cd web && npm install && cd ..
```

## Configuration

Router host, credentials, and driver come from the environment so anyone can run the app without committing secrets.

**Preferred:** copy `.env.example` to `.env` and edit it. The app loads `.env` from the repository root on startup (shell exports still win).

```bash
cp .env.example .env
# edit LAN_MONITOR_ROUTER_PASSWORD and driver as needed
```

| Variable | Meaning | Default |
| --- | --- | --- |
| `LAN_MONITOR_DRIVER` | `mock`, `local_scan`, `zte_f670`, `zyxel`, or `nokia` | `mock` |
| `LAN_MONITOR_ROUTER_HOST` | Router admin address | `192.168.1.1` |
| `LAN_MONITOR_ROUTER_USERNAME` | Router admin username | `admin` |
| `LAN_MONITOR_ROUTER_PASSWORD` | Router admin password | empty |

Precedence: process environment → `.env` → optional `config.yaml` → built-in defaults.

`config.yaml` is gitignored. Use it only for local preferences like poll interval, WAN probe, and `local_scan` options (copy `config.example.yaml`). With no `.env`, no exports, and no `config.yaml`, the app runs the `mock` driver.

Signing in from the dashboard writes the host, username, password, and `driver: zte_f670` to `config.yaml`, so the app reconnects after a restart. Signing out drops the password from memory and from `config.yaml`, and switches to `local_scan`, or back to `mock` if that was the configured driver. A password set through `LAN_MONITOR_ROUTER_PASSWORD` still signs in again on the next start.

Custom device names live in `device_names.json` at the repository root. That file is gitignored. A missing file means no custom names. The app writes it only when you rename a device.

## Quick start with mock devices

```bash
source .venv/bin/activate
cd web && npm run build && cd ..
LAN_MONITOR_DRIVER=mock uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8765
```

Open http://127.0.0.1:8765/. Five demo devices appear. Block and restore change in-memory state only.

## Run the whole app

Build the UI once, then start one process that serves the API and the UI:

```bash
source .venv/bin/activate
cd web && npm run build && cd ..

cp -n .env.example .env   # once; then set driver/host/password in .env
# Example .env for a ZTE F670L:
#   LAN_MONITOR_DRIVER=zte_f670
#   LAN_MONITOR_ROUTER_HOST=192.168.1.1
#   LAN_MONITOR_ROUTER_USERNAME=admin
#   LAN_MONITOR_ROUTER_PASSWORD=your-admin-password

uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8765
```

Open http://127.0.0.1:8765/. With `local_scan` in `.env`, you can still sign in to a ZTE router from the dashboard's Router login panel.

## Development mode

Run the API with reload in one terminal:

```bash
source .venv/bin/activate
uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8765 --reload
```

Run Vite in a second terminal:

```bash
cd web && npm run dev
```

Open http://127.0.0.1:5173/. Vite proxies `/api` to port 8765.

Run the checks with:

```bash
pip install pytest
cd backend && python -m pytest -q && cd ..
cd web && npx tsc --noEmit
```

## Drivers

- **`mock`**: demo devices with in-memory block and restore. Needs no network or credentials.
- **`local_scan`**: finds neighbors from this Mac with ARP, mDNS, and an optional TCP sweep. It cannot block devices.
- **`zte_f670`**: logs in to a ZTE ZXHN F670L admin UI (built against firmware F670LV9.0) and reads its Wi-Fi and LAN client lists. Block adds a rule for the device's MAC to Firewall > MAC Filter (Black List), which cuts that device's WAN access. Restore deletes the rule. The app refuses to block the machine it runs on or the router itself. It also refuses when the router's MAC filter is in White List mode, or when the filter is off but already lists other devices.
- **`zyxel`**, **`nokia`**: stubs. They report that listing and blocking are unsupported.

## Honest limits

- Per-device bandwidth is not measured. A computer on a switched Wi-Fi network sees only its own traffic. Bandwidth fields always read `unavailable`.
- WAN latency and jitter come from timing TCP connects from this machine to `1.1.1.1:443`, not from the router.
- `local_scan` misses idle devices that haven't talked recently, and it cannot block anything.
- Only the ZTE F670L driver talks to a real router. Zyxel and Nokia need firmware-specific login work.
- Blocking is router-enforced. The app does no ARP spoofing or traffic interception.
- A wrong router password set through the environment is retried on every poll. ZTE routers lock the admin login after repeated failures, so check the password if the dashboard shows a login error.

See `RATIONALE.md` for the stack and driver design choices.
