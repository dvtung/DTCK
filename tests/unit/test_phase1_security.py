"""Unit tests for Phase 1 Internet-facing security hardening."""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parents[2]


class TestDashboardSecurityHardening:
    """Verify SSRF removal, credential scrubbing, and role-gated navigation."""

    def test_no_api_host_input_and_no_hardcoded_credentials(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        streamlit_testing = pytest.importorskip("streamlit.testing.v1")
        monkeypatch.setenv("API_HOST", "http://127.0.0.1:9")
        app_file = str(REPO_ROOT / "apps" / "dashboard" / "app.py")
        at = streamlit_testing.AppTest.from_file(app_file, default_timeout=30)
        at.run()
        assert not at.exception

        form_inputs = {f.label: f.value for f in at.text_input}
        assert "API host" not in form_inputs
        assert form_inputs.get("Email") == ""
        assert form_inputs.get("Mật khẩu") == ""
        assert len(at.sidebar.radio) == 0

    def test_public_mode_hides_ops_pages_for_non_admin(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        streamlit_testing = pytest.importorskip("streamlit.testing.v1")
        monkeypatch.setenv("API_HOST", "http://127.0.0.1:9")
        monkeypatch.setenv("DTCK_PUBLIC_MODE", "true")
        app_file = str(REPO_ROOT / "apps" / "dashboard" / "app.py")
        at = streamlit_testing.AppTest.from_file(app_file, default_timeout=30)
        at.session_state["auth_token"] = "tok"
        at.session_state["auth_email"] = "viewer@dtck.local"
        at.session_state["auth_role"] = "VIEWER"
        at.run()
        assert not at.exception

        options = list(at.sidebar.radio[0].options)
        for ops_page in ("Quản lý Email", "Sức khỏe hệ thống", "Lịch sử Worker"):
            assert ops_page not in options

    def test_public_mode_shows_ops_pages_for_admin(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        streamlit_testing = pytest.importorskip("streamlit.testing.v1")
        monkeypatch.setenv("API_HOST", "http://127.0.0.1:9")
        monkeypatch.setenv("DTCK_PUBLIC_MODE", "true")
        app_file = str(REPO_ROOT / "apps" / "dashboard" / "app.py")
        at = streamlit_testing.AppTest.from_file(app_file, default_timeout=30)
        at.session_state["auth_token"] = "tok"
        at.session_state["auth_email"] = "admin@dtck.local"
        at.session_state["auth_role"] = "ADMIN"
        at.run()
        assert not at.exception

        options = list(at.sidebar.radio[0].options)
        for ops_page in ("Quản lý Email", "Sức khỏe hệ thống", "Lịch sử Worker"):
            assert ops_page in options


class TestApiSecurityHardening:
    """Verify security headers, rate limiting, production fail-closed, and notification auth."""

    def test_security_headers_present_on_responses(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        from apps.api.config import settings
        from apps.api.main import app

        monkeypatch.setattr(settings, "environment", "production")
        client = TestClient(app)
        resp = client.get("/healthz")
        assert resp.status_code == 200
        assert resp.headers["x-content-type-options"] == "nosniff"
        assert resp.headers["x-frame-options"] == "DENY"
        assert resp.headers["referrer-policy"] == "strict-origin-when-cross-origin"
        assert "frame-ancestors 'none'" in resp.headers["content-security-policy"]
        assert "max-age=31536000" in resp.headers["strict-transport-security"]

    def test_rate_limit_blocks_excess_login_attempts(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        from apps.api.config import settings
        from apps.api.main import app

        monkeypatch.setattr(settings, "rate_limit_login_per_minute", 2)
        # Reset middleware bucket if present
        mw = app.middleware_stack
        while mw is not None:
            if hasattr(mw, "reset"):
                mw.reset()
            mw = getattr(mw, "app", None)

        client = TestClient(app)
        payload = {"email": "wrong@example.com", "password": "bad"}
        assert client.post("/api/v1/auth/login", json=payload).status_code == 401
        assert client.post("/api/v1/auth/login", json=payload).status_code == 401
        blocked = client.post("/api/v1/auth/login", json=payload)
        assert blocked.status_code == 429
        assert blocked.headers["retry-after"] == "60"

    def test_notifications_get_requires_auth_when_api_key_set(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        from apps.api.config import settings
        from apps.api.main import app

        monkeypatch.setattr(settings, "api_auth_key", "super-secret-key")
        monkeypatch.setattr(settings, "market_data_source", "memory")
        client = TestClient(app)
        assert client.get("/api/v1/notifications/recipients").status_code == 401
        assert client.get("/api/v1/notifications/smtp").status_code == 401
        assert client.get("/api/v1/notifications/logs").status_code == 401
        # Preview HTML contains no PII/SMTP secrets and must stay reachable
        assert client.get("/api/v1/notifications/preview-html").status_code == 200

    def test_production_startup_fails_closed_without_secrets(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        from apps.api.config import settings
        from apps.api.main import validate_production_security

        monkeypatch.setattr(settings, "environment", "production")
        monkeypatch.setattr(settings, "api_auth_key", "")
        monkeypatch.setattr(settings, "auth_jwt_secret", "")
        with pytest.raises(RuntimeError, match="Production startup blocked"):
            validate_production_security()

        monkeypatch.setattr(settings, "auth_jwt_secret", "a-strong-jwt-secret")
        validate_production_security()


class TestDeploymentHardeningFiles:
    """Verify Streamlit config, Dockerfile, and Docker Compose bind addresses."""

    def test_streamlit_config_enables_xsrf_and_hides_errors(self) -> None:
        cfg = (REPO_ROOT / ".streamlit" / "config.toml").read_text(encoding="utf-8")
        assert "enableXsrfProtection = true" in cfg
        assert "enableCORS = true" in cfg
        assert "showErrorDetails = false" in cfg

    def test_docker_compose_binds_internal_services_to_localhost(self) -> None:
        compose = (REPO_ROOT / "docker-compose.yml").read_text(encoding="utf-8")
        assert '"127.0.0.1:${POSTGRES_PORT:-5432}:5432"' in compose
        assert '"127.0.0.1:6333:6333"' in compose
        assert '"127.0.0.1:${API_PORT:-8000}:8000"' in compose

    def test_nginx_reverse_proxy_template_exists(self) -> None:
        nginx = (REPO_ROOT / "deploy" / "nginx.conf").read_text(encoding="utf-8")
        assert "location /_stcore/stream" in nginx
        assert "Strict-Transport-Security" in nginx
        assert "$dtck_ws_origin_ok" in nginx
