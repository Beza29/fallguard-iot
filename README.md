# FallGuard

IoT fall detection for care homes. A wearable sensor detects falls, confirms them when no movement follows, and alerts carers within seconds.

Group: Lyna Bouchareb, Bezawit Asrat, Muhsina Tabassum Miti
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

| Topic                                  | Sent by          | QoS         | Example                                                    |
| -------------------------------------- | ---------------- | ----------- | ---------------------------------------------------------- |
| `carehome/room1/wearable/w1/telemetry` | Nano, simulator  | 0           | `{"ts":"...","ax":-0.04,"ay":0.01,"az":1.01,"battery":87}` |
| `carehome/room1/wearable/w1/event`     | Nano, simulator  | 1           | `{"ts":"...","event":"impact","peak_g":3.1}`               |
| `carehome/room1/wearable/w1/cmd`       | Node-RED         | 1           | `{"cmd":"help_coming"}`                                    |
| `carehome/room1/env/e1/telemetry`      | ESP32, simulator | 0           | `{"ts":"...","temperature":21.5,"humidity":48}`            |
| `carehome/room1/motion/m1/state`       | simulator        | 1, retained | `{"ts":"...","motion":true}`                               |
| `carehome/room1/alarm/a1/cmd`          | Node-RED         | 1           | `{"cmd":"alarm_on"}` or `{"cmd":"alarm_off"}`              |
| `carehome/room1/alarm/a1/state`        | ESP32, simulator | 1, retained | `{"ts":"...","alarm":"on"}`                                |
| `carehome/<room>/<type>/<id>/status`   | every device     | 1, retained | `online`, and `offline` as Last Will                       |

Other protocol: HTTP (`POST /api/ack` from the carer page to confirm an alert).

## How to run

```
git clone https://github.com/Beza29/fallguard-iot.git
cd fallguard-iot
cp .env.example .env
docker compose up -d --build
```

Fill `.env` with your own values before starting (see `.env.example`). This starts Mosquitto, Node-RED, InfluxDB, Grafana and the simulator. Don't run `simulator.py` directly at the same time, or every simulated device sends its data twice.

Once the stack is running, the services are available at the following addresses (replace `localhost` with `fallguard-pi.local` when the stack runs on the Raspberry Pi):

| Service                 | Address               | Notes                                             |
| ----------------------- | --------------------- | ------------------------------------------------- |
| Grafana                 | http://localhost:3000 | User `admin`, password from `.env`                |
| Node-RED                | http://localhost:1880 | Flow editor                                       |
| MQTT broker (Mosquitto) | `localhost:1883`      | For example with MQTT Explorer                    |
| InfluxDB                | http://localhost:8086 | Database `fallguard` (HTTP API, no web interface) |
| Carer page              | http://localhost:1880/ack            | Carers click "I'm on my way" for a confirmed fall |
| Acknowledge API         | `POST http://localhost:1880/api/ack` | Body `device=w2` (form) or `{"device":"w2"}` (JSON). 200 = handled, 404 = no confirmed fall |

Telegram: put the bot token and chat ID in `.env` (`TELEGRAM_TOKEN`, `TELEGRAM_CHAT_ID`). Node-RED reads them with `env.get()`, they are never written in the flow.

First start on a new machine: Node-RED needs its InfluxDB package once (`node_modules` is not in Git):

```
docker compose exec nodered sh -c "cd /data && npm install"
docker compose restart nodered
```

For the real boards, see [firmware/README.md](firmware/README.md).

## Devices

4 kinds of devices: wearable, room sensor (temperature and humidity), motion sensor, alarm.

### Real devices (Lyna)

| Device                                | Board                                           | Sends                                                 | Receives                                       |
| ------------------------------------- | ----------------------------------------------- | ----------------------------------------------------- | ---------------------------------------------- |
| wearable `w1` (room1)                 | Arduino Nano 33 IoT, accelerometer on the board | acceleration every second, `impact` event above 2.5 g | `help_coming`, the led blinks                  |
| room sensor `e1` + alarm `a1` (room1) | ESP32 + DHT11                                   | temperature and humidity every 10 s, alarm state      | `alarm_on` / `alarm_off`, the led turns on/off |

Both boards publish `online` (retained) when they connect, and have a Last Will `offline`.

What this part included:

- the firmware of both boards, following the shared contract (topics, JSON format, UTC time, QoS, retained messages, Last Will)
- the hardware: wiring of the DHT11 on the ESP32 and choice of the pins
- the network setup: connecting the boards to the hotspot and finding the broker on the Raspberry Pi
- the secrets: wifi and broker settings in `secrets.h` (ignored by git), with a `secrets.example.h` for each board
- the hardware tests with MQTT Explorer on both boards: data, commands and Last Will
- the contract: adding the `help_coming` command, because the project asks that each real device also receives a command and in our first plan the Nano did not receive any, and finding that one ESP32 can only have one Last Will (so only `alarm/a1/status` goes `offline`), which was shared with Muhsina for rule 6
- the documentation of the devices in [firmware/README.md](firmware/README.md) (wiring, libraries, how to flash, topics, tests, limits)

### Simulated devices (Bezawit)

17 of the 20 devices are simulated by `simulator/simulator.py`, which runs as a Docker service (`simulator` in `docker-compose.yml`).

| Kind                     | Real             | Simulated | Measures                             |
| ------------------------ | ---------------- | --------- | ------------------------------------ |
| Wearable (accelerometer) | w1 (Nano 33 IoT) | w2–w6     | acceleration (g), battery (%)        |
| Environment              | e1 (ESP32)       | e2–e6     | temperature (°C), humidity (%)       |
| Motion                   | —                | m1–m6     | movement yes/no                      |
| Alarm unit               | a1 (ESP32)       | a2        | receives commands, reports its state |

The simulator produces realistic data rather than random numbers:

- **Noise:** ±0.02 g at rest, ±0.15 g when moving.
- **Drift:** temperature and humidity follow a slow random walk (±0.15 °C, ±0.5 % per reading).
- **Daily cycle:** movement probability follows the local time (0.5 by day, 0.2 morning and evening, 0.03 at night).
- **Falls:** an impact of 2.8–4.5 g, then either a long lie (60–120 s on the floor, no movement in the room) or a false alarm (back up after 5–15 s). Injected at an accelerated rate (about 6 per hour per resident) so the demo and the dataset contain enough events.
- **Faults:** stuck sensor (5–15 min), spike (one absurd value), dropout (1–5 min without data).
- **Labels:** each reading carries its true state (`normal`, `fall`, `long_lie`, `false_alarm`, `stuck`, `spike`).
- **Commands:** alarm a2 obeys `alarm_on` / `alarm_off` and confirms its state.
- **Last Will:** the simulator is one program running 17 devices over one MQTT connection, so it has one status topic, `carehome/system/simulator/sim1/status` (`online` / `offline`).

To run it by hand instead of the Docker service (never both at the same time):

```bash
python simulator/simulator.py fallguard-pi.local
```

### Dataset

About 15.5 hours of data recorded on the Raspberry Pi (12–13 December 2026): 280 075 wearable readings, 27 921 environment readings, 15 214 motion states, 382 falls, 1 019 alerts and 484 commands, with no duplicates.

- Clean files: [dataset/clean/](dataset/clean/), one CSV per kind of reading, UTC timestamps
- Data dictionary (columns, units, ranges, labels, simulator model, cleaning, ML questions): [dataset/DATA_DICTIONARY.md](dataset/DATA_DICTIONARY.md)
- Reproduce: export each InfluxDB measurement to `dataset/raw/` and run `python dataset/clean_dataset.py`

## Rules (Muhsina)

All rules run in one Node-RED flow (`node-red/flows.json`). It subscribes to `carehome/#`, stores every reading in InfluxDB, and each function node has comments explaining its code.

| #   | Rule                      | Trigger                                              | Action |
| --- | ------------------------- | ---------------------------------------------------- | ------ |
| 1   | Fall suspected            | `impact` event from a wearable                       | state *suspected*, wait 30 s |
| 2   | Long lie (confirmed fall) | still lying 30 s after the impact (`az` ≈ 0 g)        | `alarm_on` to the room's alarm, Telegram "FALL in roomX… Please go now!". Up before 30 s: *false_alarm*. Up later: *recovered*, `alarm_off` |
| 3   | Carer acknowledges        | "I'm on my way" on the carer page (`POST /api/ack`)  | `alarm_off`, `help_coming` to the wearable, Telegram "a carer is on the way", response time stored |
| 4   | Inactivity                | no movement in a room for 2 h, between 08:00 and 21:00 | Telegram warning, then "movement again" |
| 5   | Comfort                   | room temperature out of range for 15 min             | Telegram warning, then "back to normal" |
| 6   | Device problem            | `offline` status (Last Will) or battery < 15 %       | Telegram maintenance alert, then "back online" |

"Lying" and "upright" come from the wearable's vertical acceleration: `az` ≈ 1 g standing, ≈ 0 g lying (upright = `az` > 0.7).

Rule 6 accepts both status formats: plain text `offline` from the boards and JSON `{"status":"offline"}` from the simulator (`carehome/system/simulator/sim1/status`). The ESP32 has one Last Will for two devices, so when it is unplugged the alert comes from `a1`. The Nano runs on USB and always reports `battery: 100`, so it never triggers a low-battery alert.

Every decision is written to the InfluxDB measurement `alerts`: tags `rule`, `room`, `device`; fields `status` (suspected, confirmed, false_alarm, recovered, handled, alert, resolved, offline, online, battery_low), `peak_g`, `lie_s`, `response_s`, `minutes`, `temperature`, `battery`. The business dashboard is built from it.

Test buttons in the flow: *Test: e1 offline / online*, *Test: a1 offline*, *Test: simulator offline (JSON)*. Rules 4 and 5 can be tested by shortening the time constants at the top of their node.

## Dashboards

2 Grafana dashboards, Operations and Business. They load automatically from `grafana/provisioning/dashboards/` into a FallGuard folder when the stack starts.

- **Operations** (last hour, refresh 10 s): confirmed falls, device problems, messages stored in the last 5 min, average carer response time, table of the latest alerts, room temperature and humidity, wearables' `az` (each fall is a drop to 0), wearable battery.
- **Business** (last 7 days): falls detected, false-alarm rate, average carer response time, inactivity alerts, falls per day (detected / confirmed / false alarm), response time per fall, confirmed falls by room, alert log entries by rule.

They use the default data source (InfluxDB). To change a dashboard, edit its JSON file: Grafana cannot save provisioned dashboards.

## Measurements on the Raspberry Pi

**Everything runs on the Raspberry Pi 4.** First measurement (17 devices, about 6 messages per second):

| Service   | CPU             | Memory                             |
| --------- | --------------- | ---------------------------------- |
| Grafana   | 0.03 %          | 195 MiB                            |
| Node-RED  | 0.00 %          | 97 MiB                             |
| InfluxDB  | 0.04 %          | 92 MiB                             |
| Mosquitto | 0.03 %          | 7 MiB                              |
| **Total** | **about 0.1 %** | **about 391 MiB (5 % of 7.6 GiB)** |

Final measurements with the complete flow, the real devices and the delay (`simulator/latency.py`): [docs/measurements/](docs/measurements/).

**Why on the Pi:** the whole stack uses a small fraction of the Pi's resources, so no bigger machine is needed. A local Pi keeps the alarm working if the internet is down (only Telegram needs it), keeps residents' health data inside the building, and uses about 3–5 W day and night. Setup guide: [docs/raspberry-pi-setup.md](docs/raspberry-pi-setup.md).

## Who did what

- Lyna: real devices (ESP32 and Nano 33 IoT): firmware, wiring, network setup, hardware tests and contract changes, see [firmware/README.md](firmware/README.md); structure of this README (problem, architecture diagram, data flow, topics)
- Bezawit: infrastructure (docker compose, Mosquitto, Grafana provisioning, Raspberry Pi setup, see [docs/raspberry-pi-setup.md](docs/raspberry-pi-setup.md)), simulator (17 devices, faults, Last Will, Docker service), dataset and data dictionary, measurements and test scripts (latency, load test)
- Muhsina: decisions and visualisation: the Node-RED flow (6 rules, storage of every reading in InfluxDB, `alarm_on` / `alarm_off` and `help_coming` commands, Telegram alerts), the carer page and `POST /api/ack` with the response-time measurement, the `alerts` measurement used by the business view, the 2 provisioned Grafana dashboards (Operations and Business), and the tests of every rule with the simulator and test buttons, see [Rules](#rules-muhsina) and [Dashboards](#dashboards)

## AI use

- Lyna: I wrote several parts of the firmware with the help of Claude (AI assistant), mostly as templates that I then adapted to our contract and to my boards. I used it to debug the hardest problems, when I could not find the solution in our courses or in the documentation, which I used first. All the AI-assisted code was read and understood before being pushed, and the wiring, the pin choice, the network setup and the hardware tests were done by me. For me the AI was mostly a way to save time.
- Bezawit: I used Claude (an AI assistant) as a learning and development aid throughout my part of the project. It provided step-by-step explanations of Docker, MQTT and the Raspberry Pi configuration, assisted in diagnosing errors, and contributed to the drafting of the simulator, the test scripts, the data-cleaning script and the documentation. I created all files myself, executed and validated every component on my computer and on the Raspberry Pi, and verified the results, including the dataset summary and the performance measurements. I am able to explain and justify every part of my contribution.
- Muhsina: I used Claude (AI assistant) as a step-by-step guide for my part, since Node-RED, Docker, Grafana and Git were new to me. It suggested the JavaScript of the Node-RED function nodes with their comments, and drafted the Grafana dashboard JSON with its InfluxQL queries. I pasted and wired every node myself, tested each rule with the simulator, the inject buttons and Telegram, checked every dashboard panel against real data, and asked for changes when a test showed a problem. All installs, commits and pushes were done by me. I can explain every rule, node and query of my part.
