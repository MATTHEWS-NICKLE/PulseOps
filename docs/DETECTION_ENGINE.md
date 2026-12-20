# Detection, Correlation & Root Cause Engine

## 1. Anomaly Detection (`backend/app/detection/engine.py`)
- **Threshold Detector:** Evaluates `p95_latency_ms`, `error_rate_pct`, `cpu_usage_pct`, `memory_usage_pct`, and `availability_pct` against per-service thresholds.
- **Statistical Detector:** Computes a rolling baseline mean and standard deviation over recent historical snapshots (requires >= 6 samples) and flags deviations where `z_score >= 2.8`.
- **ML Detector (`IsolationForest`):** Trains on 5 multivariate features (`p95_latency_ms`, `error_rate_pct`, `request_count`, `cpu_usage_pct`, `memory_usage_pct`) when >= 12 clean historical samples are available, producing a normalized `[0, 1]` anomaly score and feature baseline evidence.

## 2. Incident Correlation (`backend/app/correlation/engine.py`)
- Groups unassigned firing alerts within `CORRELATION_WINDOW_SECONDS` (default 300s) using connected components over the `service_dependencies` graph.
- Merges new alerts into existing active incidents when affected services overlap, preventing alert storms.

## 3. Root Cause Analysis (`backend/app/root_cause/engine.py`)
Ranks candidate services deterministically using four weighted evidence signals:
1. **Temporal Precedence (30%):** Which service exhibited the earliest anomaly?
2. **Dependency Centrality (25%):** How many affected services depend on the candidate?
3. **Telemetry Severity (25%):** Magnitude of error rate, P95 latency, and DB query latency spikes.
4. **Log Corroboration (20%):** Volume of `ERROR` logs recorded in the incident window.
