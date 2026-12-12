#include <WiFi.h>
#include <PubSubClient.h>
#include <DHT.h>
#include <time.h>
#include "secrets.h"

//pin where the dht11 data wire is plugged
#define DHT_PIN 4
#define DHT_TYPE DHT11
//pin of the alarm, 2 = blue led on the esp32 board
#define ALARM_PIN 2

//topics from the shared contract
#define TOPIC_TELEMETRY "carehome/room1/env/e1/telemetry"
#define TOPIC_ENV_STATUS "carehome/room1/env/e1/status"
#define TOPIC_ALARM_CMD "carehome/room1/alarm/a1/cmd"
#define TOPIC_ALARM_STATE "carehome/room1/alarm/a1/state"
#define TOPIC_ALARM_STATUS "carehome/room1/alarm/a1/status"

DHT dht(DHT_PIN, DHT_TYPE);
WiFiClient wifiClient;
PubSubClient mqtt(wifiClient);

unsigned long lastSend = 0;

void connectWifi() {
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  Serial.print("connecting to wifi");
  while (WiFi.status() != WL_CONNECTED) {
    delay(500);
    Serial.print(".");
  }
  Serial.println();
  Serial.print("connected, ip: ");
  Serial.println(WiFi.localIP());
}

//returns the utc time like 2026-11-25T10:00:00Z
String getTimestamp() {
  struct tm t;
  getLocalTime(&t);
  char buf[25];
  strftime(buf, sizeof(buf), "%Y-%m-%dT%H:%M:%SZ", &t);
  return String(buf);
}

//turns the alarm on or off and sends the new state to the broker
//setAlarm(true) for alarm_on, false for off, the parameter on says which one
//called by onMessage
void setAlarm(bool on) {
  String state;
  if (on) {
    digitalWrite(ALARM_PIN, HIGH); //physically switches the pin
    state = "on";
  } else {
    digitalWrite(ALARM_PIN, LOW);
    state = "off"; //state keeps the word "on" or off to put it in the message just after
  }
  //json from the contract: {"ts":"...","alarm":"on"}
  String payload = "{\"ts\":\"" + getTimestamp() + "\",\"alarm\":\"" + state + "\"}";
  //true = retained, the broker keeps the last state
  mqtt.publish(TOPIC_ALARM_STATE, payload.c_str(), true); //if the esp32 turns the alarm on then node-red restarts 5min later, the node red will know if the alarm is on with this
  Serial.println(payload);
}

//called automatically when a message arrives on a topic we subscribed to
void onMessage(char* topic, byte* payload, unsigned int length) {
  //payload is a list of bytes, we turn it into a String letter by letter
  String msg = "";
  for (int i = 0; i < length; i++) {
    msg += (char)payload[i];
  }
  Serial.println("received on " + String(topic) + ": " + msg);

  //command from node-red: {"cmd":"alarm_on"} or {"cmd":"alarm_off"}
  if (String(topic) == TOPIC_ALARM_CMD) {
    if (msg.indexOf("alarm_on") >= 0) {
      setAlarm(true);
    } else if (msg.indexOf("alarm_off") >= 0) {
      setAlarm(false);
    }
  }
}

void connectMqtt() {
  while (!mqtt.connected()) { //loop as long as not connected to broker. called from loop every time connexion lost so the esp 32 reconnects by itself
    Serial.print("connecting to mqtt... ");
    //last will: if the esp32 disconnects suddenly, the broker publishes "offline" for us
    //args: client id, will topic, will qos, will retained, will message
    if (mqtt.connect("esp32-room1", TOPIC_ALARM_STATUS, 1, true, "offline")) { //infos we give to broker, client id (unique) and the Last Will 
     // ^ the broker keeps this msg ready & sends it ONLY if board disappears suddenly (power cut, crash, connexion lost)
     //bc the esp32 can't send offline itself in that case (its dead!) so the broker does it for it
      Serial.println("ok"); 
      //say we are online (retained so it stays visible)
      mqtt.publish(TOPIC_ALARM_STATUS, "online", true);
      mqtt.publish(TOPIC_ENV_STATUS, "online", true); //once connect
      // ^ once connected: publish online on same topic as last will > broker always keeps latest of the two ^
      //^ so, true true current state of the board . miti's part relies on this !!
      //listen to the alarm command
      mqtt.subscribe(TOPIC_ALARM_CMD, 1);
    } else {
      //-2 = broker not reachable
      Serial.print("failed, state ");
      Serial.println(mqtt.state());
      delay(2000);
    }
  }
}

void setup() {
  Serial.begin(115200);
  pinMode(ALARM_PIN, OUTPUT);
  digitalWrite(ALARM_PIN, LOW);
  dht.begin();
  connectWifi();
  //get the time from the internet, 0 = utc
  configTime(0, 0, "pool.ntp.org");
  mqtt.setServer(MQTT_HOST, MQTT_PORT);
  //which function to call when a message arrives
  mqtt.setCallback(onMessage);
}

void loop() {
  if (!mqtt.connected()) {
    connectMqtt();
  }
  //lets the library send and receive messages
  mqtt.loop();

  //every 10 s
  if (millis() - lastSend >= 10000) {
    lastSend = millis();
    float temperature = dht.readTemperature();
    float humidity = dht.readHumidity();
    if (isnan(temperature) || isnan(humidity)) {
      Serial.println("dht11 read failed");
      return;
    }
    //json from the contract: {"ts":"...","temperature":21.5,"humidity":48}
    String payload = "{\"ts\":\"" + getTimestamp() + "\",\"temperature\":" + String(temperature, 1) + ",\"humidity\":" + String(humidity, 0) + "}";
    mqtt.publish(TOPIC_TELEMETRY, payload.c_str());
    Serial.println(payload);
  }
}
