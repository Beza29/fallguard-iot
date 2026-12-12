#include <WiFi.h>
#include <PubSubClient.h>
#include <DHT.h>
#include <time.h>
#include "secrets.h"

//pin where the dht11 data wire is plugged (change if different on the board)
#define DHT_PIN 4
#define DHT_TYPE DHT11

//topic from the shared contract: carehome/<room>/<type>/<id>/<kind>
#define TOPIC_TELEMETRY "carehome/room1/env/e1/telemetry"

DHT dht(DHT_PIN, DHT_TYPE);
//network connection used by the mqtt library
WiFiClient wifiClient;
PubSubClient mqtt(wifiClient);

//time of the last reading in ms, used to send every 10 s
unsigned long lastSend = 0;

void connectWifi() {
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  Serial.print("connecting to wifi");
  //wait until the esp32 is connected
  while (WiFi.status() != WL_CONNECTED) {
    delay(500);
    Serial.print(".");
  }
  Serial.println();
  Serial.print("connected, ip: ");
  Serial.println(WiFi.localIP());
}

void connectMqtt() {
  //keep trying until the broker accepts the connection
  while (!mqtt.connected()) {
    Serial.print("connecting to mqtt... ");
    //"esp32-room1" is the client id, it must be unique on the broker
    if (mqtt.connect("esp32-room1")) {
      Serial.println("ok");
    } else {
      //state() gives the error code, e.g. -2 = broker not reachable
      Serial.print("failed, state ");
      Serial.println(mqtt.state());
      delay(2000);
    }
  }
}

//writes the current utc time like 2026-11-25T10:00:00Z into buf
void getTimestamp(char* buf, size_t size) {
  struct tm t;
  getLocalTime(&t);
  strftime(buf, size, "%Y-%m-%dT%H:%M:%SZ", &t);
}

void setup() {
  Serial.begin(115200);
  dht.begin();
  connectWifi();
  //get the time from the internet, offset 0 = utc
  configTime(0, 0, "pool.ntp.org");
  mqtt.setServer(MQTT_HOST, MQTT_PORT);
}

void loop() {
  //reconnect if the broker connection dropped
  if (!mqtt.connected()) {
    connectMqtt();
  }
  //lets the library send and receive messages, must run all the time
  mqtt.loop();

  //millis() = time since the board started, so this runs every 10 s without blocking
  if (millis() - lastSend >= 10000) {
    lastSend = millis();
    float temperature = dht.readTemperature();
    float humidity = dht.readHumidity();
    //nan means the sensor did not answer
    if (isnan(temperature) || isnan(humidity)) {
      Serial.println("dht11 read failed");
      return;
    }
    char ts[25];
    getTimestamp(ts, sizeof(ts));
    //json from the contract: {"ts":"...","temperature":21.5,"humidity":48}
    char payload[100];
    snprintf(payload, sizeof(payload), "{\"ts\":\"%s\",\"temperature\":%.1f,\"humidity\":%.0f}", ts, temperature, humidity);
    mqtt.publish(TOPIC_TELEMETRY, payload);
    Serial.println(payload);
  }
}
