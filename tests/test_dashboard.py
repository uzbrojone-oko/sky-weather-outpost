from app.dashboard import DASHBOARD_HTML


def test_transit_dashboard_renders_configured_leave_reminder():
    assert '"Dobry moment na wyjście"' in DASHBOARD_HTML
    assert "leave_early_minutes" in DASHBOARD_HTML
