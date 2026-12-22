#include <Arduino.h>
#include <WiFi.h>
#include <PubSubClient.h>
#include <Preferences.h>
#include <math.h>

static const char* WIFI_SSID = "YOUR_SSID";
static const char* WIFI_PASS = "YOUR_PASS";
static const char* MQTT_HOST = "192.168.1.10";
static const uint16_t MQTT_PORT = 1883;
static const char* NODE_ID = "node1";

static const int ADC_PIN = 34;                 // ADC1_CH6 (input-only)
static const float V_NOM = 230.0f;
static const uint32_t SAMPLE_PERIOD_US = 250;  // ~4 kHz
static const int SAMPLES_PER_WINDOW = 2000;    // 0.5 s (~25 cycles @ 50 Hz)

WiFiClient espClient;
PubSubClient mqtt(espClient);
Preferences prefs;

float calAmpPerCount = 0.00085f;
float dcOffsetCounts = 2048.0f;
double whTotal = 0.0;
uint32_t lastMqttRetryMs = 0;
uint32_t lastPublishMs = 0;
uint32_t lastWindowUs = 0;

void ensureWiFi() {
  if (WiFi.status() == WL_CONNECTED) return;
  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASS);
  uint32_t start = millis();
  while (WiFi.status() != WL_CONNECTED && millis() - start < 15000) {
    delay(250);
  }
}

void ensureMQTT() {
  if (mqtt.connected() || WiFi.status() != WL_CONNECTED) return;
  if (millis() - lastMqttRetryMs < 2000) return;
  lastMqttRetryMs = millis();

  String clientId = String("esp32-energy-") + NODE_ID;
  String lwtTopic = String("home/energy/") + NODE_ID + "/status";
  mqtt.connect(clientId.c_str(), lwtTopic.c_str(), 1, true, "offline");
  if (mqtt.connected()) {
    mqtt.publish(lwtTopic.c_str(), "online", true);
  }
}

void setup() {
  Serial.begin(115200);
  analogReadResolution(12);
  analogSetPinAttenuation(ADC_PIN, ADC_11db);
  pinMode(ADC_PIN, INPUT);

  prefs.begin("energy_cal", false);
  calAmpPerCount = prefs.getFloat("cal_i", calAmpPerCount);
  whTotal = prefs.getDouble("wh_total", 0.0);

  ensureWiFi();
  mqtt.setServer(MQTT_HOST, MQTT_PORT);
  ensureMQTT();
  lastWindowUs = micros();
}

void loop() {
  ensureWiFi();
  ensureMQTT();
  mqtt.loop();

  double sumSqCurrent = 0.0;
  for (int i = 0; i < SAMPLES_PER_WINDOW; i++) {
    uint32_t t0 = micros();
    int raw = analogRead(ADC_PIN);
    dcOffsetCounts = 0.999f * dcOffsetCounts + 0.001f * static_cast<float>(raw);
    float centered = static_cast<float>(raw) - dcOffsetCounts;
    float currentSample = centered * calAmpPerCount;
    sumSqCurrent += static_cast<double>(currentSample) * currentSample;

    while (micros() - t0 < SAMPLE_PERIOD_US) {
      yield();
    }
  }

  uint32_t nowUs = micros();
  double elapsedHours = (nowUs - lastWindowUs) / 3.6e9;
  lastWindowUs = nowUs;

  float irms = static_cast<float>(sqrt(sumSqCurrent / SAMPLES_PER_WINDOW));
  float apparentW = irms * V_NOM;
  if (elapsedHours > 0.0 && elapsedHours < 0.01) {
    whTotal += static_cast<double>(apparentW) * elapsedHours;
  }

  if (millis() - lastPublishMs >= 1000 && mqtt.connected()) {
    char topic[64];
    char payload[192];
    snprintf(topic, sizeof(topic), "home/energy/%s/c1", NODE_ID);
    snprintf(
      payload,
      sizeof(payload),
      "{\"Irms\":%.3f,\"apparent_w\":%.1f,\"wh_total\":%.3f,\"ts\":%lu}",
      irms,
      apparentW,
      whTotal,
      static_cast<unsigned long>(millis())
    );
    mqtt.publish(topic, payload, true);
    lastPublishMs = millis();
  }
}