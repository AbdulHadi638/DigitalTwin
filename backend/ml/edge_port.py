"""Logic replica of the ESP32 Edge AI (firmware/esp32_digital_twin/edge_ai.h) - keep the two in sync.

Used to replay recorded sessions through the on-device algorithm and to compare
Edge AI decisions with the laptop ML models.

Algorithm
  features : temp_C, humidity_pct, d_humidity (shared environment baseline)
             log1p(sound)                       (separate baseline per load state ON/OFF,
                                                 because the switched load can change acoustics)
  calibrate: first CAL_ENV / CAL_SOUND samples -> Welford mean/variance. A calibration sample
             that is already > CAL_GUARD sigma away is rejected, so a disturbance during
             start-up is not learned as normal.
  infer    : z_i = |x_i - mu_i| / max(sd_i, floor_i);  score = max z_i;  flag = score > threshold
  adapt    : only NON-flagged and NON-labelled samples nudge the baseline (EWMA, ALPHA)
             -> abnormal behaviour is never learned as normal.
"""
from __future__ import annotations

import math

FEATURES = ["temp", "hum", "dhum", "sound"]
FLOORS = [0.15, 0.5, 0.3, 0.6]
CAL_ENV, CAL_SOUND = 12, 5
CAL_GUARD = 6.0
ALPHA = 0.05
THRESHOLD = 3.5


class Stat:
    __slots__ = ("n", "mean", "var", "floor")

    def __init__(self, floor: float):
        self.n, self.mean, self.var, self.floor = 0, 0.0, 0.0, floor

    def sd(self) -> float:
        return max(math.sqrt(self.var), self.floor)

    def z(self, x: float) -> float:
        return abs(x - self.mean) / self.sd()

    def guard_ok(self, x: float) -> bool:
        """During calibration: reject a sample that is already > CAL_GUARD sigma from the running mean."""
        if self.n < 4:
            return True
        sd = max(math.sqrt(self.var / (self.n - 1)), self.floor)
        return abs(x - self.mean) / sd <= CAL_GUARD

    def calibrate(self, x: float, target: int) -> None:
        """Welford step; var holds M2 until n == target, then becomes the sample variance."""
        self.n += 1
        d = x - self.mean
        self.mean += d / self.n
        self.var += d * (x - self.mean)
        if self.n == target:
            self.var = self.var / (self.n - 1)

    def adapt(self, x: float) -> None:
        d = x - self.mean
        self.mean += ALPHA * d
        self.var = (1 - ALPHA) * (self.var + ALPHA * d * d)


class EdgeDetector:
    def __init__(self, threshold: float = THRESHOLD):
        self.threshold = threshold
        self.reset()

    def reset(self):
        self.env = [Stat(FLOORS[0]), Stat(FLOORS[1]), Stat(FLOORS[2])]
        self.snd = [Stat(FLOORS[3]), Stat(FLOORS[3])]
        self.prev_hum = None

    def ready(self, s: int) -> bool:
        return self.env[0].n >= CAL_ENV and self.snd[s].n >= CAL_SOUND

    def evaluate(self, load_state: int, temp, hum, sound: int, label: int):
        """Returns (ready, flag, score, feature_name)."""
        s = 1 if load_state else 0
        if temp is None or hum is None or (isinstance(temp, float) and math.isnan(temp)):
            return int(self.ready(s)), 1, 99.0, "sensor"   # DHT22 failure is itself a health anomaly
        dh = 0.0 if self.prev_hum is None else hum - self.prev_hum
        self.prev_hum = hum
        x = [temp, hum, dh, math.log1p(max(sound, 0))]
        stats = [self.env[0], self.env[1], self.env[2], self.snd[s]]

        if not self.ready(s):
            if not label:
                if self.env[0].n < CAL_ENV and all(stats[i].guard_ok(x[i]) for i in range(3)):
                    for i in range(3):
                        stats[i].calibrate(x[i], CAL_ENV)
                if self.snd[s].n < CAL_SOUND and self.snd[s].guard_ok(x[3]):
                    self.snd[s].calibrate(x[3], CAL_SOUND)
            return 0, 0, 0.0, ""

        best, feat = 0.0, 0
        for i in range(4):
            z = stats[i].z(x[i])
            if z > best:
                best, feat = z, i
        flag = 1 if best > self.threshold else 0
        if not flag and not label:
            for i in range(4):
                stats[i].adapt(x[i])
        return 1, flag, round(best, 3), FEATURES[feat]


def replay(df) -> list[tuple]:
    """Run each session (ordered by ts) through a fresh detector, like a fresh ESP32 boot."""
    out = {}
    for _, g in df.sort_values(["session_id", "ts_ms"]).groupby("session_id", sort=False):
        det = EdgeDetector()
        for idx, r in g.iterrows():
            t = None if r["temp_C"] != r["temp_C"] else float(r["temp_C"])
            h = None if r["humidity_pct"] != r["humidity_pct"] else float(r["humidity_pct"])
            out[idx] = det.evaluate(int(r["load_state"]), t, h, int(r["sound"]), int(r["label"]))
    return [out[i] for i in df.index]
