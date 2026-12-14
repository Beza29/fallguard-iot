"""FallGuard latency test: how long does a message take through the broker?

Test 1 - broker round trip: this PC publishes a message and receives it back
          from Mosquitto (PC -> broker -> PC).
Test 2 - command round trip: this PC sends alarm_on/alarm_off to alarm a2 and
          waits for a2 to confirm its new state (PC -> broker -> device -> broker -> PC).

Usage:
    python simulator/latency.py [broker]          e.g. python simulator/latency.py fallguard-pi.local
"""
import json
import statistics
import sys
import threading
import time

import paho.mqtt.client as mqtt

BROKER = sys.argv[1] if len(sys.argv) > 1 else "localhost"
ECHO_TOPIC = "latency/echo"
CMD_TOPIC = "carehome/room2/alarm/a2/cmd"
STATE_TOPIC = "carehome/room2/alarm/a2/state"
N_ECHO = 100
N_CMD = 20

got = threading.Event()
expected = {}


def on_message(client, userdata, msg):
    if msg.topic == ECHO_TOPIC:
        if json.loads(msg.payload).get("id") == expected.get("id"):
            got.set()
    elif msg.topic == STATE_TOPIC and not msg.retain:
        if json.loads(msg.payload).get("alarm") == expected.get("alarm"):
            got.set()


client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="fallguard-latency")
client.on_message = on_message
client.connect(BROKER, 1883)
client.subscribe([(ECHO_TOPIC, 1), (STATE_TOPIC, 1)])
client.loop_start()
time.sleep(1)


def report(name, values):
    values = sorted(values)
    p95 = values[int(0.95 * (len(values) - 1))]
    print(f"{name}: {len(values)} ok, median {statistics.median(values):.1f} ms, "
          f"mean {statistics.mean(values):.1f} ms, p95 {p95:.1f} ms, max {values[-1]:.1f} ms")


echo = []
for i in range(N_ECHO):
    got.clear()
    expected["id"] = i
    t0 = time.perf_counter()
    client.publish(ECHO_TOPIC, json.dumps({"id": i}), qos=1)
    if got.wait(2):
        echo.append((time.perf_counter() - t0) * 1000)
    time.sleep(0.05)
report("Broker round trip   ", echo)

cmd = []
for i in range(N_CMD):
    state = "on" if i % 2 == 0 else "off"
    got.clear()
    expected["alarm"] = state
    t0 = time.perf_counter()
    client.publish(CMD_TOPIC, json.dumps({"cmd": f"alarm_{state}"}), qos=1)
    if got.wait(3):
        cmd.append((time.perf_counter() - t0) * 1000)
    time.sleep(0.3)
client.publish(CMD_TOPIC, json.dumps({"cmd": "alarm_off"}), qos=1)  # leave the alarm off
if cmd:
    report("Command round trip  ", cmd)
else:
    print("Command round trip: no answer from alarm a2 (is the simulator running?)")

time.sleep(0.5)
client.loop_stop()
client.disconnect()
