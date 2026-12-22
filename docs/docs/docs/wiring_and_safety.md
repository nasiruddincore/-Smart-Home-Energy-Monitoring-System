# Wiring & Safety Notes
- Clamp only around a single insulated live conductor; never expose mains terminals.
- Bias node: two `10 kΩ` resistors at `~1.65 V`, decoupled with `10 µF` to GND.
- Front-end coupling: `100 kΩ` series to ADC pin, `100 Ω` bleed to GND, `0.1 µF` low-pass filter to `GPIO34` (`ADC1_CH6`).
- Upgrade to `PZEM-004T` or RS-485 DIN meters (`SDM120`/`SDM630`) for true power (`W`), `Vrms`, and power factor.