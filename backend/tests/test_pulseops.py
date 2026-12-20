import pytest


def _auth_header(client, email: str, password: str) -> dict[str, str]:
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_health_and_prometheus_metrics(client):
    r_health = client.get("/health")
    assert r_health.status_code == 200
    assert r_health.json()["status"] == "healthy"

    r_prom = client.get("/metrics")
    assert r_prom.status_code == 200
    assert "pulseops_" in r_prom.text


def test_auth_register_login_and_me(client):
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": "new.sre@pulseops.io",
            "full_name": "New SRE",
            "password": "StrongPassword!123",
            "job_title": "SRE",
        },
    )
    assert reg.status_code == 201
    token = reg.json()["access_token"]

    dup = client.post(
        "/api/v1/auth/register",
        json={
            "email": "new.sre@pulseops.io",
            "full_name": "New SRE",
            "password": "StrongPassword!123",
        },
    )
    assert dup.status_code == 409

    bad_login = client.post(
        "/api/v1/auth/login",
        json={"email": "new.sre@pulseops.io", "password": "wrong"},
    )
    assert bad_login.status_code == 401

    me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["email"] == "new.sre@pulseops.io"


def test_rbac_enforcement(client):
    viewer_headers = _auth_header(client, "viewer@pulseops.io", "PulseOpsView!2026")
    eng_headers = _auth_header(client, "engineer@pulseops.io", "PulseOpsEng!2026")

    # Viewer cannot start simulation or create incident
    r_sim = client.post(
        "/api/v1/simulations/start",
        headers=viewer_headers,
        json={"scenario": "payment_service_failure", "intensity": 6, "duration_seconds": 60},
    )
    assert r_sim.status_code == 403

    r_inc = client.post(
        "/api/v1/incidents",
        headers=viewer_headers,
        json={"title": "Test", "description": "Test desc", "severity": "low"},
    )
    assert r_inc.status_code == 403

    # Engineer cannot change user roles (admin only)
    users = client.get("/api/v1/users", headers=eng_headers).json()
    r_role = client.patch(
        f"/api/v1/users/{users[0]['id']}/role",
        headers=eng_headers,
        json={"role": "admin"},
    )
    assert r_role.status_code == 403


def test_services_and_dependencies_seeded(client):
    headers = _auth_header(client, "engineer@pulseops.io", "PulseOpsEng!2026")
    services = client.get("/api/v1/services", headers=headers).json()
    assert len(services) == 5
    slugs = {s["slug"] for s in services}
    assert {"user-service", "order-service", "payment-service", "inventory-service", "postgresql"} == slugs

    deps = client.get("/api/v1/dependencies", headers=headers).json()
    assert len(deps) == 5


def test_ml_benchmark_evaluation(client):
    headers = _auth_header(client, "engineer@pulseops.io", "PulseOpsEng!2026")
    bench = client.get("/api/v1/detection/benchmark", headers=headers)
    assert bench.status_code == 200
    data = bench.json()
    assert data["precision"] >= 0.7
    assert data["recall"] >= 0.8


def test_end_to_end_simulation_incident_rca_assistant_and_report(client):
    eng_headers = _auth_header(client, "engineer@pulseops.io", "PulseOpsEng!2026")

    # 1. Start Payment Service Failure simulation
    sim_resp = client.post(
        "/api/v1/simulations/start",
        headers=eng_headers,
        json={"scenario": "payment_service_failure", "intensity": 8, "duration_seconds": 90},
    )
    assert sim_resp.status_code == 201, sim_resp.text
    sim_id = sim_resp.json()["id"]

    # 2. Verify anomalies were detected
    anomalies = client.get("/api/v1/anomalies", headers=eng_headers).json()
    assert len(anomalies) > 0

    # 3. Verify correlated incident was created
    incidents_page = client.get("/api/v1/incidents", headers=eng_headers).json()
    assert incidents_page["total"] >= 1
    inc_id = incidents_page["items"][0]["id"]

    # 4. Run Root Cause Analysis
    rca = client.get(f"/api/v1/incidents/{inc_id}/analysis", headers=eng_headers)
    assert rca.status_code == 200
    rca_data = rca.json()
    assert len(rca_data["candidates"]) >= 1
    assert rca_data["candidates"][0]["confidence_score"] > 0

    # 5. Assign incident to engineer & add comment
    me = client.get("/api/v1/auth/me", headers=eng_headers).json()
    assign_resp = client.post(
        f"/api/v1/incidents/{inc_id}/assign",
        headers=eng_headers,
        json={"assignee_id": me["id"], "notes": "Investigating payment failures"},
    )
    assert assign_resp.status_code == 200
    assert assign_resp.json()["assigned_to_id"] == me["id"]

    comment_resp = client.post(
        f"/api/v1/incidents/{inc_id}/comments",
        headers=eng_headers,
        json={"body": "Confirmed 5xx spike on Payment Service.", "is_internal": False},
    )
    assert comment_resp.status_code == 201

    # 6. Query AI Investigation Assistant (deterministic fallback)
    ai_resp = client.post(
        "/api/v1/assistant/query",
        headers=eng_headers,
        json={"question": "What caused the payment service incident?", "incident_id": inc_id},
    )
    assert ai_resp.status_code == 200
    ai_data = ai_resp.json()
    assert ai_data["mode"] == "deterministic_fallback"
    assert len(ai_data["observed_facts"]) >= 1
    assert len(ai_data["references"]) >= 1

    # 7. Stop simulation & resolve incident
    stop_resp = client.post(f"/api/v1/simulations/{sim_id}/stop", headers=eng_headers)
    assert stop_resp.status_code == 200
    assert stop_resp.json()["status"] == "stopped"

    resolve_resp = client.patch(
        f"/api/v1/incidents/{inc_id}",
        headers=eng_headers,
        json={"status": "resolved", "resolution_notes": "Simulation stopped and service recovered."},
    )
    assert resolve_resp.status_code == 200
    assert resolve_resp.json()["status"] == "resolved"
    assert resolve_resp.json()["time_to_resolve_seconds"] is not None

    # 8. Check reports & CSV export
    rep = client.get("/api/v1/reports/summary", headers=eng_headers)
    assert rep.status_code == 200
    assert rep.json()["resolved_incidents"] >= 1

    csv_resp = client.get("/api/v1/reports/export", headers=eng_headers)
    assert csv_resp.status_code == 200
    assert "text/csv" in csv_resp.headers["content-type"]
    assert "ID,Title,Severity,Status" in csv_resp.text


def test_auth_login_and_register_rate_limits(client):
    # Use isolated X-Forwarded-For IPs so other tests are unaffected
    login_ip = {"X-Forwarded-For": "198.51.100.10"}
    for _ in range(20):
        resp = client.post(
            "/api/v1/auth/login",
            headers=login_ip,
            json={"email": "engineer@pulseops.io", "password": "wrong-password"},
        )
        assert resp.status_code == 401

    limited_login = client.post(
        "/api/v1/auth/login",
        headers=login_ip,
        json={"email": "engineer@pulseops.io", "password": "wrong-password"},
    )
    assert limited_login.status_code == 429
    assert "Rate limit exceeded" in limited_login.json()["detail"]
    assert limited_login.headers.get("retry-after") == "60"

    register_ip = {"X-Forwarded-For": "198.51.100.11"}
    for i in range(10):
        resp = client.post(
            "/api/v1/auth/register",
            headers=register_ip,
            json={
                "email": f"ratelimit_{i}@pulseops.io",
                "full_name": "Rate Limit User",
                "password": "StrongPassword!123",
            },
        )
        assert resp.status_code == 201

    limited_reg = client.post(
        "/api/v1/auth/register",
        headers=register_ip,
        json={
            "email": "ratelimit_over@pulseops.io",
            "full_name": "Rate Limit User",
            "password": "StrongPassword!123",
        },
    )
    assert limited_reg.status_code == 429
    assert "Rate limit exceeded" in limited_reg.json()["detail"]


def test_production_config_rejects_insecure_defaults():
    import pytest
    from app.core.config import Settings

    with pytest.raises(ValueError, match="SECRET_KEY"):
        Settings(
            APP_ENV="production",
            SECRET_KEY="replace-with-a-secure-random-value",
            DATABASE_URL="postgresql+psycopg://produser:StrongProdPass99@db:5432/pulseops",
            DEBUG=False,
        )

    with pytest.raises(ValueError, match="DATABASE_URL"):
        Settings(
            APP_ENV="production",
            SECRET_KEY="a" * 40 + "9f8e7d6c5b4a",
            DATABASE_URL="postgresql+psycopg://pulseops:CHANGE_ME@db:5432/pulseops",
            DEBUG=False,
        )

    with pytest.raises(ValueError, match="DEBUG"):
        Settings(
            APP_ENV="production",
            SECRET_KEY="x9K#mP2$vL8qR4wZ7nB5cT1yF6jH3dG0",
            DATABASE_URL="postgresql+psycopg://produser:StrongProdPass99@db:5432/pulseops",
            DEBUG=True,
        )

    valid_prod = Settings(
        APP_ENV="production",
        SECRET_KEY="x9K#mP2$vL8qR4wZ7nB5cT1yF6jH3dG0",
        DATABASE_URL="postgresql+psycopg://produser:StrongProdPass99@db:5432/pulseops",
        TELEMETRY_API_KEY="t9V4kP8mR2wX7zQ5nL3cB6yF1jH9dG4sA2vN8pM",
        DEBUG=False,
    )
    assert valid_prod.APP_ENV == "production"

    # Confirm demo seeding is skipped when APP_ENV=production
    from unittest.mock import patch
    from app.database.seed import seed_demo_data
    from app.database.session import SessionLocal

    with patch("app.database.seed.get_settings", return_value=valid_prod):
        with SessionLocal() as db:
            res = seed_demo_data(db)
            assert res["users"] == 0


def test_telemetry_api_key_authentication(client):
    metric_payload = {
        "service_slug": "payment-service",
        "request_count": 50,
        "success_rate": 100.0,
        "error_4xx_count": 0,
        "error_5xx_count": 0,
        "error_rate_pct": 0.0,
        "avg_response_time_ms": 42.0,
        "p50_latency_ms": 38.0,
        "p95_latency_ms": 70.0,
        "p99_latency_ms": 95.0,
        "cpu_usage_pct": 25.0,
        "memory_usage_pct": 40.0,
        "db_response_time_ms": 12.0,
        "availability_pct": 100.0,
    }
    log_payload = {
        "service_slug": "payment-service",
        "level": "INFO",
        "message": "Telemetry auth check",
        "status_code": 200,
    }

    # Missing key -> 401
    assert client.post("/api/v1/telemetry/metrics", json=metric_payload).status_code == 401
    assert client.post("/api/v1/telemetry/logs", json=log_payload).status_code == 401

    # Invalid key -> 401
    bad_headers = {"X-Telemetry-Key": "wrong-telemetry-key"}
    assert (
        client.post("/api/v1/telemetry/metrics", json=metric_payload, headers=bad_headers).status_code
        == 401
    )
    assert (
        client.post("/api/v1/telemetry/logs", json=log_payload, headers=bad_headers).status_code
        == 401
    )

    # Valid key -> 201
    good_headers = {"X-Telemetry-Key": "test-telemetry-key-for-pytest-only-32chars"}
    assert (
        client.post("/api/v1/telemetry/metrics", json=metric_payload, headers=good_headers).status_code
        == 201
    )
    assert (
        client.post("/api/v1/telemetry/logs", json=log_payload, headers=good_headers).status_code
        == 201
    )


def test_websocket_ticket_authentication(client):
    import threading
    import time
    from concurrent.futures import ThreadPoolExecutor
    from unittest.mock import patch
    from starlette.websockets import WebSocketDisconnect
    from app.core import ws_tickets

    class AtomicFakeRedis:
        def __init__(self):
            self._store: dict[str, tuple[str, float]] = {}
            self._lock = threading.Lock()

        def set(self, key: str, value: str, ex: int = 45):
            with self._lock:
                self._store[key] = (value, time.monotonic() + ex)

        def eval(self, _script: str, _numkeys: int, key: str):
            with self._lock:
                item = self._store.pop(key, None)
                if not item:
                    return None
                val, expires_at = item
                if time.monotonic() > expires_at:
                    return None
                return val

        def expire_now(self, key: str):
            with self._lock:
                if key in self._store:
                    val, _ = self._store[key]
                    self._store[key] = (val, time.monotonic() - 1.0)

    fake_redis = AtomicFakeRedis()

    with patch.object(ws_tickets, "get_redis_client", return_value=fake_redis):
        # Unauthenticated ticket request -> 401
        assert client.post("/api/v1/auth/ws-ticket").status_code == 401

        # Missing ticket -> WS 1008
        with pytest.raises(WebSocketDisconnect) as exc_info:
            with client.websocket_connect("/ws"):
                pass
        assert exc_info.value.code == 1008

        # Invalid ticket -> WS 1008
        with pytest.raises(WebSocketDisconnect) as exc_info:
            with client.websocket_connect("/ws?ticket=invalid-nonexistent-ticket"):
                pass
        assert exc_info.value.code == 1008

        # Valid authenticated ticket -> accepted, then single-use reuse -> rejected
        headers = _auth_header(client, "engineer@pulseops.io", "PulseOpsEng!2026")
        ticket_resp = client.post("/api/v1/auth/ws-ticket", headers=headers)
        assert ticket_resp.status_code == 200
        ticket = ticket_resp.json()["ticket"]
        assert ticket_resp.json()["expires_in"] == 45

        with client.websocket_connect(f"/ws?ticket={ticket}") as ws:
            assert ws is not None

        # Reused ticket -> WS 1008
        with pytest.raises(WebSocketDisconnect) as exc_info:
            with client.websocket_connect(f"/ws?ticket={ticket}"):
                pass
        assert exc_info.value.code == 1008

        # Expired ticket -> WS 1008
        exp_ticket = client.post("/api/v1/auth/ws-ticket", headers=headers).json()["ticket"]
        fake_redis.expire_now(f"{ws_tickets.WS_TICKET_PREFIX}{exp_ticket}")
        with pytest.raises(WebSocketDisconnect) as exc_info:
            with client.websocket_connect(f"/ws?ticket={exp_ticket}"):
                pass
        assert exc_info.value.code == 1008

        # Concurrent double-consume -> only one succeeds
        conc_ticket = client.post("/api/v1/auth/ws-ticket", headers=headers).json()["ticket"]
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(ws_tickets.consume_ws_ticket, [conc_ticket, conc_ticket]))
        assert sum(1 for r in results if r is not None) == 1
