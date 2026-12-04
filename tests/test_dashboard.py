from app.dashboard import DASHBOARD_HTML


def test_transit_dashboard_renders_configured_leave_reminder():
    assert '"Dobry moment na wyjście"' in DASHBOARD_HTML
    assert '"Autobus ucieka"' in DASHBOARD_HTML
    assert '"Depends on luck"' in DASHBOARD_HTML
    assert "transit-leave-hint--luck" in DASHBOARD_HTML
    assert "leave_early_minutes" in DASHBOARD_HTML
    assert "leave_reminder_window_minutes" in DASHBOARD_HTML
    assert "leave_reminder_cutoff_minutes" in DASHBOARD_HTML
    assert "leave_luck_window_minutes" in DASHBOARD_HTML
