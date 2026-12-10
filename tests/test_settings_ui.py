from cnc_remote import settings_ui as ui


def test_to_argv_pin_optional():
    s = dict(ui.DEFAULTS, port="COM3")
    assert ui.to_argv(s) == ["--port", "COM3", "--baud", "115200", "--http", "80", "--virtual", "COM20,COM21"]
    assert ui.to_argv(dict(s, pin="1234"))[-2:] == ["--pin", "1234"]


def test_save_load_roundtrip(tmp_path, monkeypatch):
    monkeypatch.setattr(ui, "FILE", tmp_path / "x" / "settings.json")
    assert ui.load() == ui.DEFAULTS
    ui.save(dict(ui.DEFAULTS, port="COM7"))
    assert ui.load()["port"] == "COM7"


def test_load_corrupt_file_uses_defaults(tmp_path, monkeypatch):
    f = tmp_path / "settings.json"
    f.write_text("{not json")
    monkeypatch.setattr(ui, "FILE", f)
    assert ui.load() == ui.DEFAULTS


def test_old_default_port_moves_to_80(tmp_path, monkeypatch):
    monkeypatch.setattr(ui, "FILE", tmp_path / "settings.json")
    ui.save(dict(ui.DEFAULTS, http="8080"))
    assert ui.load()["http"] == "80"
    ui.save(dict(ui.DEFAULTS, http="8123"))
    assert ui.load()["http"] == "8123"
