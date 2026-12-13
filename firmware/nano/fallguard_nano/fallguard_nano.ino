#include <WiFiNINA.h>
#include <ArduinoMqttClient.h>
#include <Arduino_LSM6DS3.h>
#include <time.h>
#include "secrets.h"

//topics from the shared contract
#define TOPIC_TELEMETRY "carehome/room1/wearable/w1/telemetry"
#define TOPIC_EVENT "carehome/room1/wearable/w1/event"
#define TOPIC_CMD "carehome/room1/wearable/w1/cmd"
#define TOPIC_STATUS "carehome/room1/wearable/w1/status"

//above this acceleration (in g) we consider it is an impact
#define IMPACT_G 2.5

WiFiClient wifiClient;
MqttClient mqtt(wifiClient);

//utc time (in seconds) when we got it from the wifi module, and millis() at that moment
unsigned long startEpoch = 0;
unsigned long startMillis = 0;

unsigned long lastSend = 0;
unsigned long lastImpact = 0;

void connectWifi() {
  Serial.print("connecting to wifi");
  while (WiFi.status() != WL_CONNECTED) {
    WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
    delay(2000);
    Serial.print(".");
  }
  Serial.println();
  Serial.print("connected, ip: ");
  Serial.println(WiFi.localIP());
}

//the wifi module gets the time from internet, it can return 0 the first seconds so we retry
void getTime() {
  Serial.print("getting time");
  while (startEpoch == 0) {
    startEpoch = WiFi.getTime();
    delay(1000);
    Serial.print(".");
  }
  startMillis = millis();
  Serial.println(" ok");
}

//current utc time like 2026-12-13T21:42:58Z
String getTimestamp() {
  time_t now = startEpoch + (millis() - startMillis) / 1000;
  struct tm* t = gmtime(&now);
  char buf[25];
  strftime(buf, sizeof(buf), "%Y-%m-%dT%H:%M:%SZ", t);
  return String(buf);
}

void sendMessage(const char* topic, String payload, bool retained, int qos) {
  mqtt.beginMessage(topic, retained, qos);
  mqtt.print(payload);
  mqtt.endMessage();
}

//blinks the led 10 times so the person knows help is coming
void blinkHelp() {
  for (int i = 0; i < 10; i++) {
    digitalWrite(LED_BUILTIN, HIGH);
    delay(200);
    digitalWrite(LED_BUILTIN, LOW);
    delay(200);
  }
}

//called by mqtt.poll() when a message arrives on a topic we subscribed to
void onMessage(int size) {
  String topic = mqtt.messageTopic();
  String msg = "";
  while (mqtt.available()) {
    msg += (char)mqtt.read();
  }
  Serial.println("received on " + topic + ": " + msg);

  //command from node-red when a carer confirms: {"cmd":"help_coming"}
  if (topic == TOPIC_CMD && msg.indexOf("help_coming") >= 0) {
    blinkHelp();
  }
}

void connectMqtt() {
  mqtt.setId("nano-w1");
  //check the connection every 15 s, so the broker sees quickly if the nano is gone
  mqtt.setKeepAliveInterval(15000);
  //last will: the broker publishes "offline" for us if the nano disappears
  mqtt.beginWill(TOPIC_STATUS, true, 1);
  mqtt.print("offline");
  mqtt.endWill();

  Serial.print("connecting to mqtt... ");
  while (!mqtt.connect(MQTT_HOST, MQTT_PORT)) {
    Serial.print("failed, error ");
    Serial.println(mqtt.connectError());
    delay(2000);
  }
  Serial.println("ok");

  sendMessage(TOPIC_STATUS, "online", true, 1);
  mqtt.onMessage(onMessage);
  mqtt.subscribe(TOPIC_CMD, 1);
}

void setup() {
  Serial.begin(115200);
  pinMode(LED_BUILTIN, OUTPUT);
  if (!IMU.begin()) {
    Serial.println("imu failed");
    while (true);
  }
  connectWifi();
  getTime();
  connectMqtt();
}

void loop() {
  if (WiFi.status() != WL_CONNECTED) {
    connectWifi();
  }
  if (!mqtt.connected()) {
    connectMqtt();
  }
  //lets the library receive messages and keep the connection alive
  mqtt.poll();

  if (IMU.accelerationAvailable()) {
    float x, y, z;
    IMU.readAcceleration(x, y, z);
    //total acceleration, about 1 g when the nano does not move
    float g = sqrt(x * x + y * y + z * z);

    //impact, max one event every 2 s so one fall does not send 10 events
    if (g > IMPACT_G && millis() - lastImpact > 2000) {
      lastImpact = millis();
      String payload = "{\"ts\":\"" + getTimestamp() + "\",\"event\":\"impact\",\"peak_g\":" + String(g, 2) + "}";
      sendMessage(TOPIC_EVENT, payload, false, 1);
      Serial.println(payload);
    }

    //telemetry every second
    if (millis() - lastSend >= 1000) {
      lastSend = millis();
      //battery is always 100 because the nano is powered by usb, it has no battery to measure
      String payload = "{\"ts\":\"" + getTimestamp() + "\",\"ax\":" + String(x, 2) + ",\"ay\":" + String(y, 2) + ",\"az\":" + String(z, 2) + ",\"battery\":100}";
      sendMessage(TOPIC_TELEMETRY, payload, false, 0);
      Serial.println(payload);
    }
  }
}
