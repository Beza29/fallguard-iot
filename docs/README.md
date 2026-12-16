# Measurements on the Raspberry Pi

These measurements justify running the whole FallGuard stack on the Raspberry Pi.

**Setup:** Raspberry Pi 4 (8 GB), Raspberry Pi OS Lite 64-bit, 5 Docker containers (Mosquitto, InfluxDB, Node-RED, Grafana, simulator), the complete Node-RED flow (6 rules, InfluxDB writes, Telegram), 17 simulated devices and 2 real boards (ESP32, Nano 33 IoT). Network: phone hotspot. Measured on 16 December 2026.

## Resources (`docker stats --no-stream`)

| Service   | CPU           | Memory            | Share of RAM               |
| --------- | ------------- | ----------------- | -------------------------- |
| Grafana   | 0.03 %        | 198.6 MiB         | 2.54 %                     |
| InfluxDB  | 0.72 %        | 124.3 MiB         | 1.59 %                     |
| Node-RED  | 1.58 %        | 121.5 MiB         | 1.55 %                     |
| Simulator | 0.22 %        | 28.8 MiB          | 0.37 %                     |
| Mosquitto | 0.44 %        | 13.0 MiB          | 0.17 %                     |
| **Total** | **about 3 %** | **about 486 MiB** | **about 6.2 % of 7.6 GiB** |

CPU temperature: 49 °C (`vcgencmd measure_temp`).

## Message rate (`$SYS/broker/load/messages/received/1min`)

About **453 messages per minute (7.5 per second)** received by Mosquitto: 5 simulated wearables at 1 message/s, the real Nano at 1 message/s, environment sensors every 10 s, motion sensors on change or every 30 s, plus events, commands and status messages.

## Delay (`simulator/latency.py`, from a PC on the same hotspot)

| Test                                                       | Messages  | Median  | Mean    | p95     | Max      |
| ---------------------------------------------------------- | --------- | ------- | ------- | ------- | -------- |
| Broker round trip (PC → Pi → PC)                           | 100 / 100 | 8.6 ms  | 16.4 ms | 34.8 ms | 231.3 ms |
| Command round trip (alarm_on → alarm a2 → confirmed state) | 20 / 20   | 70.3 ms | 84.3 ms | 88.9 ms | 321.0 ms |

No message was lost. The occasional higher maximum values come from the phone hotspot's Wi-Fi.

## Comparison with the first measurement (3 December 2026)

|          | First (simulator only, no flow) | Final (full system) |
| -------- | ------------------------------- | ------------------- |
| CPU      | about 0.1 %                     | about 3 %           |
| Memory   | about 391 MiB                   | about 486 MiB       |
| Messages | 347 / min                       | about 453 / min     |

The increase comes from the Node-RED rules, the InfluxDB writes and the real devices. Node-RED uses the most CPU because it applies the rules to every message and writes each one to InfluxDB; Grafana uses the most memory because it is a web application; Mosquitto stays the lightest although every message passes through it.

## Conclusion: everything runs on the Pi

- **Enough power:** the complete system uses about 3 % of the CPU and 6 % of the memory, so the Pi could handle many more devices or rooms.
- **Fast enough:** a command reaches a device and is confirmed in about 70 ms, negligible next to the 30 s the rule waits before confirming a fall.
- **Always on:** about 3–5 W, and every container restarts by itself after a power cut (`restart: unless-stopped`).
- **Works without internet:** devices, broker, rules and alarms are all local; only the Telegram notification needs the internet.
- **Privacy:** residents' fall and activity data stay inside the building.

No bigger machine is needed for this use case.

Screenshots: [docker-stats-final.png](docker-stats-final.png), [latency.png](latency.png), [message-rate.png](message-rate.png), and [pi-docker-stats.png](pi-docker-stats.png) (first measurement).
