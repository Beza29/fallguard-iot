import json
import os
import random
import sys
import time
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

import paho.mqtt.client as mqtt

# Broker address: command-line argument, else BROKER environment variable, else localhost.
#   python simulator.py                      -> localhost (stack on this PC)
#   python simulator.py fallguard-pi.local   -> the Raspberry Pi
#   in Docker Compose: BROKER=mosquitto
BROKER = sys.argv[1] if len(sys.argv) > 1 else os.environ.get("BROKER", "localhost")
PORT = 1883
LOCAL_TZ = ZoneInfo("Europe/Paris")  # day/night activity follows the care home's local time

ROOMS = [2, 3, 4, 5, 6]            # rooms with a simulated environment sensor (e1 = real ESP32)
MOTION_ROOMS = [1, 2, 3, 4, 5, 6]  # every room has a simulated motion sensor
WEARABLE_ROOMS = [2, 3, 4, 5, 6]   # simulated wearables (w1 = real Nano)
ALARM_ROOM = 2                     # simulated alarm unit a2 (a1 = real ESP32)
FALL_CHANCE_PER_SECOND = 1 / 600   # each resident falls about once every 10 minutes (demo speed)

# Sensor faults, so the ML dataset contains labelled anomalies
STUCK_CHANCE = 1 / 2000   # per env reading: the sensor freezes on one value
STUCK_DURATION = (300, 900)  # seconds the value stays frozen
SPIKE_CHANCE = 1 / 1000   # per env reading: one absurd value (electrical glitch)
DROPOUT_CHANCE = 1 / 3000  # per env reading: the sensor stops sending for a while
DROPOUT_DURATION = (60, 300)

STATUS_TOPIC = "carehome/system/simulator/sim1/status"


def now_utc():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def publish(topic, message, qos=0, retain=False, show=True):
    client.publish(topic, json.dumps(message), qos=qos, retain=retain)
    if show:
        print(topic, message)


def activity_chance():
    hour = datetime.now(LOCAL_TZ).hour
    if 23 <= hour or hour < 7:
        return 0.03   # night: almost no movement
    if 8 <= hour < 21:
        return 0.5    # day: active
    return 0.2        # morning and evening


def noise(size):
    return random.uniform(-size, size)


# ---------- environment sensors (temperature, humidity) ----------
env = {room: {"temperature": random.uniform(19, 23),
              "humidity": random.uniform(40, 55),
              "fault": "normal", "fault_end": 0} for room in ROOMS}


def update_env(room):
    state = env[room]
    now = time.time()

    # end of a fault
    if state["fault"] != "normal" and now >= state["fault_end"]:
        print(f"<<< Sensor e{room}: fault '{state['fault']}' ended")
        state["fault"] = "normal"

    # start of a new fault
    if state["fault"] == "normal":
        r = random.random()
        if r < DROPOUT_CHANCE:
            state["fault"], state["fault_end"] = "dropout", now + random.uniform(*DROPOUT_DURATION)
            print(f">>> Sensor e{room}: dropout (stops sending)")
        elif r < DROPOUT_CHANCE + STUCK_CHANCE:
            state["fault"], state["fault_end"] = "stuck", now + random.uniform(*STUCK_DURATION)
            print(f">>> Sensor e{room}: stuck value")

    if state["fault"] == "dropout":
        return  # nothing is sent: the gap in the data is the fault

    if state["fault"] != "stuck":
        state["temperature"] += random.uniform(-0.15, 0.15)
        state["humidity"] += random.uniform(-0.5, 0.5)
        state["temperature"] = min(max(state["temperature"], 15), 32)
        state["humidity"] = min(max(state["humidity"], 25), 80)

    temperature, humidity, label = state["temperature"], state["humidity"], state["fault"]
    if state["fault"] == "normal" and random.random() < SPIKE_CHANCE:
        temperature, label = temperature + random.choice([-1, 1]) * random.uniform(15, 25), "spike"
        print(f">>> Sensor e{room}: spike")

    publish(f"carehome/room{room}/env/e{room}/telemetry", {
        "ts": now_utc(),
        "temperature": round(temperature, 1),
        "humidity": round(humidity, 1),
        "label": label})


# ---------- wearables (accelerometer) ----------
wearable = {room: {"phase": "normal", "phase_end": 0,
                   "battery": random.uniform(60, 100)} for room in WEARABLE_ROOMS}


def start_fall(room):
    w = wearable[room]
    peak = round(random.uniform(2.8, 4.5), 2)
    publish(f"carehome/room{room}/wearable/w{room}/event",
            {"ts": now_utc(), "event": "impact", "peak_g": peak}, qos=1)
    if random.random() < 0.7:
        w["phase"] = "long_lie"
        w["phase_end"] = time.time() + random.uniform(60, 120)
    else:
        w["phase"] = "false_alarm"
        w["phase_end"] = time.time() + random.uniform(5, 15)
    print(f">>> FALL in room {room}: {w['phase']}, peak {peak} g")
    return peak


def update_wearable(room):
    w = wearable[room]
    w["battery"] = max(w["battery"] - 0.001, 0)
    if w["phase"] != "normal" and time.time() >= w["phase_end"]:
        print(f"<<< Room {room}: resident is up again")
        w["phase"] = "normal"
    if w["phase"] == "normal" and random.random() < FALL_CHANCE_PER_SECOND:
        peak = start_fall(room)
        ax, ay, az = peak, noise(0.5), noise(0.5)
        label = "fall"
    elif w["phase"] != "normal":
        ax, ay, az = 1 + noise(0.02), noise(0.02), noise(0.02)  # lying on the floor
        label = w["phase"]
    else:
        moving = random.random() < activity_chance()
        size = 0.15 if moving else 0.02
        ax, ay, az = noise(size), noise(size), 1 + noise(size)
        label = "normal"
    publish(f"carehome/room{room}/wearable/w{room}/telemetry", {
        "ts": now_utc(), "ax": round(ax, 2), "ay": round(ay, 2), "az": round(az, 2),
        "battery": round(w["battery"]), "label": label}, show=False)


# ---------- motion sensors ----------
motion = {room: {"motion": False, "last_sent": 0} for room in MOTION_ROOMS}


def update_motion(room):
    state = motion[room]
    moving = random.random() < activity_chance()
    if room in wearable and wearable[room]["phase"] == "long_lie":
        moving = False  # the resident is on the floor: no movement in the room
    changed = moving != state["motion"]
    heartbeat_due = time.time() - state["last_sent"] >= 30
    if changed or heartbeat_due:
        state["motion"] = moving
        state["last_sent"] = time.time()
        publish(f"carehome/room{room}/motion/m{room}/state",
                {"ts": now_utc(), "motion": moving}, qos=1, retain=True)


# ---------- alarm unit a2 (receives commands) ----------
alarm_state = "off"


def on_message(client, userdata, msg):
    global alarm_state
    try:
        command = json.loads(msg.payload).get("cmd")
    except ValueError:
        print("Ignored command (not JSON):", msg.payload)
        return
    if command == "alarm_on":
        alarm_state = "on"
    elif command == "alarm_off":
        alarm_state = "off"
    else:
        print("Ignored unknown command:", command)
        return
    print(f"!!! ALARM in room {ALARM_ROOM} is now {alarm_state.upper()}")
    publish(f"carehome/room{ALARM_ROOM}/alarm/a{ALARM_ROOM}/state",
            {"ts": now_utc(), "alarm": alarm_state}, qos=1, retain=True)


def on_connect(client, userdata, flags, reason_code, properties):
    client.subscribe(f"carehome/room{ALARM_ROOM}/alarm/a{ALARM_ROOM}/cmd", qos=1)
    # we are online: replaces the "offline" Last Will message (retained).
    # Plain text "online"/"offline", like every device status in the team contract.
    client.publish(STATUS_TOPIC, "online", qos=1, retain=True)
    print(STATUS_TOPIC, "online")
    print("Listening for alarm commands")


client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="fallguard-simulator")
client.on_connect = on_connect
client.on_message = on_message
# Last Will: if the simulator disappears without saying goodbye, the broker publishes this
client.will_set(STATUS_TOPIC, "offline", qos=1, retain=True)

while True:  # wait for the broker (useful when Docker starts everything at once)
    try:
        client.connect(BROKER, PORT)
        break
    except OSError:
        print("Broker not reachable yet, retrying in 3 s...")
        time.sleep(3)

client.loop_start()
print("Connected to", BROKER)

tick = 0
while True:
    for room in WEARABLE_ROOMS:
        update_wearable(room)
    if tick % 10 == 0:
        for room in ROOMS:
            update_env(room)
        for room in MOTION_ROOMS:
            update_motion(room)
    tick += 1
    time.sleep(1)
