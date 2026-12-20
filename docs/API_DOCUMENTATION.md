# PulseOps API Documentation

Interactive OpenAPI/Swagger documentation is served at `http://localhost:8000/docs`.

## Key Endpoints (`/api/v1`)

### Authentication
- `POST /auth/register` — Register a new engineer account
- `POST /auth/login` — Authenticate and receive JWT Bearer token
- `GET /auth/me` & `PATCH /auth/me` — Read/update current user profile
- `POST /auth/ws-ticket` — Issue a short-lived (45s), single-use Redis-backed WebSocket ticket for `/ws?ticket=...`
- `GET /auth/preferences` & `PATCH /auth/preferences` — Notification preferences

### Services & Telemetry
- `GET /services`, `GET /services/{service_id}`
- `PATCH /services/{service_id}/thresholds` (Admin/Engineer)
- `GET /services/{service_id}/metrics`, `GET /services/{service_id}/logs`, `GET /services/{service_id}/dependencies`
- `POST /telemetry/metrics`, `POST /telemetry/logs` — Requires `X-Telemetry-Key` header matching `TELEMETRY_API_KEY`
- `GET /metrics`, `GET /metrics/summary`, `GET /logs`

### Detection, Incidents & Root Cause
- `GET /anomalies`, `GET /alerts`, `POST /detection/run`, `GET /detection/benchmark`
- `GET /incidents`, `POST /incidents`, `GET /incidents/{id}`, `PATCH /incidents/{id}`
- `POST /incidents/{id}/assign`, `POST /incidents/{id}/comments`
- `GET /incidents/{id}/analysis`

### Simulations, Assistant & Reports
- `GET /simulations`, `POST /simulations/start`, `POST /simulations/{id}/stop`
- `POST /assistant/query`
- `GET /reports/summary`, `GET /reports/incidents`, `GET /reports/export` (CSV)
