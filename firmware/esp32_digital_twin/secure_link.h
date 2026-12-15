// ============================================================================
//  secure_link.h  -  HMAC-SHA256 message authentication (self-contained, sha256_hmac.h)
//
//  Telemetry: mac = HMAC_SHA256(DEVICE_SECRET, canonical) where canonical is
//    v1|device_id|boot_id|seq|ts_ms|temp(.1f)|hum(.1f)|sound|sound_avg|load|label|
//      edge_ready|edge_flag|edge_score(.3f)|edge_feat|ina_current_mA(.2f)|fw
//  (NaN -> "nan"). Python twin: backend/security/device_auth.py
//
//  Commands from the laptop: cmd1|device_id|boot_id|cmd_seq|action|value  (+ mac)
//  accepted only for THIS boot session and a strictly increasing cmd_seq.
// ============================================================================
#pragma once
#include <Arduino.h>
#include "sha256_hmac.h"

static void hmacSha256Hex(const char* key, const char* msg, char out[65]) {
  uint8_t mac[32];
  hmacSha256((const uint8_t*)key, strlen(key), (const uint8_t*)msg, strlen(msg), mac);
  for (int i = 0; i < 32; i++) sprintf(out + 2 * i, "%02x", mac[i]);
  out[64] = '\0';
}

static bool constantTimeEq(const char* a, const char* b) {
  size_t la = strlen(a), lb = strlen(b);
  if (la != lb) return false;
  uint8_t diff = 0;
  for (size_t i = 0; i < la; i++) diff |= (uint8_t)(a[i] ^ b[i]);
  return diff == 0;
}

static void fmtFloat(char* buf, size_t n, float v, int decimals) {
  if (isnan(v)) { snprintf(buf, n, "nan"); return; }
  snprintf(buf, n, "%.*f", decimals, v);
}

static void jsonFloat(char* buf, size_t n, float v, int decimals) {
  if (isnan(v)) { snprintf(buf, n, "null"); return; }
  snprintf(buf, n, "%.*f", decimals, v);
}

// Minimal JSON field extraction for the flat command objects sent by the backend.
static bool jsonField(const String& s, const char* key, String& out) {
  String k = String("\"") + key + "\":";
  int i = s.indexOf(k);
  if (i < 0) return false;
  i += k.length();
  while (i < (int)s.length() && s[i] == ' ') i++;
  if (i < (int)s.length() && s[i] == '"') {
    int j = s.indexOf('"', i + 1);
    if (j < 0) return false;
    out = s.substring(i + 1, j);
  } else {
    int j = i;
    while (j < (int)s.length() && s[j] != ',' && s[j] != '}') j++;
    out = s.substring(i, j);
    out.trim();
  }
  return true;
}
