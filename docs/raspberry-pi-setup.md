# Running FallGuard on the Raspberry Pi

The whole stack (Mosquitto, InfluxDB, Node-RED, Grafana and the simulator) runs on a Raspberry Pi 4 with the same `docker-compose.yml` as on a PC. Docker downloads the ARM versions of the images by itself.

| | |
|---|---|
| Hardware | Raspberry Pi 4 (8 GB), 32 GB microSD card, USB-C power supply 5 V / 3 A |
| System | Raspberry Pi OS Lite 64-bit (no desktop), controlled over SSH |
| Hostname | `fallguard-pi` |
| Services | 5 Docker containers, started automatically at boot |

## 1. Prepare the SD card (once)

1. On a PC, open **Raspberry Pi Imager** → Raspberry Pi 4 → *Raspberry Pi OS Lite (64-bit)* → the SD card.
2. In the settings: hostname `fallguard-pi`, a username and password, the Wi-Fi name and password, country FR, **SSH enabled with password**.
3. Write the card, put it in the Pi, plug in the power and wait about 2 minutes.

## 2. Connect from the PC

```bash
ssh <user>@fallguard-pi.local
```

Type `yes` the first time, then the password (nothing shows while typing).

## 3. Install Docker and Git (once)

```bash
sudo apt update && sudo apt upgrade -y
curl -fsSL https://get.docker.com | sh
sudo usermod -aG docker $USER
sudo apt install -y git
exit
```

Reconnect so the `docker` group applies, then check with `docker --version` and `docker compose version`.

## 4. Turn on memory measurement (once)

Raspberry Pi OS hides container memory by default (`docker stats` shows `0B`).

```bash
sudo nano /boot/firmware/cmdline.txt
```

At the **end of the single line**, add a space and `cgroup_enable=memory cgroup_memory=1` (no new line). Save, then `sudo reboot`.

## 5. Get the project and start it

GitHub does not accept a normal password in a terminal: use a fine-grained **personal access token** (Contents: read-only, this repository only) as the password.

```bash
git clone https://github.com/Beza29/fallguard-iot.git
cd fallguard-iot
cp .env.example .env
nano .env                      # Grafana password, Telegram token and chat ID
docker compose up -d --build
docker compose ps              # 5 services, all "Up"
```

Set the Grafana password **before** the first start: Grafana reads it only once.

Web pages, from any computer on the same network:

| Service | Address |
|---|---|
| Grafana | `http://fallguard-pi.local:3000` |
| Node-RED | `http://fallguard-pi.local:1880` |
| MQTT broker | `fallguard-pi.local`, port `1883` |

## 6. Update after a teammate pushes

```bash
cd ~/fallguard-iot
git pull
docker compose up -d --build
```

## 7. Use it away from home (phone hotspot)

The Pi only joins Wi-Fi networks it knows. Add the hotspot once, while connected at home:

```bash
sudo nmcli connection add type wifi con-name hotspot ifname wlan0 \
  ssid "FallGuardHotspot" wifi-sec.key-mgmt wpa-psk wifi-sec.psk "<password>"
nmcli connection show
```

Use a hotspot name **without apostrophes or accents** (an iPhone's default name "Name’s iPhone" uses a curly apostrophe the Pi cannot match). On iPhone, turn on **Maximize Compatibility** (2.4 GHz).

Phone hotspots often do not pass `.local` names. Find the Pi's IP instead; on an iPhone hotspot addresses are `172.20.10.2`–`.14`:

```powershell
# Windows PowerShell: prints the address that answers on the SSH port
2..14 | ForEach-Object { $c = New-Object Net.Sockets.TcpClient; if ($c.ConnectAsync("172.20.10.$_", 22).Wait(300)) { "Pi found: 172.20.10.$_" }; $c.Close() }
```

Then use that IP instead of `fallguard-pi.local` everywhere.

## 8. Switch off safely

```bash
sudo shutdown now
```

Unplug only when the green light has stopped blinking. When power returns, the 5 services start by themselves (`restart: unless-stopped`), so data collection continues.

## Useful commands

| Command | What it does |
|---|---|
| `docker compose ps` | Which services are running |
| `docker compose logs -f simulator` | Follow one service's output (Ctrl + C to quit) |
| `docker compose restart nodered` | Restart one service |
| `docker stats --no-stream` | CPU and memory per service |
| `hostname -I` | The Pi's IP address |
| `vcgencmd measure_temp` | CPU temperature |
| `df -h /` | Free space on the SD card |

## Problems we met

| Symptom | Cause | Fix |
|---|---|---|
| SSH `Permission denied` | Wrong username before `@` | Use the username, not the hostname |
| `Could not resolve hostname fallguard-pi.local` | PC and Pi on different networks, or a hotspot that blocks `.local` | Same Wi-Fi; on a hotspot use the IP |
| `git clone`: password not supported | GitHub refuses passwords in a terminal | Use a personal access token |
| `docker stats` shows memory `0B` | Memory accounting off | Step 4 |
| `git pull`: untracked `node-red/settings.js` would be overwritten | Node-RED creates its own `settings.js` | `mv node-red/settings.js node-red/settings.js.bak`, pull, move it back (the file is now in `.gitignore`) |
| New Grafana password refused | Grafana reads it only at the first start | `docker compose exec grafana grafana cli admin reset-admin-password <new>` |
