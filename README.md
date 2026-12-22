# ⚡ Smart Home Energy Monitoring System (AI power(Repository Name))

[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Streamlit](https://img.shields.io/badge/Streamlit-1.65%2B-FF4B4B?logo=streamlit&logoColor=white)](https://streamlit.io/)
[![ESP32](https://img.shields.io/badge/Firmware-ESP32%20%2F%20C%2B%2B-E7352C?logo=espressif&logoColor=white)](firmware/esp32_energy_node/src/main.cpp)
[![MQTT](https://img.shields.io/badge/Broker-Eclipse%20Mosquitto-3C5280?logo=eclipsemosquitto&logoColor=white)](infra/mosquitto/config/mosquitto.conf)
[![InfluxDB](https://img.shields.io/badge/TimeSeries-InfluxDB%202.7-22ADF6?logo=influxdb&logoColor=white)](docker-compose.yml)
[![Grafana](https://img.shields.io/badge/Dashboards-Grafana-F46800?logo=grafana&logoColor=white)](docker-compose.yml)
[![Home Assistant](https://img.shields.io/badge/Automations-Home%20Assistant-18BCF2?logo=homeassistant&logoColor=white)](infra/homeassistant/configuration.yaml)
[![Docker](https://img.shields.io/badge/Containers-Docker%20Compose-2496ED?logo=docker&logoColor=white)](docker-compose.yml)

> **Repository:** `Smart-Home-Energy-Monitoring-System` · **Mode:** AI power(Repository Name) · **Status:** Ready for Simulation, MQTT & Hardware Bring-Up

---

## 📌 Overview

A modular, non-invasive IoT energy monitoring system following the pipeline:

`CT Clamps / Sensors` → `ESP32 Edge (RMS + NVS)` → `Mosquitto (MQTT)` → `Telegraf` → `InfluxDB v2` → `Grafana & Streamlit` → `Home Assistant Automations`

### Included Outputs & Features
* **Multi-Color Streamlit Command Center (`dashboard/app.py`):** KPI cards (`VA`, `A`, `kWh`, `₹`), capacity gauge, circuit breakdown, tariff & CO₂ projections, standby/overload audit, and CSV/JSON exports.
* **Hardware-Free Simulator (`simulation/sensor_sim.py`):** Multi-circuit load generator (`Mains/HVAC`, `Kitchen`, `Laundry`, `Sockets/Standby`) logging to `data/energy_telemetry.csv`.
* **ESP32 Firmware (`firmware/esp32_energy_node/src/main.cpp`):** ~4 kHz sampling, dynamic DC-offset removal, NVS calibration (`cal_i`), `wh_total` integration, and MQTT LWT/JSON publishing.
* **Observability & Automation Stack (`infra/` + `docker-compose.yml`):** Mosquitto, InfluxDB 2.7, Telegraf, Grafana, and Home Assistant overnight standby alerts.

---

## 📁 Folder Structure

```text
Smart-Home-Energy-Monitoring-System/
├── .env                                # Local secrets & tariff config (ignored by Git)
├── .env.example                        # Safe template committed to GitHub
├── .gitignore                          # Ignores .env, venv, logs, and Docker volumes
├── .streamlit/
│   └── config.toml                     # Dark/multi-color Streamlit theme config
├── requirements.txt                    # Python dependencies
├── README.md                           # Project documentation & PowerShell runbook
├── docker-compose.yml                  # Mosquitto, InfluxDB, Telegraf, Grafana, HA
├── assets/                             # README screenshots & circuit diagrams
├── firmware/
│   └── esp32_energy_node/src/main.cpp  # ESP32 RMS & MQTT firmware
├── simulation/
│   └── sensor_sim.py                   # Virtual CT-clamp simulator & CSV logger
├── dashboard/
│   └── app.py                          # Multi-color Streamlit portal
├── infra/
│   ├── mosquitto/config/mosquitto.conf
│   ├── telegraf/telegraf.conf
│   └── homeassistant/
│       ├── configuration.yaml
│       └── automations.yaml
├── data/
│   └── energy_telemetry.csv            # Runtime telemetry log
├── docs/
│   ├── wiring_and_safety.md
│   └── calibration_guide.md
└── outputs/                            # Exported CSV/JSON audit reports

🪟 PowerShell Setup & Run Commands
1. Navigate to Project & Create Virtual Environment
PowerShell

Set-Location "F:\IIT DELHI-1\IIP Projects- Internet of Things-2026\Smart-Home-Energy-Monitoring-System"
Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned

if (Test-Path ".\.venv") { Remove-Item -Recurse -Force ".\.venv" }
python -m venv .venv
.\.venv\Scripts\Activate.ps1

.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

if (-not (Test-Path ".\.env") -and (Test-Path ".\.env.example")) {
  Copy-Item ".\.env.example" ".\.env"
}

2. Run Simulation (Terminal 1)
PowerShell

Set-Location "F:\IIT DELHI-1\IIP Projects- Internet of Things-2026\Smart-Home-Energy-Monitoring-System"
.\.venv\Scripts\python.exe simulation\sensor_sim.py

3. Run Streamlit Dashboard (Terminal 2)
PowerShell

Set-Location "F:\IIT DELHI-1\IIP Projects- Internet of Things-2026\Smart-Home-Energy-Monitoring-System"
.\.venv\Scripts\python.exe -m streamlit run dashboard\app.py

4. Start Docker Telemetry Stack (Optional)
PowerShell

docker compose config
docker compose up -d
docker compose ps

🛡️ Safety, Calibration & Validation

    Non-invasive sensing only: Snap CT clamps around a single insulated conductor; never expose mains terminals.

    Calibration: Verify zero-load Irms < 0.05 A, calibrate cal_i against a known resistive load, and store in NVS.

    Accuracy targets: ≤ 5–8% apparent power with clamps; ≤ 2% true power with PZEM-004T or RS-485 DIN meters (SDM120/SDM630).
