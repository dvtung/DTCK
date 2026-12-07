"""Unit tests for Phase 3 commercial features, watchlist, export, and responsive CSS."""

from __future__ import annotations

from pathlib import Path

import pytest

from apps.dashboard import theme

REPO_ROOT = Path(__file__).resolve().parents[2]


class TestCommercialDesignTokens:
    """Verify value_banner builder and container-aware responsive CSS."""

    def test_value_banner_escapes_html_and_renders_pillars(self) -> None:
        html = theme.value_banner(
            "Title <script>alert(1)</script>",
            (("bars", "Pillar 1", "Desc & details"),),
        )
        assert 'class="dtck-banner"' in html
        assert 'class="dtck-pillar"' in html
        assert "<script>" not in html
        assert "&lt;script&gt;" in html
        assert "Desc &amp; details" in html
        assert "<svg" in html

    def test_responsive_container_queries_and_dvh_present(self) -> None:
        css = theme.GLOBAL_CSS
        assert "container-type: inline-size" in css
        assert "55dvh" in css
        assert "font-size: 16px !important;" in css
        assert "min-height: 44px; touch-action: manipulation;" in css
        assert "overflow-x: hidden; max-width: 100dvw;" in css


class TestCommercialDashboardFlows:
    """Verify onboarding banner, watchlist toggle, and CSV export."""

    @staticmethod
    def _make_app(monkeypatch: pytest.MonkeyPatch, *, authenticated: bool = True):  # type: ignore[no-untyped-def]
        streamlit_testing = pytest.importorskip("streamlit.testing.v1")
        monkeypatch.setenv("API_HOST", "http://127.0.0.1:9")
        app_file = str(REPO_ROOT / "apps" / "dashboard" / "app.py")
        at = streamlit_testing.AppTest.from_file(app_file, default_timeout=30)
        if authenticated:
            at.session_state["auth_token"] = "tok"
            at.session_state["auth_email"] = "user@example.com"
            at.session_state["auth_role"] = "VIEWER"
        return at

    def test_guest_login_gate_shows_value_banner_and_logged_in_enters_home(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        at = self._make_app(monkeypatch, authenticated=False)
        at.run()
        assert not at.exception
        md_guest = "\n".join(str(m.value) for m in at.markdown)
        assert "dtck-banner" in md_guest
        assert len(at.sidebar.radio) == 0

        at_auth = self._make_app(monkeypatch, authenticated=True)
        at_auth.run()
        assert not at_auth.exception
        md_auth = "\n".join(str(m.value) for m in at_auth.markdown)
        assert '<div class="dtck-banner">' not in md_auth
        assert at_auth.sidebar.radio[0].value == "Tổng quan"

    def test_watchlist_toggle_on_stock_detail(self, monkeypatch: pytest.MonkeyPatch) -> None:
        at = self._make_app(monkeypatch)
        at.run()
        assert at.session_state["watchlist"] == ["FPT", "VCB", "HPG"]

        at.sidebar.radio[0].set_value("Chi tiết mã").run()
        assert not at.exception
        # FPT is in default watchlist -> button says "Bỏ theo dõi"
        wl_btn = [b for b in at.button if b.key == "wl_toggle_FPT"][0]
        assert wl_btn.label == "Bỏ theo dõi"
        wl_btn.click().run()
        assert not at.exception
        assert "FPT" not in at.session_state["watchlist"]

        # Click again -> adds FPT back
        wl_btn_add = [b for b in at.button if b.key == "wl_toggle_FPT"][0]
        assert wl_btn_add.label == "Thêm vào theo dõi"
        wl_btn_add.click().run()
        assert "FPT" in at.session_state["watchlist"]

    def test_rankings_exposes_csv_download_button(self, monkeypatch: pytest.MonkeyPatch) -> None:
        at = self._make_app(monkeypatch)
        at.run()
        at.sidebar.radio[0].set_value("Xếp hạng").run()
        assert not at.exception
        assert any(b.key == "dl_rankings_csv" for b in at.button) or any(
            getattr(d, "key", "") == "dl_rankings_csv"
            for d in getattr(at, "download_button", [])
        )
