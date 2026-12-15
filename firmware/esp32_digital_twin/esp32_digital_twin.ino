// ============================================================================
//  esp32_digital_twin.ino  -  PHYSICAL TWIN firmware  (v dt-2.0, evolved from your hw_v8)
//
//  Blockchain-Based Digital Twin Data Integrity - Machine Health Monitoring
//   * DHT22 temperature/humidity (GPIO 4), KY-038 sound peak-to-peak (GPIO 34)
//   * MOSFET load control (GPIO 25), push-button anomaly label (GPIO 32), buzzer (GPIO 26)
//   * INA219 probed on I2C (21/22); it is NOT operational, so the laptop's virtual
//     potentiometer provides current/voltage/power (electrical_source=backend_virtual)
//   * Edge AI: rolling z-score detector, decides locally, no laptop needed   (edge_ai.h)
//   * Security: every message HMAC-SHA256 signed; boot_id + seq + uptime for replay protection
//   * Transport: MQTT over Wi-Fi when configured & connected, otherwise USB serial lines
//     ("TLM {...}") that the laptop's serial gateway forwards to the same MQTT topic
//   * Downlink: signed commands on machine/<id>/config (load on/off, auto, buzz, recalibrate,
//     threshold) - unsigned / stale / other-boot commands are rejected
//
//  Libraries (Arduino IDE > Library Manager):
//    "DHT sensor library" + "Adafruit Unified Sensor" (Adafruit), "Adafruit INA219", "PubSubClient" (Nick O'Leary)
//  Board: "ESP32 Dev Module" (esp32 by Espressif Systems). Serial Monitor 115200 baud.
// ============================================================================
#include <WiFi.h>
#include <PubSubClient.h>
#include <Wire.h>
#include <DHT.h>
#include <Adafruit_INA219.h>
#include "config.h"
#include "edge_ai.h"
#include "secure_link.h"

DHT dht(DHT_PIN, DHT22);
Adafruit_INA219 ina;
WiFiClient wifiClient;
PubSubClient mqtt(wifiClient);
edge::Detector detector;

bool hasINA = false;
bool loadOn = false;
bool autoToggle = AUTO_TOGGLE;
bool lastButton = false;
int lastEdgeFlag = 0;
char bootId[9];
uint32_t seqNo = 0;
uint32_t lastCmdSeq = 0;
unsigned long lastToggle = 0, lastSample = 0, lastMqttTry = 0, lastStatus = 0, buzzerUntil = 0;
String serialLine;

String topicFor(const char* kind) { return String("machine/") + DEVICE_TOPIC + "/" + kind; }
bool wifiEnabled() { return strlen(WIFI_SSID) > 0; }
bool mqttUp() { return wifiEnabled() && mqtt.connected(); }

// ---------------------------------------------------------------------------- output helpers
// Sends on MQTT when connected, otherwise as a prefixed line on USB serial (for the gateway).
void sendMessage(const char* kind, const char* prefix, const String& json) {
  if (mqttUp() && mqtt.publish(topicFor(kind).c_str(), json.c_str())) return;
  Serial.print(prefix);
  Serial.println(json);
}

void sendEvent(const char* type, const String& text) {
  String j = String("{\"device_id\":\"") + DEVICE_ID + "\",\"type\":\"" + type + "\",\"text\":\"" + text + "\"}";
  sendMessage("events", "EVT ", j);
}

void sendStatus(const char* state, const char* ack = "") {
  char buf[360];
  snprintf(buf, sizeof(buf),
           "{\"device_id\":\"%s\",\"state\":\"%s\",\"boot_id\":\"%s\",\"fw\":\"%s\",\"link\":\"%s\",\"ip\":\"%s\","
           "\"rssi\":%d,\"uptime_ms\":%lu,\"auto_toggle\":%s,\"edge_threshold\":%.2f,\"ina219\":%s,\"ack\":\"%s\"}",
           DEVICE_ID, state, bootId, FW_VERSION, mqttUp() ? "wifi" : "serial",
           WiFi.status() == WL_CONNECTED ? WiFi.localIP().toString().c_str() : "",
           WiFi.status() == WL_CONNECTED ? (int)WiFi.RSSI() : 0, millis(),
           autoToggle ? "true" : "false", detector.threshold, hasINA ? "true" : "false", ack);
  if (mqttUp()) mqtt.publish(topicFor("status").c_str(), buf, true);
  else { Serial.print("STS "); Serial.println(buf); }
}

void setLoad(bool on) {
  loadOn = on;
  digitalWrite(MOSFET_PIN, on ? HIGH : LOW);
}

void beep(unsigned ms) {
  if (!USE_BUZZER) return;
  digitalWrite(BUZZER_PIN, HIGH);
  buzzerUntil = millis() + ms;
}

// ---------------------------------------------------------------------------- sensors
void scanI2C() {
  Serial.println("Scanning I2C bus...");
  int found = 0;
  for (uint8_t addr = 1; addr < 127; addr++) {
    Wire.beginTransmission(addr);
    if (Wire.endTransmission() == 0) { Serial.printf("  device at 0x%02X\n", addr); found++; }
  }
  if (!found) Serial.println("  NO I2C devices found (INA219 not operational -> laptop virtual potentiometer is used)");
}

void readSound(int& pp, int& avg) {
  int mn = 4095, mx = 0;
  long sum = 0, n = 0;
  unsigned long start = millis();
  while (millis() - start < SOUND_WINDOW_MS) {
    int v = analogRead(SOUND_PIN);
    if (v < mn) mn = v;
    if (v > mx) mx = v;
    sum += v; n++;
  }
  pp = (int)((mx - mn) * SOUND_GAIN);
  if (pp > 4095) pp = 4095;
  avg = n ? (int)(sum / n) : 0;
}

// ---------------------------------------------------------------------------- downlink commands
void handleCommand(const String& line) {
  String dev, boot, seqS, action, value, mac;
  if (!jsonField(line, "device_id", dev) || !jsonField(line, "boot_id", boot) || !jsonField(line, "cmd_seq", seqS) ||
      !jsonField(line, "action", action) || !jsonField(line, "mac", mac)) {
    Serial.println("[cmd] malformed command ignored");
    return;
  }
  jsonField(line, "value", value);
  String canon = "cmd1|" + dev + "|" + boot + "|" + seqS + "|" + action + "|" + value;
  char expect[65];
  hmacSha256Hex(DEVICE_SECRET, canon.c_str(), expect);
  uint32_t cseq = (uint32_t)seqS.toInt();
  if (!constantTimeEq(expect, mac.c_str())) { Serial.println("[cmd] REJECTED: bad HMAC"); sendEvent("security", "command rejected: bad HMAC"); return; }
  if (dev != DEVICE_ID || boot != bootId) { Serial.println("[cmd] REJECTED: wrong device/boot session"); return; }
  if (cseq <= lastCmdSeq) { Serial.println("[cmd] REJECTED: replayed command"); sendEvent("security", "command rejected: replay"); return; }
  lastCmdSeq = cseq;

  if (action == "load_on")       { autoToggle = false; setLoad(true); }
  else if (action == "load_off") { autoToggle = false; setLoad(false); }
  else if (action == "auto_on")  { autoToggle = true; lastToggle = millis(); }
  else if (action == "auto_off") { autoToggle = false; }
  else if (action == "buzz")     { beep(400); }
  else if (action == "recalibrate") { detector.reset(); }
  else if (action == "set_threshold") {
    float t = value.toFloat();
    if (t >= 2.0f && t <= 10.0f) detector.threshold = t;
  }
  Serial.printf("[cmd] accepted #%lu: %s %s\n", (unsigned long)cseq, action.c_str(), value.c_str());
  sendStatus("online", action.c_str());
}

void mqttCallback(char* topic, byte* payload, unsigned int len) {
  String s;
  s.reserve(len);
  for (unsigned int i = 0; i < len; i++) s += (char)payload[i];
  handleCommand(s);
}

void pollSerial() {
  while (Serial.available()) {
    char c = Serial.read();
    if (c == '\n') {
      serialLine.trim();
      if (serialLine.startsWith("{")) handleCommand(serialLine);
      serialLine = "";
    } else if (serialLine.length() < 512) {
      serialLine += c;
    }
  }
}

// ---------------------------------------------------------------------------- connectivity
void maintainMqtt() {
  if (!wifiEnabled()) return;
  if (WiFi.status() != WL_CONNECTED) {
    if (millis() - lastMqttTry > 15000) { lastMqttTry = millis(); WiFi.disconnect(); WiFi.begin(WIFI_SSID, WIFI_PASS); }
    return;
  }
  if (mqtt.connected()) { mqtt.loop(); return; }
  if (millis() - lastMqttTry < 5000) return;
  lastMqttTry = millis();
  String cid = String("esp32-") + bootId;
  String will = String("{\"device_id\":\"") + DEVICE_ID + "\",\"state\":\"offline\"}";
  bool ok = strlen(MQTT_USER)
      ? mqtt.connect(cid.c_str(), MQTT_USER, MQTT_PASSWD, topicFor("status").c_str(), 1, true, will.c_str())
      : mqtt.connect(cid.c_str(), topicFor("status").c_str(), 1, true, will.c_str());
  if (ok) {
    mqtt.subscribe(topicFor("config").c_str(), 1);
    Serial.printf("[net] MQTT connected to %s:%d as %s\n", MQTT_HOST, MQTT_PORT, cid.c_str());
    sendStatus("online");
  } else {
    Serial.printf("[net] MQTT connect failed (state %d) - using USB serial meanwhile\n", mqtt.state());
  }
}

// ---------------------------------------------------------------------------- setup / loop
void setup() {
  Serial.begin(115200);
  delay(400);
  snprintf(bootId, sizeof(bootId), "%08lx", (unsigned long)esp_random());
  Serial.printf("\n=== Digital Twin firmware %s | device %s | boot %s ===\n", FW_VERSION, DEVICE_ID, bootId);
  {  // HMAC self-test, RFC 4231 test case 2
    char tv[65];
    hmacSha256Hex("Jefe", "what do ya want for nothing?", tv);
    Serial.printf("HMAC-SHA256 self-test: %s\n",
      strcmp(tv, "5bdcc146bf60754e6a042426089575c75a003f089d2739839dec58b964ec3843") == 0 ? "OK" : "FAILED");
  }

  analogReadResolution(12);
  analogSetPinAttenuation(SOUND_PIN, SOUND_ATTEN);
  pinMode(MOSFET_PIN, OUTPUT);
  setLoad(false);
  pinMode(BUTTON_PIN, INPUT_PULLUP);
  pinMode(BUZZER_PIN, OUTPUT);
  digitalWrite(BUZZER_PIN, LOW);

  Wire.begin(SDA_PIN, SCL_PIN);
  scanI2C();
  hasINA = ina.begin();
  if (hasINA) { ina.setCalibration_16V_400mA(); Serial.println("INA219 found - its reading is sent as ina_current_mA"); }
  else Serial.println("INA219 not found - electrical values come from the laptop's virtual potentiometer");
  dht.begin();

  detector.reset();
  detector.threshold = EDGE_THRESHOLD;

  if (wifiEnabled()) {
    WiFi.mode(WIFI_STA);
    WiFi.begin(WIFI_SSID, WIFI_PASS);
    mqtt.setServer(MQTT_HOST, MQTT_PORT);
    mqtt.setBufferSize(1024);
    mqtt.setCallback(mqttCallback);
    mqtt.setKeepAlive(20);
    Serial.printf("[net] connecting to Wi-Fi '%s' (MQTT broker %s:%d) ...\n", WIFI_SSID, MQTT_HOST, MQTT_PORT);
  } else {
    Serial.println("[net] Wi-Fi not configured - USB serial mode (run the serial gateway on the laptop)");
  }
  lastToggle = millis();
  sendStatus("online");
}

void loop() {
  pollSerial();
  maintainMqtt();
  if (buzzerUntil && millis() > buzzerUntil) { digitalWrite(BUZZER_PIN, LOW); buzzerUntil = 0; }

  if (autoToggle && millis() - lastToggle >= LOAD_TOGGLE_MS) {
    setLoad(!loadOn);
    lastToggle = millis();
  }

  bool pressed = digitalRead(BUTTON_PIN) == LOW;
  if (pressed != lastButton) {
    lastButton = pressed;
    sendEvent("button", pressed ? "push-button pressed (operator label = abnormal)" : "push-button released");
  }

  if (millis() - lastSample < SAMPLE_MS) { delay(5); return; }
  lastSample = millis();

  // ---- acquire
  float t = dht.readTemperature();
  float h = dht.readHumidity();
  int soundPP, soundAvg;
  readSound(soundPP, soundAvg);
  int label = pressed ? 1 : 0;
  float inaCurrent = hasINA ? ina.getCurrent_mA() : NAN;

  // ---- edge AI (local decision)
  int eReady, eFlag; float eScore; const char* eFeat;
  detector.evaluate(loadOn ? 1 : 0, t, h, soundPP, label, eReady, eFlag, eScore, eFeat);
  if (eFlag && !lastEdgeFlag) { beep(150); sendEvent("edge", String("Edge AI anomaly on ") + eFeat); }
  lastEdgeFlag = eFlag;

  // ---- sign
  seqNo++;
  unsigned long ts = millis();
  char sT[12], sH[12], sE[12], sI[12], jT[12], jH[12], jI[12];
  fmtFloat(sT, sizeof sT, t, 1);   jsonFloat(jT, sizeof jT, t, 1);
  fmtFloat(sH, sizeof sH, h, 1);   jsonFloat(jH, sizeof jH, h, 1);
  fmtFloat(sE, sizeof sE, eScore, 3);
  fmtFloat(sI, sizeof sI, inaCurrent, 2); jsonFloat(jI, sizeof jI, inaCurrent, 2);
  char canon[256];
  snprintf(canon, sizeof canon, "v1|%s|%s|%lu|%lu|%s|%s|%d|%d|%d|%d|%d|%d|%s|%s|%s|%s",
           DEVICE_ID, bootId, (unsigned long)seqNo, ts, sT, sH, soundPP, soundAvg, loadOn ? 1 : 0, label,
           eReady, eFlag, sE, eFeat, sI, FW_VERSION);
  char mac[65];
  hmacSha256Hex(DEVICE_SECRET, canon, mac);

  // ---- publish
  char json[640];
  snprintf(json, sizeof json,
           "{\"device_id\":\"%s\",\"boot_id\":\"%s\",\"seq\":%lu,\"ts_ms\":%lu,\"temp_C\":%s,\"humidity_pct\":%s,"
           "\"sound\":%d,\"sound_avg\":%d,\"load_state\":%d,\"label\":%d,\"edge_ready\":%d,\"edge_flag\":%d,"
           "\"edge_score\":%s,\"edge_feat\":\"%s\",\"ina_current_mA\":%s,\"fw\":\"%s\",\"rssi\":%d,\"mac\":\"%s\"}",
           DEVICE_ID, bootId, (unsigned long)seqNo, ts, jT, jH, soundPP, soundAvg, loadOn ? 1 : 0, label,
           eReady, eFlag, sE, eFeat, jI, FW_VERSION, WiFi.status() == WL_CONNECTED ? (int)WiFi.RSSI() : 0, mac);
  sendMessage("telemetry", "TLM ", String(json));

  if (mqttUp()) {   // human-readable echo for the Arduino Serial Monitor
    Serial.printf("[mqtt] seq %lu  T=%s RH=%s sound=%d load=%d label=%d edge=%s |z|=%s %s\n",
                  (unsigned long)seqNo, sT, sH, soundPP, loadOn ? 1 : 0, label,
                  eReady ? (eFlag ? "ANOMALY" : "ok") : "calibrating", sE, eFeat);
  }
  if (isnan(t) || isnan(h)) Serial.println("  ! DHT read failed");
  if (millis() - lastStatus > 15000) { lastStatus = millis(); sendStatus("online"); }
}
