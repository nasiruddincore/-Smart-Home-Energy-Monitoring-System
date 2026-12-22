import json
import os
import queue
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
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
OUTPUT_DIR = ROOT_DIR / "outputs"
DEFAULT_TARIFF = float(os.getenv("ELECTRICITY_RATE_PER_KWH", "7.50"))
DEFAULT_CRIT_W = float(os.getenv("CRITICAL_POWER_THRESHOLD_WATTS", "3500"))
DEFAULT_STANDBY_VA = float(os.getenv("STANDBY_THRESHOLD_VA", "120"))
GRID_EMISSION_KG_PER_KWH = 0.82  # Typical grid factor reference for India; adjust per utility

st.set_page_config(
    page_title="Smart Home Energy Monitor",
    page_icon="⚡",
    layout="wide",
)

MULTI_COLOR_CSS = """
<style>
.stApp {
    background:
        radial-gradient(circle at 10% 15%, rgba(34, 211, 238, 0.16), transparent 36%),
        radial-gradient(circle at 88% 12%, rgba(236, 72, 153, 0.16), transparent 38%),
        radial-gradient(circle at 80% 85%, rgba(16, 185, 129, 0.14), transparent 40%),
        radial-gradient(circle at 18% 86%, rgba(245, 158, 11, 0.14), transparent 38%),
        linear-gradient(145deg, #070b14 0%, #0f172a 55%, #17122b 100%) !important;
}

.hero-banner {
    background: linear-gradient(120deg, #06b6d4 0%, #6366f1 42%, #ec4899 82%, #f59e0b 100%);
    padding: 22px 26px;
    border-radius: 18px;
    color: #ffffff;
    margin-bottom: 18px;
    box-shadow: 0 14px 34px rgba(99, 102, 241, 0.25);
}

.hero-banner h1 {
    margin: 0 0 6px 0;
    font-size: 2rem;
    font-weight: 800;
    color: #ffffff !important;
}

.hero-banner p {
    margin: 0;
    font-size: 0.98rem;
    color: rgba(255, 255, 255, 0.94) !important;
}

.kpi-card {
    border-radius: 16px;
    padding: 16px 18px;
    color: #ffffff;
    border: 1px solid rgba(255, 255, 255, 0.14);
    box-shadow: 0 10px 24px rgba(0, 0, 0, 0.28);
}
.kpi-cyan    { background: linear-gradient(135deg, #0891b2, #0284c7); }
.kpi-violet  { background: linear-gradient(135deg, #7c3aed, #db2777); }
.kpi-emerald { background: linear-gradient(135deg, #059669, #0d9488); }
.kpi-amber   { background: linear-gradient(135deg, #d97706, #ea580c); }

.kpi-label { font-size: 0.82rem; opacity: 0.92; text-transform: uppercase; letter-spacing: 0.05em; }
.kpi-value { font-size: 1.75rem; font-weight: 800; margin: 4px 0 2px 0; }
.kpi-sub   { font-size: 0.82rem; opacity: 0.9; }

.glass-panel {
    background: rgba(17, 28, 51, 0.78);
    border: 1px solid rgba(148, 163, 184, 0.18);
    border-radius: 16px;
    padding: 14px 18px;
    margin-bottom: 14px;
}
</style>
"""
st.markdown(MULTI_COLOR_CSS, unsafe_allow_html=True)

if "history" not in st.session_state:
    st.session_state.history = pd.DataFrame(
        columns=["timestamp", "node", "circuit", "voltage_v", "Irms", "apparent_w", "wh_total", "alert"]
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
                "voltage_v": float(payload.get("voltage_v", 230.0)),
                "Irms": float(payload.get("Irms", 0.0)),
                "apparent_w": float(payload.get("apparent_w", 0.0)),
                "wh_total": float(payload.get("wh_total", 0.0)),
                "alert": str(payload.get("alert", "OK")),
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


def normalize_df(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty:
        return df
    df = df.copy()
    rename_map = {
        "power_w": "apparent_w",
        "current_a": "Irms",
        "energy_kwh": "wh_total",
        "status": "alert",
    }
    for src, dst in rename_map.items():
        if src in df.columns and dst not in df.columns:
            df[dst] = df[src]
    if "circuit" not in df.columns:
        df["circuit"] = "c1 (Mains)"
    if "voltage_v" not in df.columns:
        df["voltage_v"] = 230.0
    if "alert" not in df.columns:
        df["alert"] = "OK"
    df["timestamp"] = pd.to_datetime(df["timestamp"], errors="coerce")
    df = df.dropna(subset=["timestamp"])
    for col in ("voltage_v", "Irms", "apparent_w", "wh_total"):
        df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0.0)
    # If legacy energy_kwh was in kWh (very small cumulative), keep as-is only if needed
    return df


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
        v = float(230.0 + rng.normal(0, 1.4))
        wh = float(prev_wh.get(name, 0.0)) + (w / 3600.0)
        rows.append(
            {
                "timestamp": now,
                "node": "node1",
                "circuit": name,
                "voltage_v": round(v, 1),
                "Irms": round(w / max(v, 1.0), 3),
                "apparent_w": round(w, 1),
                "wh_total": round(wh, 4),
                "alert": "CRITICAL" if w >= DEFAULT_CRIT_W else "OK",
            }
        )
    return rows


# Sidebar
st.sidebar.header("⚡ Control Center")
mode = st.sidebar.radio("Telemetry Source", ["CSV Log", "Simulated Stream", "Live MQTT"])
tariff = st.sidebar.number_input("Tariff (₹ / kWh)", min_value=1.0, max_value=30.0, value=DEFAULT_TARIFF, step=0.5)
crit_w = st.sidebar.number_input("Critical Load Limit (W)", min_value=500.0, max_value=15000.0, value=DEFAULT_CRIT_W, step=100.0)
standby_va = st.sidebar.slider("Standby Alert (VA)", 20, 500, int(DEFAULT_STANDBY_VA), step=10)
auto_refresh = st.sidebar.checkbox("Auto-refresh (2s)", value=True)

if mode == "Live MQTT":
    host = st.sidebar.text_input("MQTT Host", os.getenv("MQTT_HOST", "127.0.0.1"))
    port = st.sidebar.number_input("Port", 1, 65535, int(os.getenv("MQTT_PORT", "1883")))
    topic = st.sidebar.text_input("Topic", os.getenv("MQTT_TOPIC", "home/energy/+/+"))
    b1, b2 = st.sidebar.columns(2)
    if b1.button("Connect"):
        start_mqtt(host, int(port), topic)
    if b2.button("Disconnect"):
        stop_mqtt()
else:
    stop_mqtt()

# Load telemetry
if mode == "CSV Log":
    if DEFAULT_CSV.exists() and DEFAULT_CSV.stat().st_size > 0:
        try:
            st.session_state.history = normalize_df(pd.read_csv(DEFAULT_CSV)).tail(2000)
        except pd.errors.EmptyDataError:
            pass
elif mode == "Simulated Stream":
    st.session_state.history = (
        normalize_df(pd.concat([st.session_state.history, pd.DataFrame(generate_sim_rows())], ignore_index=True))
        .tail(2000)
        .reset_index(drop=True)
    )
else:
    drained = []
    while not st.session_state.mqtt_queue.empty():
        drained.append(st.session_state.mqtt_queue.get_nowait())
    if drained:
        st.session_state.history = (
            normalize_df(pd.concat([st.session_state.history, pd.DataFrame(drained)], ignore_index=True))
            .tail(2000)
            .reset_index(drop=True)
        )

# Hero Header
st.markdown(
    """
    <div class="hero-banner">
        <h1>⚡ Smart Home Energy Command Center</h1>
        <p>Multi-circuit telemetry • Tariff &amp; CO₂ projections • Standby anomaly audit • MQTT / CSV / Simulation</p>
    </div>
    """,
    unsafe_allow_html=True,
)

df = normalize_df(st.session_state.history)
if df.empty:
    st.info("No telemetry yet. Run `python simulation/sensor_sim.py` or switch to **Simulated Stream**.")
    if auto_refresh:
        time.sleep(2)
        st.rerun()
    st.stop()

latest = df.sort_values("timestamp").groupby("circuit", as_index=False).last()
total_va = float(latest["apparent_w"].sum())
total_i = float(latest["Irms"].sum())
avg_v = float(latest["voltage_v"].mean())
total_kwh = float(latest["wh_total"].sum()) / 1000.0
est_cost = total_kwh * tariff
est_co2_kg = total_kwh * GRID_EMISSION_KG_PER_KWH

# Output 1: Multi-Color KPI Cards
k1, k2, k3, k4 = st.columns(4)
k1.markdown(
    f'<div class="kpi-card kpi-cyan"><div class="kpi-label">Active Power</div><div class="kpi-value">{total_va:.1f} VA</div><div class="kpi-sub">Avg {avg_v:.1f} V nominal</div></div>',
    unsafe_allow_html=True,
)
k2.markdown(
    f'<div class="kpi-card kpi-violet"><div class="kpi-label">Aggregate Current</div><div class="kpi-value">{total_i:.2f} A</div><div class="kpi-sub">{len(latest)} active circuits</div></div>',
    unsafe_allow_html=True,
)
k3.markdown(
    f'<div class="kpi-card kpi-emerald"><div class="kpi-label">Energy Logged</div><div class="kpi-value">{total_kwh:.3f} kWh</div><div class="kpi-sub">≈ {est_co2_kg:.3f} kg CO₂</div></div>',
    unsafe_allow_html=True,
)
k4.markdown(
    f'<div class="kpi-card kpi-amber"><div class="kpi-label">Estimated Cost</div><div class="kpi-value">₹{est_cost:.2f}</div><div class="kpi-sub">@ ₹{tariff:.2f}/kWh</div></div>',
    unsafe_allow_html=True,
)

st.write("")

# Safety Banners
if total_va >= crit_w:
    st.error(f"🚨 CRITICAL OVERLOAD: Aggregate draw ({total_va:.1f} VA) exceeded {crit_w:.0f} W limit.")
elif datetime.now().hour < 6:
    high_standby = latest[latest["apparent_w"] > standby_va]["circuit"].tolist()
    if high_standby:
        st.warning(f"🌙 Overnight standby above {standby_va} VA on: {', '.join(high_standby)}")

# Tabs for Modernized Multi-Output Layout
tab_live, tab_forecast, tab_audit = st.tabs([
    "📈 Live Telemetry & Gauge",
    "💰 Cost & Carbon Projections",
    "🛡️ Anomaly Audit & Exports",
])

palette = ["#22d3ee", "#ec4899", "#10b981", "#f59e0b", "#a855f7"]

with tab_live:
    col_chart, col_gauge = st.columns([2.2, 1])
    with col_chart:
        st.subheader("Real-Time Power Trend by Circuit")
        fig_line = px.area(
            df.tail(400),
            x="timestamp",
            y="apparent_w",
            color="circuit",
            color_discrete_sequence=palette,
        )
        fig_line.update_layout(
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(15,23,42,0.45)",
            margin=dict(l=0, r=0, t=20, b=0),
        )
        st.plotly_chart(fig_line, use_container_width=True)

    with col_gauge:
        # Output 2: Peak Load & Capacity Gauge
        st.subheader("Load Capacity Gauge")
        fig_gauge = go.Figure(
            go.Indicator(
                mode="gauge+number+delta",
                value=total_va,
                delta={"reference": standby_va, "increasing": {"color": "#f59e0b"}},
                number={"suffix": " VA"},
                gauge={
                    "axis": {"range": [0, max(crit_w, total_va * 1.2)]},
                    "bar": {"color": "#22d3ee"},
                    "steps": [
                        {"range": [0, standby_va * 2], "color": "rgba(16,185,129,0.35)"},
                        {"range": [standby_va * 2, crit_w * 0.8], "color": "rgba(245,158,11,0.35)"},
                        {"range": [crit_w * 0.8, max(crit_w, total_va * 1.2)], "color": "rgba(239,68,68,0.45)"},
                    ],
                },
            )
        )
        fig_gauge.update_layout(
            paper_bgcolor="rgba(0,0,0,0)",
            font={"color": "#f8fafc"},
            margin=dict(l=10, r=10, t=25, b=10),
        )
        st.plotly_chart(fig_gauge, use_container_width=True)

    st.subheader("Circuit Breakdown (Latest VA)")
    fig_bar = px.bar(
        latest,
        x="circuit",
        y="apparent_w",
        color="circuit",
        text_auto=".1f",
        color_discrete_sequence=palette,
    )
    fig_bar.update_layout(paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(15,23,42,0.45)")
    st.plotly_chart(fig_bar, use_container_width=True)

with tab_forecast:
    # Output 3: Tariff & Monthly Billing Projection
    projected_daily_kwh = max(total_kwh, (total_va / 1000.0) * 6.0)
    projected_monthly_kwh = projected_daily_kwh * 30.0
    proj_df = pd.DataFrame(
        {
            "Horizon": ["Logged So Far", "Est. Daily", "Est. Monthly (30d)"],
            "Cost (₹)": [total_kwh * tariff, projected_daily_kwh * tariff, projected_monthly_kwh * tariff],
            "CO2 (kg)": [total_kwh * GRID_EMISSION_KG_PER_KWH, projected_daily_kwh * GRID_EMISSION_KG_PER_KWH, projected_monthly_kwh * GRID_EMISSION_KG_PER_KWH],
        }
    )
    p1, p2 = st.columns(2)
    with p1:
        st.plotly_chart(
            px.bar(proj_df, x="Horizon", y="Cost (₹)", color="Horizon", text_auto=".2f", color_discrete_sequence=["#22d3ee", "#f59e0b", "#ec4899"]),
            use_container_width=True,
        )
    with p2:
        st.plotly_chart(
            px.bar(proj_df, x="Horizon", y="CO2 (kg)", color="Horizon", text_auto=".2f", color_discrete_sequence=["#10b981", "#6366f1", "#f97316"]),
            use_container_width=True,
        )

with tab_audit:
    # Output 4: Standby Audit & CSV/JSON Exports
    st.subheader("Standby & Overload Audit")
    audit_df = latest.copy()
    audit_df["flag"] = np.where(
        audit_df["apparent_w"] >= crit_w,
        "OVERLOAD",
        np.where(audit_df["apparent_w"] > standby_va, "HIGH_STANDBY", "NORMAL"),
    )
    st.dataframe(audit_df[["circuit", "voltage_v", "Irms", "apparent_w", "wh_total", "flag"]], use_container_width=True)

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    csv_bytes = audit_df.to_csv(index=False).encode("utf-8")
    json_payload = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "tariff_inr_per_kwh": tariff,
        "total_va": round(total_va, 2),
        "total_kwh": round(total_kwh, 4),
        "estimated_cost_inr": round(est_cost, 2),
        "estimated_co2_kg": round(est_co2_kg, 3),
        "circuits": audit_df.to_dict(orient="records"),
    }
    json_bytes = json.dumps(json_payload, indent=2, default=str).encode("utf-8")

    d1, d2 = st.columns(2)
    d1.download_button("⬇️ Download Audit CSV", data=csv_bytes, file_name="energy_audit_report.csv", mime="text/csv")
    d2.download_button("⬇️ Download Report JSON", data=json_bytes, file_name="energy_audit_report.json", mime="application/json")

    st.subheader("Recent Telemetry Log")
    st.dataframe(df.sort_values("timestamp", ascending=False).head(50), use_container_width=True)

if auto_refresh and mode != "CSV Log":
    time.sleep(2)
    st.rerun()