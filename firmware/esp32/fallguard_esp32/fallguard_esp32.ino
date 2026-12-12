#include <WiFi.h>
#include <DHT.h>
#include "secrets.h"

//pin where the dht11 data wire is plugged (change if different on the board)
#define DHT_PIN 4
#define DHT_TYPE DHT11

DHT dht(DHT_PIN, DHT_TYPE);

//time of the last reading in ms, used to read every 10 s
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

void setup() {
  Serial.begin(115200);
  dht.begin();
  connectWifi();
}

void loop() {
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
    Serial.print("temperature: ");
    Serial.print(temperature);
    Serial.print(" humidity: ");
    Serial.println(humidity);
  }
}
