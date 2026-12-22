import csv
import os
import time
from datetime import datetime, timezone
from pathlib import Path
import numpy as np
from dotenv import load_dotenv

load_dotenv()

ROOT_DIR = Path(__file__).resolve().parent.parent
CSV_PATH = ROOT_DIR / os.getenv("TELEMETRY_CSV_PATH", "data/energy_telemetry.csv")
V_NOM = float(os.getenv("VOLTAGE_NOMINAL", "230.0"))
RATE_PER_KWH = float(os.getenv("ELECTRICITY_RATE_PER_KWH", "7.50"))
CRIT_W = float(os.getenv("CRITICAL_POWER_THRESHOLD_WATTS", "3500"))

CIRCUITS = {
    "c1": ("Mains/HVAC", 950.0, 220.0, (13, 23)),
    "c2": ("Kitchen", 420.0, 45.0, (7, 21)),
    "c3": ("Laundry", 1800.0, 4.0, (9, 10)),
    "c4": ("Sockets/Standby", 85.0, 65.0, (0, 23)),
}


def main(interval_sec: float = 2.0):
    CSV_PATH.parent.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(42)
    wh_state = {k: 0.0 for k in CIRCUITS}

    fieldnames = [
        "timestamp",
        "node",
        "circuit",
        "voltage_v",
        "Irms",
        "apparent_w",
        "wh_total",
        "cost_inr",
        "alert",
    ]
    write_header = not CSV_PATH.exists() or CSV_PATH.stat().st_size == 0

    with CSV_PATH.open("a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        if write_header:
            writer.writeheader()
            f.flush()

        print(f"Logging simulated telemetry to {CSV_PATH} (Ctrl+C to stop)")
        while True:
            now = datetime.now(timezone.utc)
            hour = now.hour
            for cid, (label, active_w, idle_w, (h_start, h_end)) in CIRCUITS.items():
                base_w = active_w if h_start <= hour <= h_end else idle_w
                w = max(0.0, float(base_w + rng.normal(0, base_w * 0.06)))
                v = float(V_NOM + rng.normal(0, 1.5))
                irms = w / max(v, 1.0)
                wh_state[cid] += w * (interval_sec / 3600.0)
                cost = (wh_state[cid] / 1000.0) * RATE_PER_KWH
                alert = "CRITICAL" if w >= CRIT_W else "OK"

                writer.writerow(
                    {
                        "timestamp": now.isoformat(),
                        "node": "node1",
                        "circuit": f"{cid} ({label})",
                        "voltage_v": round(v, 1),
                        "Irms": round(irms, 3),
                        "apparent_w": round(w, 1),
                        "wh_total": round(wh_state[cid], 4),
                        "cost_inr": round(cost, 4),
                        "alert": alert,
                    }
                )
            f.flush()
            time.sleep(interval_sec)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nSimulation stopped.")