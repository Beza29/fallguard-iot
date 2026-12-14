# FallGuard

IoT fall detection for care homes. A wearable sensor detects falls, confirms them when no movement follows, and alerts carers within seconds.

Group: Bezawit Asrat, Muhsina Tabassum Miti, Lyna Bouchareb
Course: Realization and Development of IoT Applications (Path A: Mosquitto, Node-RED, InfluxDB, Grafana)

## The problem

In a care home, an elderly person can fall in their room. The dangerous case is a fall followed by no movement: the person cannot get up and nobody knows. FallGuard detects the impact with a wearable, waits to see if the person moves again, and if not it turns on an alarm in the room and sends a Telegram message to the carers. A carer can confirm the alert, so we can also measure response times and false alarms.

The users are the carers of the care home.

We chose Path A because a care home is a building with few devices and a few messages per second, and each event needs one decision, which fits Node-RED.

## Architecture

```mermaid
flowchart LR
  subgraph devices["Devices"]
    nano["Nano 33 IoT<br>wearable w1"]
    esp["ESP32 room1<br>DHT11 and alarm"]
    sim["Python simulator<br>in docker"]
  end
  subgraph pi["Raspberry Pi with docker compose"]
    mq["Mosquitto"]
    nr["Node-RED<br>6 rules"]
    db[("InfluxDB")]
    gf["Grafana<br>2 dashboards"]
  end
  tg["Telegram<br>carers"]
  carer["Carer page"]
  nano -->|"MQTT"| mq
  esp -->|"MQTT"| mq
  sim -->|"MQTT"| mq
  mq --> nr
  nr --> db
  db --> gf
  nr -->|"alarm_on, alarm_off"| mq
  nr -->|"help_coming"| mq
  nr --> tg
  carer -->|"HTTP POST /api/ack"| nr
  mq -->|"alarm_on, alarm_off"| esp
  mq -->|"help_coming"| nano
```

## Data flow

1. The devices publish their data on MQTT (real boards and simulator).
2. Mosquitto gives the messages to Node-RED, which subscribes to `carehome/#`.
3. Node-RED writes every reading in InfluxDB and runs the rules.
4. When a fall is confirmed (impact then no movement for 30 s), Node-RED sends `alarm_on` to the ESP32 and a Telegram message to the carers.
5. When a carer clicks "I'm on my way" on the carer page (`POST /api/ack`), Node-RED stops the alarm and sends `help_coming` to the wearable.
6. Grafana reads InfluxDB and shows the dashboards.

## Topics and messages

Pattern: `carehome/<room>/<type>/<id>/<kind>`, rooms `room1` to `room6`.
The real ESP32 is `room1` (`e1` and `a1`), the real Nano is `w1` in `room1`, the simulator uses the other ids.
All messages are JSON, `ts` is UTC (ISO 8601), units are g, °C and %.

| Topic | Sent by | QoS | Example |
|---|---|---|---|
| `carehome/room1/wearable/w1/telemetry` | Nano, simulator | 0 | `{"ts":"...","ax":-0.04,"ay":0.01,"az":1.01,"battery":87}` |
| `carehome/room1/wearable/w1/event` | Nano, simulator | 1 | `{"ts":"...","event":"impact","peak_g":3.1}` |
| `carehome/room1/wearable/w1/cmd` | Node-RED | 1 | `{"cmd":"help_coming"}` |
| `carehome/room1/env/e1/telemetry` | ESP32, simulator | 0 | `{"ts":"...","temperature":21.5,"humidity":48}` |
| `carehome/room1/motion/m1/state` | simulator | 1, retained | `{"ts":"...","motion":true}` |
| `carehome/room1/alarm/a1/cmd` | Node-RED | 1 | `{"cmd":"alarm_on"}` or `{"cmd":"alarm_off"}` |
| `carehome/room1/alarm/a1/state` | ESP32, simulator | 1, retained | `{"ts":"...","alarm":"on"}` |
| `carehome/<room>/<type>/<id>/status` | every device | 1, retained | `online`, and `offline` as Last Will |

Other protocol: HTTP (`POST /api/ack` from the carer page to confirm an alert).

## How to run

```
git clone https://github.com/Beza29/fallguard-iot.git
cd fallguard-iot
cp .env.example .env
docker compose up -d --build
```

Fill `.env` with your own values before starting (see `.env.example`). This starts Mosquitto, Node-RED, InfluxDB, Grafana and the simulator. Don't run `simulator.py` directly at the same time, or every simulated device sends its data twice.

Node-RED: http://localhost:1880

TODO: other ports and the carer page address

For the real boards, see [firmware/README.md](firmware/README.md).

## Devices

4 kinds of devices: wearable, room sensor (temperature and humidity), motion sensor, alarm.

### Real devices (Lyna)

| Device | Board | Sends | Receives |
|---|---|---|---|
| wearable `w1` (room1) | Arduino Nano 33 IoT, accelerometer on the board | acceleration every second, `impact` event above 2.5 g | `help_coming`, the led blinks |
| room sensor `e1` + alarm `a1` (room1) | ESP32 + DHT11 | temperature and humidity every 10 s, alarm state | `alarm_on` / `alarm_off`, the led turns on/off |

Both boards publish `online` (retained) when they connect, and have a Last Will `offline`. They were tested on hardware with MQTT Explorer (data, commands and Last Will).
Wiring, libraries, how to flash, tests and limits: see [firmware/README.md](firmware/README.md).

### Simulated devices (Bezawit)

TODO

## Rules (Muhsina)

TODO: the 6 Node-RED rules

## Dashboards

2 Grafana dashboards, Operations and Business. They load automatically from `grafana/provisioning/dashboards/` into a FallGuard folder when the stack starts.

TODO: what each dashboard shows

## Measurements on the Raspberry Pi

TODO

## Who did what

- Bezawit: infrastructure (docker compose, Mosquitto, Raspberry Pi), simulator, dataset
- Muhsina: Node-RED rules, InfluxDB, Telegram, carer page, Grafana dashboards
- Lyna: firmware of the real devices (ESP32 and Nano 33 IoT), see [firmware/README.md](firmware/README.md), and this README

## AI use

TODO: each member says where AI was used.
