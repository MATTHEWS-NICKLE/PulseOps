# PulseOps Database Schema

PulseOps uses PostgreSQL 16 with SQLAlchemy 2.0 ORM models and Alembic migrations (`backend/alembic/versions/0001_initial_schema.py`). All primary keys are UUIDs, and time-series tables (`metrics`, `logs`, `anomaly_records`, `alerts`) are indexed on `(service_id, timestamp)`.

## Tables (17 Core Entities)

1. `users` — Accounts, bcrypt password hashes, roles (`admin`, `engineer`, `viewer`).
2. `teams` — On-call engineering teams.
3. `team_members` — Many-to-many user/team memberships.
4. `notification_preferences` — Per-user alert channel preferences.
5. `audit_logs` — Security and operational audit trail.
6. `services` — Monitored services, health status, and configurable SLA thresholds.
7. `service_dependencies` — Directed dependency graph edges (`http`, `sql`).
8. `metrics` — Time-series telemetry snapshots (P50/P95/P99 latency, error rate, CPU, memory, DB latency, availability).
9. `logs` — Structured service log events with trace IDs.
10. `anomaly_records` — Recorded threshold, statistical, and ML anomalies with evidence JSON.
11. `alerts` — Deduplicated firing/resolved alerts linked to anomalies and incidents.
12. `incidents` — Correlated incidents with lifecycle timestamps, TTA/TTR, and RCA summary.
13. `incident_events` — Immutable incident activity timeline.
14. `incident_assignments` — Responder assignment history.
15. `incident_comments` — Investigation notes and comments.
16. `simulations` — Failure simulation runs, intensity, and duration.
17. `simulation_events` — Simulation lifecycle and impact audit events.
