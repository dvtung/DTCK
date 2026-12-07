"""Unit tests for Phase 2 UI/UX & Design System refactoring."""

from __future__ import annotations

from pathlib import Path

import pytest

from apps.dashboard import components, theme

REPO_ROOT = Path(__file__).resolve().parents[2]


class TestDesignSystemPolish:
    """Verify typography scale, normalized font weights, and new pill grid."""

    def test_font_weights_normalized_and_no_sub_12px_custom_tokens(self) -> None:
        css = theme.GLOBAL_CSS
        assert "font-weight: 550" not in css
        assert "font-weight: 650" not in css
        assert "clamp(" in css
        for small_rem in (".62rem", ".66rem", ".68rem", ".71rem", ".72rem"):
            assert small_rem not in css

    def test_kpi_pill_row_escapes_and_applies_tones(self) -> None:
        html = theme.kpi_pill_row(
            (
                ("Tích cực", "12", "up"),
                ("<script>x</script>", "3", "down"),
            )
        )
        assert 'class="dtck-pillgrid"' in html
        assert "dtck-pill--up" in html
        assert "dtck-pill--down" in html
        assert "<script>" not in html
        assert "&lt;script&gt;x&lt;/script&gt;" in html

    def test_signal_text_and_tone_are_emoji_free(self) -> None:
        assert components.signal_text("POSITIVE") == "Tích cực"
        assert components.signal_text("NEUTRAL") == "Trung tính"
        assert components.signal_text("NEGATIVE") == "Tiêu cực"
        assert components.signal_tone("POSITIVE") == "up"
        assert components.signal_tone("NEUTRAL") == "warn"
        assert components.signal_tone("NEGATIVE") == "down"


    def test_responsive_and_light_surface_overrides(self) -> None:
        css = theme.GLOBAL_CSS
        assert '[data-testid="stHeadingWithActionElements"]' in css
        assert '[data-testid="stAlertContainer"]' in css
        assert '[data-testid="stExpander"] summary' in css
        assert '[data-testid="stDateInput"]' in css

        st_cfg = (REPO_ROOT / ".streamlit" / "config.toml").read_text(encoding="utf-8")
        assert 'base = "light"' in st_cfg
        assert 'backgroundColor = "#f4f6f9"' in st_cfg
        assert 'textColor = "#0f172a"' in st_cfg


class TestDashboardPhase2Flows:
    """Verify tabs, pill cards, deep-linking, and emoji removal in app.py."""

    @staticmethod
    def _make_app(monkeypatch: pytest.MonkeyPatch):  # type: ignore[no-untyped-def]
        streamlit_testing = pytest.importorskip("streamlit.testing.v1")
        monkeypatch.setenv("API_HOST", "http://127.0.0.1:9")
        app_file = str(REPO_ROOT / "apps" / "dashboard" / "app.py")
        at = streamlit_testing.AppTest.from_file(app_file, default_timeout=30)
        at.session_state["auth_token"] = "tok"
        at.session_state["auth_email"] = "admin@dtck.local"
        at.session_state["auth_role"] = "ADMIN"
        return at

    def test_stock_detail_renders_four_tabs(self, monkeypatch: pytest.MonkeyPatch) -> None:
        at = self._make_app(monkeypatch)
        at.run()
        at.sidebar.radio[0].set_value("Chi tiết mã").run()
        assert not at.exception
        tab_labels = [t.label for t in at.tabs]
        assert tab_labels == [
            "Biểu đồ & Tổng quan",
            "Định lượng & ML",
            "Luận giải AI & Bằng chứng",
            "Kỹ thuật & Định giá",
        ]

    def test_rankings_renders_pill_grid_and_jump_control(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        at = self._make_app(monkeypatch)
        at.run()
        at.sidebar.radio[0].set_value("Xếp hạng").run()
        assert not at.exception
        md_dump = "\n".join(str(m.value) for m in at.markdown)
        assert "dtck-pillgrid" in md_dump
        assert any(s.key == "rank_jump_sym" for s in at.selectbox)

    def test_deep_link_query_params_selects_page_and_symbol(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        at = self._make_app(monkeypatch)
        at.query_params["page"] = "Chi tiết mã"
        at.query_params["symbol"] = "VCB"
        at.run()
        assert not at.exception
        assert at.sidebar.radio[0].value == "Chi tiết mã"
        assert at.session_state["detail_symbol"] == "VCB"
