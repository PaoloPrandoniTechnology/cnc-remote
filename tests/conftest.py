import pytest

from cnc_remote import __main__ as cli
from cnc_remote import virtual_port as vp


@pytest.fixture(autouse=True)
def no_real_system_changes(monkeypatch):
    """Tests must never raise a UAC prompt, touch the firewall/drivers or open windows."""
    def refuse(*a, **k):
        raise AssertionError("test tried to run something as administrator")
    monkeypatch.setattr(vp, "_run_elevated", refuse)
    monkeypatch.setattr(cli, "firewall_open", lambda port: None)
    monkeypatch.setattr(cli, "show_qr", lambda url, text: None)
