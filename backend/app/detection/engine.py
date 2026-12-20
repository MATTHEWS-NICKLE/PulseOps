from datetime import datetime, timedelta, timezone
from typing import Any
import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import Alert, AnomalyRecord, Metric, Service
from app.telemetry.prometheus_metrics import PULSEOPS_ANOMALIES_DETECTED

ML_FEATURES = [
    "p95_latency_ms",
    "error_rate_pct",
    "request_count",
    "cpu_usage_pct",
    "memory_usage_pct",
]


def _severity_from_ratio(ratio: float) -> str:
    if ratio >= 2.5:
        return "critical"
    if ratio >= 1.75:
        return "high"
    if ratio >= 1.2:
        return "medium"
    return "low"


def _create_alert_if_needed(
    db: Session,
    *,
    service: Service,
    anomaly: AnomalyRecord,
    title: str,
    message: str,
) -> Alert | None:
    fingerprint = f"{service.slug}:{anomaly.metric_name}:{anomaly.detector_type}"
    recent_cutoff = datetime.now(timezone.utc) - timedelta(minutes=10)
    existing = db.scalar(
        select(Alert).where(
            Alert.fingerprint == fingerprint,
            Alert.status == "firing",
            Alert.triggered_at >= recent_cutoff,
        )
    )
    if existing:
        return None

    alert = Alert(
        service_id=service.id,
        anomaly_id=anomaly.id,
        title=title,
        message=message,
        severity=anomaly.severity,
        status="firing",
        fingerprint=fingerprint,
        triggered_at=anomaly.detected_at,
    )
    db.add(alert)
    return alert


def run_threshold_detection(db: Session, service: Service, latest: Metric) -> list[AnomalyRecord]:
    anomalies: list[AnomalyRecord] = []
    checks = [
        ("p95_latency_ms", latest.p95_latency_ms, service.latency_threshold_ms, "P95 Latency"),
        ("error_rate_pct", latest.error_rate_pct, service.error_rate_threshold_pct, "Error Rate"),
        ("cpu_usage_pct", latest.cpu_usage_pct, service.cpu_threshold_pct, "CPU Usage"),
        ("memory_usage_pct", latest.memory_usage_pct, service.memory_threshold_pct, "Memory Usage"),
    ]
    for metric_name, observed, threshold, label in checks:
        if observed > threshold:
            ratio = observed / max(threshold, 1.0)
            sev = _severity_from_ratio(ratio)
            rec = AnomalyRecord(
                service_id=service.id,
                detector_type="threshold",
                metric_name=metric_name,
                observed_value=round(observed, 2),
                expected_value=round(threshold, 2),
                anomaly_score=round(min(1.0, (ratio - 1.0) / 2.0 + 0.4), 3),
                severity=sev,
                is_anomaly=True,
                evidence={
                    "rule": f"{metric_name} > {threshold}",
                    "ratio": round(ratio, 2),
                },
                detected_at=latest.recorded_at,
            )
            db.add(rec)
            db.flush()
            PULSEOPS_ANOMALIES_DETECTED.labels(detector_type="threshold", severity=sev).inc()
            _create_alert_if_needed(
                db,
                service=service,
                anomaly=rec,
                title=f"[{service.name}] {label} threshold exceeded",
                message=f"{label} reached {observed:.2f} (threshold: {threshold:.2f}).",
            )
            anomalies.append(rec)

    if latest.availability_pct < 99.0:
        sev = "critical" if latest.availability_pct < 90.0 else "high"
        rec = AnomalyRecord(
            service_id=service.id,
            detector_type="threshold",
            metric_name="availability_pct",
            observed_value=round(latest.availability_pct, 2),
            expected_value=99.9,
            anomaly_score=round(min(1.0, (100.0 - latest.availability_pct) / 20.0 + 0.5), 3),
            severity=sev,
            is_anomaly=True,
            evidence={"rule": "availability_pct < 99.0"},
            detected_at=latest.recorded_at,
        )
        db.add(rec)
        db.flush()
        PULSEOPS_ANOMALIES_DETECTED.labels(detector_type="threshold", severity=sev).inc()
        _create_alert_if_needed(
            db,
            service=service,
            anomaly=rec,
            title=f"[{service.name}] Availability drop detected",
            message=f"Availability dropped to {latest.availability_pct:.2f}%.",
        )
        anomalies.append(rec)

    return anomalies


def run_statistical_detection(
    db: Session, service: Service, latest: Metric, history: list[Metric]
) -> list[AnomalyRecord]:
    if len(history) < 6:
        return []

    anomalies: list[AnomalyRecord] = []
    for metric_name in ("p95_latency_ms", "error_rate_pct", "db_response_time_ms"):
        vals = [getattr(m, metric_name) for m in history if getattr(m, metric_name) is not None]
        if len(vals) < 6:
            continue
        mean = float(np.mean(vals))
        std = max(float(np.std(vals)), 2.5 if "latency" in metric_name or "db" in metric_name else 0.5)
        observed = float(getattr(latest, metric_name))
        z_score = (observed - mean) / std
        if z_score >= 2.8 and observed > (mean * 1.35 + 1.0):
            sev = "critical" if z_score >= 5.0 else ("high" if z_score >= 3.8 else "medium")
            rec = AnomalyRecord(
                service_id=service.id,
                detector_type="statistical",
                metric_name=metric_name,
                observed_value=round(observed, 2),
                expected_value=round(mean, 2),
                anomaly_score=round(min(1.0, z_score / 8.0), 3),
                severity=sev,
                is_anomaly=True,
                evidence={
                    "baseline_mean": round(mean, 2),
                    "baseline_std": round(std, 2),
                    "z_score": round(z_score, 2),
                    "sample_size": len(vals),
                },
                detected_at=latest.recorded_at,
            )
            db.add(rec)
            db.flush()
            PULSEOPS_ANOMALIES_DETECTED.labels(detector_type="statistical", severity=sev).inc()
            _create_alert_if_needed(
                db,
                service=service,
                anomaly=rec,
                title=f"[{service.name}] Statistical deviation on {metric_name}",
                message=f"Observed {observed:.2f} vs rolling baseline {mean:.2f} (z={z_score:.2f}).",
            )
            anomalies.append(rec)

    return anomalies


def run_ml_detection(
    db: Session, service: Service, latest: Metric, history: list[Metric]
) -> list[AnomalyRecord]:
    settings = get_settings()
    if len(history) < 12:
        return []

    rows = [
        {feat: getattr(m, feat) for feat in ML_FEATURES}
        for m in history
    ]
    df_hist = pd.DataFrame(rows).dropna()
    if len(df_hist) < 12:
        return []

    latest_row = pd.DataFrame([{feat: getattr(latest, feat) for feat in ML_FEATURES}])
    if latest_row.isna().any().any():
        return []

    model = IsolationForest(
        contamination=settings.ANOMALY_CONTAMINATION,
        n_estimators=100,
        random_state=42,
    )
    model.fit(df_hist[ML_FEATURES])
    prediction = int(model.predict(latest_row[ML_FEATURES])[0])  # -1 = anomaly, 1 = normal
    decision_val = float(model.decision_function(latest_row[ML_FEATURES])[0])
    # Convert decision_function (negative -> anomalous) to [0, 1] score
    normalized_score = round(float(np.clip(0.5 - decision_val, 0.0, 1.0)), 3)

    if prediction != -1:
        return []

    sev = "critical" if normalized_score >= 0.72 else ("high" if normalized_score >= 0.58 else "medium")
    baseline_means = {feat: round(float(df_hist[feat].mean()), 2) for feat in ML_FEATURES}
    observed_map = {feat: round(float(latest_row[feat].iloc[0]), 2) for feat in ML_FEATURES}

    rec = AnomalyRecord(
        service_id=service.id,
        detector_type="ml_isolation_forest",
        metric_name="multivariate_telemetry",
        observed_value=normalized_score,
        expected_value=0.25,
        anomaly_score=normalized_score,
        severity=sev,
        is_anomaly=True,
        evidence={
            "model": "IsolationForest",
            "training_samples": len(df_hist),
            "decision_function": round(decision_val, 4),
            "observed_features": observed_map,
            "baseline_means": baseline_means,
        },
        detected_at=latest.recorded_at,
    )
    db.add(rec)
    db.flush()
    PULSEOPS_ANOMALIES_DETECTED.labels(detector_type="ml_isolation_forest", severity=sev).inc()
    _create_alert_if_needed(
        db,
        service=service,
        anomaly=rec,
        title=f"[{service.name}] Multivariate ML anomaly detected",
        message=f"Isolation Forest flagged multivariate telemetry (score={normalized_score:.3f}).",
    )
    return [rec]


def run_detection_cycle(db: Session) -> dict[str, Any]:
    services = list(db.scalars(select(Service).where(Service.is_monitored.is_(True))))
    created: list[AnomalyRecord] = []
    for svc in services:
        metrics = list(
            db.scalars(
                select(Metric)
                .where(Metric.service_id == svc.id)
                .order_by(desc(Metric.recorded_at))
                .limit(50)
            )
        )
        if not metrics:
            continue
        latest = metrics[0]
        history = metrics[1:]
        created.extend(run_threshold_detection(db, svc, latest))
        created.extend(run_statistical_detection(db, svc, latest, history))
        created.extend(run_ml_detection(db, svc, latest, history))

    db.commit()
    return {
        "services_evaluated": len(services),
        "anomalies_created": len(created),
    }


def evaluate_isolation_forest_benchmark() -> dict[str, float]:
    """Evaluate IsolationForest on a deterministic synthetic labeled dataset."""
    rng = np.random.default_rng(42)
    normal = rng.normal(loc=[80.0, 0.5, 120.0, 30.0, 42.0], scale=[12.0, 0.3, 15.0, 5.0, 4.0], size=(120, 5))
    anomalous = rng.normal(loc=[650.0, 22.0, 210.0, 78.0, 75.0], scale=[80.0, 5.0, 30.0, 8.0, 6.0], size=(20, 5))
    X = np.vstack([normal, anomalous])
    y_true = np.array([1] * 120 + [-1] * 20)

    clf = IsolationForest(contamination=0.03, random_state=42)
    clf.fit(normal)
    y_pred = clf.predict(X)

    tp = int(np.sum((y_true == -1) & (y_pred == -1)))
    fp = int(np.sum((y_true == 1) & (y_pred == -1)))
    fn = int(np.sum((y_true == -1) & (y_pred == 1)))
    precision = tp / max(tp + fp, 1)
    recall = tp / max(tp + fn, 1)
    f1 = 2 * precision * recall / max(precision + recall, 1e-9)
    return {
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1_score": round(f1, 4),
        "true_positives": tp,
        "false_positives": fp,
        "false_negatives": fn,
    }
