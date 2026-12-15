-- SQL analytics over the twin's dataset (SQLite, rebuilt by backend/eda/run_eda.py).
-- Each block: "-- name:" key, "-- title:" caption, then one SELECT statement ending in ';'.

-- name: session_overview
-- title: Collection sessions at a glance
SELECT session_id,
       COUNT(*)                                   AS readings,
       ROUND((MAX(ts_ms) - MIN(ts_ms)) / 1000.0, 1) AS duration_s,
       ROUND(AVG(temp_C), 2)                      AS avg_temp_C,
       ROUND(MIN(temp_C), 1) || ' - ' || ROUND(MAX(temp_C), 1) AS temp_range,
       ROUND(AVG(humidity_pct), 1)                AS avg_rh,
       ROUND(MIN(humidity_pct), 1) || ' - ' || ROUND(MAX(humidity_pct), 1) AS rh_range,
       MAX(sound)                                 AS peak_sound,
       SUM(label)                                 AS manual_labels,
       GROUP_CONCAT(DISTINCT transport)           AS transport
FROM readings GROUP BY session_id ORDER BY MIN(received_order);

-- name: load_state_comparison
-- title: MOSFET load ON vs OFF (real sensor channels)
SELECT CASE load_state WHEN 1 THEN 'ON' ELSE 'OFF' END AS load,
       COUNT(*) AS readings,
       ROUND(AVG(temp_C), 2) AS avg_temp_C,
       ROUND(AVG(humidity_pct), 2) AS avg_rh,
       ROUND(AVG(sound), 1) AS avg_sound_pp,
       ROUND(AVG(CASE WHEN sound >= 1000 THEN 1.0 ELSE 0 END) * 100, 1) AS pct_loud
FROM readings GROUP BY load_state ORDER BY load_state;

-- name: saturation_episodes
-- title: Humidity-saturation episodes (RH >= 95 %) - gaps-and-islands with window functions
WITH flagged AS (
  SELECT session_id, seq, ts_ms, temp_C, humidity_pct,
         CASE WHEN humidity_pct >= 95 THEN 1 ELSE 0 END AS sat,
         ROW_NUMBER() OVER (PARTITION BY session_id ORDER BY ts_ms) AS rn
  FROM readings),
islands AS (
  SELECT *, rn - ROW_NUMBER() OVER (PARTITION BY session_id, sat ORDER BY ts_ms) AS grp
  FROM flagged)
SELECT session_id,
       MIN(seq) AS first_seq, MAX(seq) AS last_seq, COUNT(*) AS readings,
       ROUND((MAX(ts_ms) - MIN(ts_ms)) / 1000.0, 1) AS duration_s,
       ROUND(MAX(temp_C), 1) AS peak_temp_C, ROUND(MIN(humidity_pct), 1) AS min_rh
FROM islands WHERE sat = 1
GROUP BY session_id, grp HAVING COUNT(*) >= 2 ORDER BY duration_s DESC;

-- name: loudest_bursts
-- title: Loudest acoustic bursts with neighbouring context (LAG/LEAD)
SELECT * FROM (
  SELECT session_id, seq, sound, sound_avg,
         LAG(sound)  OVER w AS prev_sound,
         LEAD(sound) OVER w AS next_sound,
         CASE load_state WHEN 1 THEN 'ON' ELSE 'OFF' END AS load,
         RANK() OVER (ORDER BY sound DESC, sound_avg DESC) AS loudness_rank
  FROM readings WINDOW w AS (PARTITION BY session_id ORDER BY ts_ms))
WHERE loudness_rank <= 10 ORDER BY loudness_rank;

-- name: temperature_rate
-- title: Fastest temperature changes between consecutive readings
SELECT * FROM (
  SELECT session_id, seq, temp_C,
         ROUND(temp_C - LAG(temp_C) OVER w, 2) AS d_temp,
         ROUND((temp_C - LAG(temp_C) OVER w) / ((ts_ms - LAG(ts_ms) OVER w) / 60000.0), 2) AS C_per_min,
         humidity_pct
  FROM readings WINDOW w AS (PARTITION BY session_id ORDER BY ts_ms))
WHERE d_temp IS NOT NULL ORDER BY ABS(C_per_min) DESC LIMIT 8;

-- name: minute_profile
-- title: Per-minute profile (time-bucketed aggregates)
SELECT session_id, CAST(ts_ms / 60000 AS INT) AS minute,
       COUNT(*) AS n, ROUND(AVG(temp_C), 2) AS avg_temp_C, ROUND(AVG(humidity_pct), 1) AS avg_rh,
       MAX(sound) AS max_sound, ROUND(AVG(load_state) * 100) AS pct_load_on
FROM readings GROUP BY session_id, minute ORDER BY session_id, minute;

-- name: sampling_quality
-- title: Sampling regularity & data quality
SELECT session_id,
       ROUND(AVG(dt), 3) AS mean_interval_s, ROUND(MIN(dt), 3) AS min_interval_s, ROUND(MAX(dt), 3) AS max_interval_s,
       SUM(CASE WHEN dt > 3 THEN 1 ELSE 0 END) AS gaps_over_3s,
       SUM(CASE WHEN humidity_pct >= 99.9 THEN 1 ELSE 0 END) AS rh_pinned_100,
       SUM(CASE WHEN sound >= 4095 THEN 1 ELSE 0 END) AS sound_clipped
FROM (SELECT session_id, humidity_pct, sound,
             (ts_ms - LAG(ts_ms) OVER (PARTITION BY session_id ORDER BY ts_ms)) / 1000.0 AS dt
      FROM readings)
GROUP BY session_id;

-- name: detector_agreement
-- title: Edge AI vs laptop Isolation Forest (live-scored records)
SELECT COALESCE(edge_flag, -1) AS edge_flag, COALESCE(ml_flag, -1) AS ml_flag, COUNT(*) AS readings
FROM readings GROUP BY 1, 2 ORDER BY 1, 2;

-- name: electrical_by_resistance
-- title: Virtual electrical profile by potentiometer setting (software-emulated)
SELECT CAST(ROUND(pot_resistance_ohm / 1000.0) * 1000 AS INT) AS pot_ohm_bucket,
       COUNT(*) AS readings, ROUND(AVG(current_mA), 3) AS avg_current_mA, ROUND(AVG(power_mW), 3) AS avg_power_mW,
       SUM(fault_injected) AS fault_rows
FROM readings WHERE electrical_source = 'backend_virtual' AND load_state = 1
GROUP BY pot_ohm_bucket ORDER BY pot_ohm_bucket;

-- name: integrity_coverage
-- title: Blockchain coverage of the dataset
SELECT COUNT(*) AS records,
       SUM(CASE WHEN b.batch_id IS NOT NULL THEN 1 ELSE 0 END) AS in_sealed_batches,
       SUM(CASE WHEN b.anchored = 1 THEN 1 ELSE 0 END) AS anchored_on_chain,
       COUNT(DISTINCT b.batch_id) AS batches
FROM readings r LEFT JOIN batch_records br ON br.record_id = r.record_id
LEFT JOIN batches b ON b.batch_id = br.batch_id;
