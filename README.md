# Smart Home Energy Monitoring System

Non-invasive IoT energy monitoring architecture using ESP32 + CT clamps (or Python simulation), MQTT telemetry, InfluxDB/Telegraf/Grafana, Home Assistant automations, and a Streamlit dashboard.

## Folder Layout
- `firmware/esp32_energy_node/src/main.cpp` — RMS sampling, dynamic DC-offset removal, NVS calibration, MQTT JSON publish
- `simulation/sensor_sim.py` — Hardware-free multi-circuit generator writing to `data/energy_telemetry.csv`
- `dashboard/app.py` — Streamlit portal supporting Simulated Stream, Live MQTT, and CSV modes
- `infra/` — Mosquitto, Telegraf, and Home Assistant configurations
- `docs/` — Wiring safety and calibration procedures

## Quick Start (Hardware-Free)
```bash
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env

python simulation/sensor_sim.py
streamlit run dashboard/app.py