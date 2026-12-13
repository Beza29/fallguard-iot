# FallGuard dataset – data dictionary

Data recorded by the FallGuard stack running on a Raspberry Pi 4 (Mosquitto → Node-RED → InfluxDB 1.12), exported from InfluxDB and cleaned with `dataset/clean_dataset.py`.

- **Period:** about 15.5 hours of data (56 015 readings per wearable at 1 Hz), between 2026-12-12T14:30Z and 2026-12-13T20:34Z, with one gap while the Pi was switched off (exact figures in `clean/summary.txt`)
- **Format:** CSV, one row per reading, comma separator, first line = column names
- **Time:** column `timestamp_utc`, ISO 8601 in UTC (`2026-12-12T14:30:05Z`), 1 s resolution
- **Origin:** all rows come from the Python simulator `simulator/simulator.py` (17 simulated devices, rooms 2–6 plus motion in room 1). The real devices (ESP32 `e1`/`a1`, Nano 33 IoT `w1`) were not connected during this recording.

## Files

| File | One row per | Rate per device | Devices | Rows |
|---|---|---|---|---|
| `wearable.csv` | accelerometer reading of a resident's wearable | 1 per second | w2–w6 | 280 075 |
| `environment.csv` | temperature + humidity reading of a room | 1 per 10 s | e2–e6 | 27 921 |
| `motion.csv` | motion-sensor state | on change, at least every 30 s | m1–m6 | 15 214 |
| `falls.csv` | impact detected by a wearable | event | w2–w6 | 382 |
| `alerts.csv` | decision taken by a Node-RED rule | event | — | 1 019 |
| `commands.csv` | command sent back to a device | event | a2–a6 | 484 |
| `alarm_states.csv` | state reported by an alarm unit | on change | a2 | 121 |

Label counts: wearable `normal` 257 232, `long_lie` 21 126, `false_alarm` 1 338, `fall` 379; environment `normal` 27 187, `stuck` 718, `spike` 16.

## Columns

### Common to all files

| Column | Type | Unit / values | Description |
|---|---|---|---|
| `timestamp_utc` | datetime | UTC | Time the reading was stored |
| `room` | text | `room1` … `room6` | Room of the device |
| `device` | text | `w2`, `e3`, `m4`, `a2`… | Device ID (first letter = kind: w wearable, e environment, m motion, a alarm) |

### wearable.csv

| Column | Type | Unit | Range | Description |
|---|---|---|---|---|
| `ax`, `ay`, `az` | float | g | about −0.5 to 4.5 | Acceleration on 3 axes. At rest the resident is upright: `az` ≈ 1, `ax` ≈ `ay` ≈ 0 |
| `battery` | integer | % | 0–100 | Battery level, slowly decreasing |
| `label` | text | see below | — | State of the resident (ground truth from the simulator) |

`label` values: `normal` (daily activity), `fall` (the second of the impact, peak 2.8–4.5 g), `long_lie` (lying on the floor after a fall, 60–120 s, `ax` ≈ 1), `false_alarm` (impact then quickly back up, 5–15 s).

### environment.csv

| Column | Type | Unit | Range | Description |
|---|---|---|---|---|
| `temperature` | float | °C | 15–32 for normal readings; −3.9 to 51.3 including spikes | Room temperature, random walk of ±0.15 °C per reading |
| `humidity` | float | % RH | 25–80 | Relative humidity, random walk of ±0.5 % per reading |
| `label` | text | see below | — | Sensor fault injected by the simulator |

`label` values: `normal`, `stuck` (sensor frozen on one value for 5–15 min), `spike` (one value 15–25 °C away from the true value, electrical glitch).
A third fault, **dropout**, has no row: the sensor sends nothing for 1–5 min, which appears as a gap in the time series.

### motion.csv

| Column | Type | Values | Description |
|---|---|---|---|
| `motion` | integer | 0 / 1 | 1 = movement detected in the room |

### falls.csv, alerts.csv, commands.csv, alarm_states.csv

Kept as stored by Node-RED.

| File | Column | Type | Unit / values | Description |
|---|---|---|---|---|
| `falls.csv` | `event` | text | `impact` | Impact reported by the wearable |
| `falls.csv` | `peak_g` | float | g, 2.81–4.49 | Peak acceleration of the impact |
| `alerts.csv` | `rule` | text | `fall` (1 003), `comfort` (16) | Rule that fired: fall (rules 1–3) or room temperature out of 18–28 °C for 15 min (rule 5) |
| `alerts.csv` | `peak_g` | float | g, 2.81–4.49 | Impact of the fall; empty for `comfort` alerts |
| `alerts.csv` | `lie_s` | float | s, 0–715 | Time the resident stayed on the floor; empty for alerts raised at the moment of the impact and for `comfort` alerts |
| `alerts.csv` | `temperature` | float | °C, 15.4–28.8 | Room temperature that triggered a `comfort` alert; empty for `fall` alerts |
| `commands.csv` | `cmd` | text | `alarm_on`, `alarm_off` | Command published to the room's alarm unit |
| `alarm_states.csv` | `alarm` | text | `on`, `off` | State confirmed by alarm unit a2 |

In these files an empty cell means "not applicable to this kind of alert", not a lost value.

## How the data is produced (simulator model)

- **Activity:** probability of movement per reading depends on the local hour (Europe/Paris): 0.5 from 08:00 to 21:00, 0.2 in the morning and evening, 0.03 at night (23:00–07:00).
- **Falls:** injected at an **accelerated rate** (probability 1/600 per second per resident, about 6 falls per hour per resident) to get enough labelled events. 70 % become a long lie, 30 % a false alarm. During a long lie the room's motion sensor reports no movement.
- **Environment:** random walk around a starting value of 19–23 °C and 40–55 % RH, clamped to 15–32 °C and 25–80 %.
- **Faults (environment):** per reading, stuck 1/2000, spike 1/1000, dropout 1/3000.
- **Noise:** uniform noise of ±0.02 g at rest and ±0.15 g when moving on each axis.

## Quality and cleaning

- **Duplicates:** exact duplicate rows and rows with the same timestamp and device were removed. None were found in this recording.
- **Missing values:** in InfluxDB, wearable and environment readings share one table, so each row has empty columns for the other kind. The cleaning splits them into two files, so no column is empty by design. Environment rows recorded before fault labels existed have no `label`; they were set to `normal`, since no faults were simulated then.
- **Gaps:** dropout faults and the moment the Pi was switched off create time gaps; they were not filled.
- **Units:** g for acceleration, °C for temperature, % for humidity and battery, UTC for time.
- **Excluded:** rows from load tests (`room = load`), if any.

## ML questions this dataset can answer

1. **Classification:** from a window of `ax`, `ay`, `az`, predict `label` (normal / fall / long_lie / false_alarm). Can a model tell a real fall from a false alarm?
2. **Anomaly detection:** find the `stuck` and `spike` faults in `environment.csv` without using the label, then check against it.
3. **Forecasting:** predict room activity (motion) by hour of day, or the temperature of the next 15 minutes.
