// ============================================================================
//  config.h  -  edit THIS file only (Wi-Fi, laptop IP, secret).
// ============================================================================
#pragma once

// ---- Device identity: must match DEVICE_ID / DEVICE_TOPIC / DEVICE_SECRET in the laptop's .env
#define DEVICE_ID      "ESP32-MHM-001"
#define DEVICE_TOPIC   "esp32-01"
#define DEVICE_SECRET  "change-me-dt-secret-2026"

// ---- Wi-Fi + MQTT (optional).
// Leave WIFI_SSID empty ("") to use USB-serial only (run the serial gateway on the laptop).
// For Wi-Fi: laptop and ESP32 must be on the same 2.4 GHz network (a phone/laptop hotspot works),
// and MQTT_HOST must be the laptop's IPv4 address (PowerShell: ipconfig).
#define WIFI_SSID      ""
#define WIFI_PASS      ""
#define MQTT_HOST      "192.168.137.1"
#define MQTT_PORT      1883
#define MQTT_USER      ""          // only if you enabled broker authentication
#define MQTT_PASSWD    ""

// ---- Behaviour
#define SAMPLE_MS        2000      // DHT22 updates every ~2 s
#define LOAD_TOGGLE_MS   20000     // automatic MOSFET load toggling period (dashboard can switch to manual)
#define AUTO_TOGGLE      true
#define EDGE_THRESHOLD   3.5f      // Edge AI z-score threshold
#define USE_BUZZER       true      // short beep on a new Edge AI anomaly (GPIO 26)

// ---- Sound sensitivity (same as your hw_v8 settings)
#define SOUND_WINDOW_MS  100
#define SOUND_ATTEN      ADC_6db
#define SOUND_GAIN       1.0f

// ---- Pins (your fixed circuit)
#define DHT_PIN     4
#define SOUND_PIN   34
#define MOSFET_PIN  25
#define BUTTON_PIN  32
#define BUZZER_PIN  26
#define SDA_PIN     21
#define SCL_PIN     22

#define FW_VERSION  "dt-2.0"
