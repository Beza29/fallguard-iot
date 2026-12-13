"""Clean the CSV files exported from InfluxDB into the FallGuard ML dataset.

Input  (exported on the Pi, copied to dataset/raw/):
    telemetry.csv, event.csv, state.csv, alerts.csv, cmd.csv
Output (dataset/clean/):
    wearable.csv     one row per accelerometer reading
    environment.csv  one row per temperature/humidity reading
    motion.csv       one row per motion-sensor state
    falls.csv        one row per detected impact
    alerts.csv       one row per decision taken by Node-RED
    commands.csv     one row per command sent to a device
    summary.txt      row counts, time range, value ranges, label counts

Usage (from the project folder):
    pip install pandas
    python dataset/clean_dataset.py
"""
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
RAW = HERE / "raw"
CLEAN = HERE / "clean"
CLEAN.mkdir(exist_ok=True)

summary = []


def load(name):
    path = RAW / f"{name}.csv"
    if not path.exists() or path.stat().st_size == 0:
        print(f"skip {name}.csv (missing or empty)")
        return None
    df = pd.read_csv(path, low_memory=False)
    df = df.drop(columns=["name"], errors="ignore")          # InfluxDB adds the table name
    df = df.rename(columns={"time": "timestamp_utc"})
    df["timestamp_utc"] = pd.to_datetime(df["timestamp_utc"], utc=True, errors="coerce")
    df = df.dropna(subset=["timestamp_utc"])
    if "room" in df.columns:
        df = df[df["room"] != "load"]                        # rows from a load test, if any
    return df


def finish(df, name, key_cols, order):
    before = len(df)
    df = df.drop_duplicates()
    df = df.drop_duplicates(subset=[c for c in key_cols if c in df.columns], keep="first")
    df = df.dropna(axis=1, how="all")                        # columns that are always empty
    cols = [c for c in order if c in df.columns] + [c for c in df.columns if c not in order]
    df = df[cols].sort_values(["timestamp_utc"] + [c for c in ("room", "device") if c in df.columns])
    df["timestamp_utc"] = df["timestamp_utc"].dt.strftime("%Y-%m-%dT%H:%M:%SZ")
    df.to_csv(CLEAN / f"{name}.csv", index=False)

    summary.append(f"== {name}.csv ==")
    summary.append(f"rows: {len(df)}  (duplicates removed: {before - len(df)})")
    if len(df):
        summary.append(f"from {df['timestamp_utc'].iloc[0]} to {df['timestamp_utc'].iloc[-1]} (UTC)")
    for col in df.columns:
        if pd.api.types.is_numeric_dtype(df[col]):
            summary.append(f"  {col}: min {df[col].min()}, max {df[col].max()}, missing {df[col].isna().sum()}")
        elif col in ("label", "room", "device", "event", "rule", "type", "cmd", "alarm", "motion"):
            counts = df[col].value_counts(dropna=False).to_dict()
            summary.append(f"  {col}: {counts}")
    summary.append("")
    print(f"{name}.csv: {len(df)} rows")


# ---- telemetry -> wearable + environment ----
tel = load("telemetry")
if tel is not None:
    is_wearable = tel["ax"].notna() if "ax" in tel.columns else pd.Series(False, index=tel.index)
    is_env = tel["temperature"].notna() if "temperature" in tel.columns else pd.Series(False, index=tel.index)

    wear = tel[is_wearable][["timestamp_utc", "room", "device", "ax", "ay", "az", "battery", "label"]].copy()
    wear = wear.dropna(subset=["ax", "ay", "az"])
    wear["label"] = wear["label"].fillna("normal")
    finish(wear, "wearable", ["timestamp_utc", "device"],
           ["timestamp_utc", "room", "device", "ax", "ay", "az", "battery", "label"])

    env_cols = [c for c in ["timestamp_utc", "room", "device", "temperature", "humidity", "label"] if c in tel.columns]
    env = tel[is_env][env_cols].copy()
    # rows recorded before the fault simulation existed carry no label: they are normal readings
    env["label"] = env["label"].fillna("normal") if "label" in env.columns else "normal"
    finish(env, "environment", ["timestamp_utc", "device"],
           ["timestamp_utc", "room", "device", "temperature", "humidity", "label"])

# ---- state -> motion (alarm states go with the commands) ----
state = load("state")
if state is not None:
    if "motion" in state.columns:
        mot = state[state["motion"].notna()].copy()
        mot = mot[[c for c in ["timestamp_utc", "room", "device", "motion"] if c in mot.columns]]
        mot["motion"] = mot["motion"].astype(str).str.lower().map({"true": 1, "false": 0, "1": 1, "0": 0})
        finish(mot, "motion", ["timestamp_utc", "device"], ["timestamp_utc", "room", "device", "motion"])
    if "alarm" in state.columns:
        alarm = state[state["alarm"].notna()].copy()
        finish(alarm, "alarm_states", ["timestamp_utc", "device"], ["timestamp_utc", "room", "device", "alarm"])

# ---- the other tables are kept as they are, cleaned ----
for raw_name, clean_name in [("event", "falls"), ("alerts", "alerts"), ("cmd", "commands")]:
    df = load(raw_name)
    if df is not None:
        finish(df, clean_name, list(df.columns), ["timestamp_utc", "room", "device"])

(CLEAN / "summary.txt").write_text("\n".join(summary), encoding="utf-8")
print(f"\nDone. Files in {CLEAN}; check summary.txt")
