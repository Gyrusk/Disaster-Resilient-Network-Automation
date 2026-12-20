# Disaster Resilient Network Automation

A self-healing SDN demo: a city network that reroutes emergency traffic before and after a disaster. The dashboard runs a built-in Python emulator, so no Mininet, WSL or admin rights are needed for the demo.

## Run the demo (plug and play)

Needs Python 3.10+ and internet on the first run (pip install; the page also loads fonts and Chart.js from a CDN).

- Windows: `powershell -ExecutionPolicy Bypass -File scripts\run_dashboard.ps1`
- macOS / Linux: `bash scripts/run_dashboard.sh`

The script creates `.venv`, installs `requirements.txt` on the first run, and serves the dashboard at http://localhost:8000. Use `-Port 8001` (Windows) or `bash scripts/run_dashboard.sh 8001` if 8000 is taken.

If running it from a Claude session, start the server in the background (or with the preview tool) and open http://localhost:8000; the command does not exit until stopped.

Manual equivalent: `python -m venv .venv`, `.venv/bin/pip install -r requirements.txt` (Windows: `.venv\Scripts\pip`), then `python -m uvicorn dashboard.server:app --port 8000` from the venv.

## Demo script

1. **Overview** tab: the headline results.
2. **Live demo** tab: pick **Earthquake**, press **Start disaster**. Traffic leaves the danger area during the 3 s warning; nothing is cut. **Reset** restores the network.
3. Open **Change the network**, turn **Early warning** off, run the earthquake again: services now get cut and recover via backups.
4. **How it works** tab: click a switch to see its live backup routes.
5. **Results** tab: all five designs compared.

## Layout

- `core/` emulator, routing, scenarios, Q-learning router
- `dashboard/` FastAPI server (`server.py`) and the static UI (`static/`, design tokens in `tokens.css`)
- `controller/`, `mininet/`, `scripts/run_live.sh` optional live mode (Linux/WSL2 + Mininet)
- `tests/` run with `python -m unittest discover tests`
