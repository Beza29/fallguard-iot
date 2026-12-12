import json
import random
import time
from datetime import datetime, timezone

import paho.mqtt.client as mqtt

BROKER = sys.argv[1] if len(sys.argv) > 1 else "localhost"   # e.g. python simulator.py fallguard-pi.local
PORT = 1883
ROOMS = [2, 3, 4, 5, 6]            # rooms with a simulated environment sensor
MOTION_ROOMS = [1, 2, 3, 4, 5, 6]  # every room has a simulated motion sensor
WEARABLE_ROOMS = [2, 3, 4, 5, 6]   # NEW: simulated wearables (w1 = real Nano)

# NEW: how often falls happen. 1/600 = each resident falls about once every
# 10 minutes, so with 5 residents you see a fall every 2 minutes or so (demo speed).
FALL_CHANCE_PER_SECOND = 1 / 600


def now_utc():
    """Current time in UTC, as text, for the "ts" field."""
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def publish(topic, message, qos=0, retain=False, show=True):   # NEW: show option
    """Send one message as JSON, and print it unless show=False."""
    client.publish(topic, json.dumps(message), qos=qos, retain=retain)
    if show:
        print(topic, message)


def activity_chance():
    """Chance of movement, depending on the local hour (daily routine)."""
    hour = datetime.now().hour
    if 23 <= hour or hour < 7:
        return 0.03      # night: residents asleep
    if 8 <= hour < 21:
        return 0.5       # day: walking, meals, visits
    return 0.2           # early morning and evening


# ---------- Room environment sensors ----------
env = {room: {"temperature": random.uniform(19, 23),
              "humidity": random.uniform(40, 55)}
       for room in ROOMS}


def update_env(room):
    state = env[room]
    state["temperature"] += random.uniform(-0.15, 0.15)
    state["humidity"] += random.uniform(-0.5, 0.5)
    state["temperature"] = min(max(state["temperature"], 15), 32)
    state["humidity"] = min(max(state["humidity"], 25), 80)
    publish(f"carehome/room{room}/env/e{room}/telemetry", {
        "ts": now_utc(),
        "temperature": round(state["temperature"], 1),
        "humidity": round(state["humidity"], 1),
    })


# ---------- NEW: Wearables ----------
wearable = {room: {"phase": "normal",       # normal, long_lie or false_alarm
                   "phase_end": 0,          # when the current phase ends
                   "battery": random.uniform(60, 100)}
            for room in WEARABLE_ROOMS}


def start_fall(room):
    """A fall happens: send the impact event and choose what happens next."""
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


def noise(size):
    return random.uniform(-size, size)


def update_wearable(room):
    w = wearable[room]
    w["battery"] = max(w["battery"] - 0.001, 0)    # battery drains slowly

    # End of a long lie or false alarm: the person is up again
    if w["phase"] != "normal" and time.time() >= w["phase_end"]:
        print(f"<<< Room {room}: resident is up again")
        w["phase"] = "normal"

    if w["phase"] == "normal" and random.random() < FALL_CHANCE_PER_SECOND:
        peak = start_fall(room)
        ax, ay, az = peak, noise(0.5), noise(0.5)      # the impact itself
        label = "fall"
    elif w["phase"] != "normal":
        ax, ay, az = 1 + noise(0.02), noise(0.02), noise(0.02)   # lying on the side, still
        label = w["phase"]
    else:
        moving = random.random() < activity_chance()
        size = 0.15 if moving else 0.02
        ax, ay, az = noise(size), noise(size), 1 + noise(size)   # upright: gravity on z
        label = "normal"

    publish(f"carehome/room{room}/wearable/w{room}/telemetry", {
        "ts": now_utc(),
        "ax": round(ax, 2), "ay": round(ay, 2), "az": round(az, 2),
        "battery": round(w["battery"]),
        "label": label,
    }, show=False)      # 5 messages per second: too many to print


# ---------- Motion sensors ----------
motion = {room: {"motion": False, "last_sent": 0} for room in MOTION_ROOMS}


def update_motion(room):
    state = motion[room]
    moving = random.random() < activity_chance()
    # NEW: a resident lying on the floor after a fall doesn't trigger the sensor
    if room in wearable and wearable[room]["phase"] == "long_lie":
        moving = False
    changed = moving != state["motion"]
    heartbeat_due = time.time() - state["last_sent"] >= 30
    if changed or heartbeat_due:
        state["motion"] = moving
        state["last_sent"] = time.time()
        publish(f"carehome/room{room}/motion/m{room}/state",
                {"ts": now_utc(), "motion": moving},
                qos=1, retain=True)

# ---------- NEW: Simulated alarm unit (room 2) ----------
ALARM_ROOM = 2
alarm_state = "off"


def on_message(client, userdata, msg):
    """Runs every time a command arrives for the alarm unit."""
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
    """Runs at every (re)connection: subscribe to the commands again."""
    client.subscribe(f"carehome/room{ALARM_ROOM}/alarm/a{ALARM_ROOM}/cmd", qos=1)
    print("Listening for alarm commands")

# ---------- Connect ----------
client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="fallguard-simulator")
client.on_connect = on_connect     # NEW
client.on_message = on_message     # NEW
client.connect(BROKER, PORT)
client.loop_start()
print("Connected to", BROKER)

# ---------- NEW: Main loop, one turn per second ----------
tick = 0
while True:
    for room in WEARABLE_ROOMS:      # every second
        update_wearable(room)
    if tick % 10 == 0:               # every 10 seconds
        for room in ROOMS:
            update_env(room)
        for room in MOTION_ROOMS:
            update_motion(room)
    tick += 1
    time.sleep(1)