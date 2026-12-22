import json
import os
import queue
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.express as px
import streamlit as st
from dotenv import load_dotenv

load_dotenv()

try:
    import paho.mqtt.client as mqtt
    MQTT_AVAILABLE = True
except ImportError:
    MQTT_AVAILABLE = False

ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_CSV = ROOT_DIR / os.getenv("TELEMETRY_CSV_PATH", "data/energy_telemetry.csv")
DEFAULT_TARIFF = float(os.getenv("ELECTRICITY_RATE_PER_KWH", "7.50"))
DEFAULT_STANDBY = float(os.getenv("STANDBY_THRESHOLD_VA", "120"))

st.set_page_config(page_title="Smart Home Energy Monitor", page_icon="⚡", layout="wide")

if "history" not in st.session_state:
    st.session_state.history = pd.DataFrame(
        columns=["timestamp", "node", "circuit", "Irms", "apparent_w", "wh_total"]
    )
if "mqtt_queue" not in st.session_state:
    st.session_state.mqtt_queue = queue.Queue()
if "mqtt_client" not in st.session_state:
    st.session_state.mqtt_client = None


def _on_message(client, userdata, msg):
    try:
        payload = json.loads(msg.payload.decode("utf-8"))
        parts = msg.topic.split("/")
        node = parts[2] if len(parts) > 2 else "node1"
        circuit = parts[3] if len(parts) > 3 else "c1"
        userdata.put_nowait(
            {
                "timestamp": datetime.now(timezone.utc),
                "node": node,
                "circuit": circuit,
                "Irms": float(payload.get("Irms", 0.0)),
                "apparent_w": float(payload.get("apparent_w", 0.0)),
                "wh_total": float(payload.get("wh_total", 0.0)),
            }
        )
    except (json.JSONDecodeError, ValueError, TypeError):
        pass


def start_mqtt(host: str, port: int, topic: str):
    if not MQTT_AVAILABLE:
        st.warning("paho-mqtt is not installed.")
        return
    stop_mqtt()
    client = mqtt.Client(
        callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
        userdata=st.session_state.mqtt_queue,
    )
    client.on_message = _on_message
    client.connect(host, port, keepalive=60)
    client.subscribe(topic)
    client.loop_start()
    st.session_state.mqtt_client = client


def stop_mqtt():
    client = st.session_state.mqtt_client
    if client is not None:
        try:
            client.loop_stop()
            client.disconnect()
        except Exception:
            pass
        st.session_state.mqtt_client = None


def generate_sim_rows() -> list[dict]:
    now = datetime.now(timezone.utc)
    hour = now.hour
    rng = np.random.default_rng()
    profiles = {
        "c1 (Mains/HVAC)": 950.0 if 13 <= hour <= 23 else 220.0,
        "c2 (Kitchen)": 420.0 if hour in (7, 8, 19, 20, 21) else 45.0,
        "c3 (Laundry)": 1800.0 if hour in (9, 10) else 4.0,
        "c4 (Sockets/Standby)": 85.0,
    }
    prev_wh = (
        st.session_state.history.groupby("circuit")["wh_total"].max().to_dict()
        if not st.session_state.history.empty
        else {}
    )
    rows = []
    for name, base_w in profiles.items():
        w = max(0.0, float(base_w + rng.normal(0, base_w * 0.06)))
        wh = float(prev_wh.get(name, 0.0)) + (w / 3600.0)
        rows.append(
            {
                "timestamp": now,
                "node": "node1",
                "circuit": name,
                "Irms": round(w / 230.0, 3),
                "apparent_w": round(w, 1),
                "wh_total": round(wh, 4),
            }
        )
    return rows


st.sidebar.header("Controls")
mode = st.sidebar.radio("Source", ["CSV Log", "Simulated Stream", "Live MQTT"])
tariff = st.sidebar.number_input("Tariff (₹/kWh)", min_value=1.0, max_value=30.0, value=DEFAULT_TARIFF, step=0.5)
standby_va = st.sidebar.slider("Standby Alert (VA)", 20, 500, int(DEFAULT_STANDBY), step=10)
auto_refresh = st.sidebar.checkbox("Auto-refresh (2s)", value=True)

if mode == "Live MQTT":
    host = st.sidebar.text_input("MQTT Host", os.getenv("MQTT_HOST", "127.0.0.1"))
    port = st.sidebar.number_input("Port", 1, 65535, int(os.getenv("MQTT_PORT", "1883")))
    topic = st.sidebar.text_input("Topic", os.getenv("MQTT_TOPIC", "home/energy/+/+"))
    c1, c2 = st.sidebar.columns(2)
    if c1.button("Connect"):
        start_mqtt(host, int(port), topic)
    if c2.button("Disconnect"):
        stop_mqtt()
else:
    stop_mqtt()

if mode == "CSV Log":
    if DEFAULT_CSV.exists():
        df_csv = pd.read_csv(DEFAULT_CSV)
        df_csv["timestamp"] = pd.to_datetime(df_csv["timestamp"], errors="coerce")
        st.session_state.history = df_csv.dropna(subset=["timestamp"]).tail(2000)
elif mode == "Simulated Stream":
    st.session_state.history = (
        pd.concat([st.session_state.history, pd.DataFrame(generate_sim_rows())], ignore_index=True)
        .tail(2000)
        .reset_index(drop=True)
    )
else:
    drained = []
    while not st.session_state.mqtt_queue.empty():
        drained.append(st.session_state.mqtt_queue.get_nowait())
    if drained:
        st.session_state.history = (
            pd.concat([st.session_state.history, pd.DataFrame(drained)], ignore_index=True)
            .tail(2000)
            .reset_index(drop=True)
        )

st.title("⚡ Smart Home Energy Monitoring System")
df = st.session_state.history.copy()
if df.empty:
    st.info("No rows yet. Run `python simulation/sensor_sim.py` or switch to Simulated Stream.")
    st.stop()

df["timestamp"] = pd.to_datetime(df["timestamp"])
latest = df.sort_values("timestamp").groupby("circuit", as_index=False).last()

total_va = float(latest["apparent_w"].sum())
total_i = float(latest["Irms"].sum())
total_kwh = float(latest["wh_total"].sum()) / 1000.0
est_cost = total_kwh * tariff

m1, m2, m3, m4 = st.columns(4)
m1.metric("Total Power", f"{total_va:.1f} VA")
m2.metric("Total Current", f"{total_i:.2f} A")
m3.metric("Energy", f"{total_kwh:.3f} kWh")
m4.metric("Estimated Cost", f"₹{est_cost:.2f}")

if datetime.now().hour < 6:
    flagged = latest[latest["apparent_w"] > standby_va]["circuit"].tolist()
    if flagged:
        st.error(f"Overnight standby > {standby_va} VA: {', '.join(flagged)}")

left, right = st.columns([2, 1])
with left:
    st.plotly_chart(px.line(df.tail(400), x="timestamp", y="apparent_w", color="circuit"), use_container_width=True)
with right:
    st.plotly_chart(px.bar(latest, x="circuit", y="apparent_w", color="circuit", text_auto=".1f"), use_container_width=True)

st.dataframe(df.sort_values("timestamp", ascending=False).head(100), use_container_width=True)

out_file = ROOT_DIR / "outputs" / "latest_report.csv"
out_file.parent.mkdir(parents=True, exist_ok=True)
st.download_button(
    "Export CSV",
    data=df.to_csv(index=False).encode("utf-8"),
    file_name="energy_telemetry_export.csv",
    mime="text/csv",
)

if auto_refresh:
    time.sleep(2)
    st.rerun()