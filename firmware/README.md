# Firmware (Role A: Devices)

Owner: Lyna Bouchareb

- `esp32/`: ESP32 in room1. Reads the DHT11 (temperature, humidity), receives the alarm command, drives the LED/buzzer.
- `nano/`: Arduino Nano 33 IoT worn as a wearable (w1). Reads the accelerometer and sends an impact event above 2.5 g.

Both boards use MQTT with a Last Will (`offline`) and a retained `online` status.
Wi-Fi details go in `secrets.h`, which is not committed (see `.gitignore`).
