# Calibration Guide
1. Zero-load check: confirm `Irms < 0.05 A` after the DC offset filter stabilizes.
2. Resistive load test: measure a known load (e.g., `1000 W`), compute `cal_i = (P / V_nom) / raw_rms_counts`, and store it in NVS (`cal_i`).
3. Daily validation: compare 24-hour `wh_total` against your utility meter or smart plug (`<= 5-8%` apparent power; `<= 2%` true power).