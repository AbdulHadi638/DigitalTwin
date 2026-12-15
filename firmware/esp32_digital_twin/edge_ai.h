// ============================================================================
//  edge_ai.h  -  on-device anomaly detector (runs on the ESP32, no laptop needed)
//  Python replica for evaluation: backend/ml/edge_port.py  (keep both in sync)
//
//  features : temperature, humidity, d(humidity)  -> one shared environment baseline
//             log1p(sound peak-to-peak)           -> one baseline per load state (OFF / ON)
//  calibrate: first CAL_ENV / CAL_SOUND samples (Welford mean/variance); samples already
//             > CAL_GUARD sigma away are rejected so a start-up disturbance is not learned
//  infer    : z = |x - mean| / max(sd, floor);  score = max z;  flag = score > threshold
//  adapt    : only NON-flagged, NON-labelled samples nudge the baseline (EWMA) ->
//             abnormal behaviour is never learned as normal
// ============================================================================
#pragma once
#include <math.h>

namespace edge {

static const uint16_t CAL_ENV = 12;
static const uint16_t CAL_SOUND = 5;
static const float CAL_GUARD = 6.0f;
static const float ALPHA = 0.05f;
static const char* FEATURE_NAMES[4] = {"temp", "hum", "dhum", "sound"};
static const float FLOORS[4] = {0.15f, 0.5f, 0.3f, 0.6f};

struct Stat {
  uint16_t n = 0;
  float mean = 0.0f;
  float var = 0.0f;    // holds Welford M2 during calibration, variance afterwards
  float floorSd = 0.1f;

  float sd() const { float s = sqrtf(var); return s > floorSd ? s : floorSd; }
  float z(float x) const { return fabsf(x - mean) / sd(); }
  bool guardOk(float x) const {
    if (n < 4) return true;
    float s = sqrtf(var / (n - 1));
    if (s < floorSd) s = floorSd;
    return fabsf(x - mean) / s <= CAL_GUARD;
  }
  void calibrate(float x, uint16_t target) {
    n++;
    float d = x - mean;
    mean += d / n;
    var += d * (x - mean);
    if (n == target) var = var / (n - 1);
  }
  void adapt(float x) {
    float d = x - mean;
    mean += ALPHA * d;
    var = (1.0f - ALPHA) * (var + ALPHA * d * d);
  }
};

class Detector {
 public:
  float threshold = 3.5f;

  void reset() {
    for (int i = 0; i < 3; i++) { env[i] = Stat(); env[i].floorSd = FLOORS[i]; }
    for (int s = 0; s < 2; s++) { snd[s] = Stat(); snd[s].floorSd = FLOORS[3]; }
    hasPrev = false;
  }

  bool ready(int s) const { return env[0].n >= CAL_ENV && snd[s].n >= CAL_SOUND; }

  // outputs: ready, flag, score, feature name ("" while calibrating)
  void evaluate(int loadState, float temp, float hum, int sound, int label,
                int& outReady, int& outFlag, float& outScore, const char*& outFeat) {
    int s = loadState ? 1 : 0;
    if (isnan(temp) || isnan(hum)) {          // DHT22 failure is itself a health anomaly
      outReady = ready(s); outFlag = 1; outScore = 99.0f; outFeat = "sensor";
      return;
    }
    float dh = hasPrev ? hum - prevHum : 0.0f;
    prevHum = hum; hasPrev = true;
    float x[4] = {temp, hum, dh, log1pf((float)(sound > 0 ? sound : 0))};
    Stat* st[4] = {&env[0], &env[1], &env[2], &snd[s]};

    if (!ready(s)) {
      if (!label) {
        if (env[0].n < CAL_ENV && st[0]->guardOk(x[0]) && st[1]->guardOk(x[1]) && st[2]->guardOk(x[2]))
          for (int i = 0; i < 3; i++) st[i]->calibrate(x[i], CAL_ENV);
        if (snd[s].n < CAL_SOUND && snd[s].guardOk(x[3])) snd[s].calibrate(x[3], CAL_SOUND);
      }
      outReady = 0; outFlag = 0; outScore = 0.0f; outFeat = "";
      return;
    }
    float best = 0.0f; int feat = 0;
    for (int i = 0; i < 4; i++) {
      float z = st[i]->z(x[i]);
      if (z > best) { best = z; feat = i; }
    }
    int flag = best > threshold ? 1 : 0;
    if (!flag && !label)
      for (int i = 0; i < 4; i++) st[i]->adapt(x[i]);
    outReady = 1; outFlag = flag; outScore = best; outFeat = FEATURE_NAMES[feat];
  }

 private:
  Stat env[3];
  Stat snd[2];
  float prevHum = 0.0f;
  bool hasPrev = false;
};

}  // namespace edge
