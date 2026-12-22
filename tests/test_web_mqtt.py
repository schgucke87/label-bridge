"""Einstellungsmenü, Testdruck, Neudruck, Strom-Automatik und MQTT."""
import base64
import http.client
import json
import os
import socket
import threading
import time
import urllib.parse

import pytest
from PIL import Image

from labelbridge import core, layout, settings, testprint
from labelbridge.mqttbridge import Power
from tests.fixtures import a4_pdf

PDF = a4_pdf()


# ------------------------------------------------------------------ Hilfen
class FakePrinter:
    """TCP-9100-Empfänger, der sich ein- und ausschalten lässt (wie ein Zebra an einer Steckdose)."""

    def __init__(self):
        self.received: list[bytes] = []
        self.sock = None
        probe = socket.socket()
        probe.bind(("127.0.0.1", 0))
        self.port = probe.getsockname()[1]
        probe.close()

    def on(self):
        self.sock = socket.socket()
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sock.bind(("127.0.0.1", self.port))
        self.sock.listen(5)
        threading.Thread(target=self._serve, args=(self.sock,), daemon=True).start()

    def _serve(self, s):
        while True:
            try:
                c, _ = s.accept()
            except OSError:
                return
            data = b""
            while chunk := c.recv(65536):
                data += chunk
            c.close()
            if data:
                self.received.append(data)

    def off(self):
        if self.sock:
            self.sock.close()
            self.sock = None


class FakeBridge:
    def __init__(self):
        self.sent: list[tuple[str, str]] = []

    def publish(self, topic, payload, retain=False, absolute=False):
        self.sent.append((topic, payload))
        return True


def _base(tmp_path, **out):
    cfg = core.load_config(None, environ={})
    cfg["archive"]["dir"] = str(tmp_path / "jobs")
    cfg["server"]["mdns"] = False
    cfg["output"].update(out)
    return cfg


def _browser_form(cfg) -> dict:
    """So schickt ein Browser das Formular: Checkboxen nur wenn angehakt, Passwort leer."""
    form = {}
    for f in settings.FIELDS:
        v = cfg[f.section].get(f.key)
        if f.kind == "bool":
            if v:
                form[f.name] = "1"
        elif f.kind == "password":
            form[f.name] = ""
        else:
            form[f.name] = "" if v is None else str(v)
    return form


# ------------------------------------------------------------------ Einstellungen
def test_parse_form_validates_and_stores_only_changes():
    base = core.load_config(None, environ={})
    form = _browser_form(base)
    form.update({"label.offset_x_mm": "1,5", "output.darkness": "40", "label.dpi": "300"})
    cfg, overrides, errors = settings.parse_form(form, base, base)
    assert "output.darkness" in errors  # max. 30
    form["output.darkness"] = "25"
    cfg, overrides, errors = settings.parse_form(form, base, base)
    assert not errors
    assert cfg["label"]["offset_x_mm"] == 1.5 and cfg["label"]["dpi"] == 300
    assert overrides == {"label": {"offset_x_mm": 1.5, "dpi": 300}, "output": {"darkness": 25}}


def test_password_field_keeps_old_value():
    base = core.load_config(None, environ={"LB_MQTT_PASSWORD": "geheim"})
    cfg, overrides, _ = settings.parse_form(_browser_form(base), base, base)
    assert cfg["mqtt"]["password"] == "geheim" and "mqtt" not in overrides


def test_scale_percent_shrinks_content():
    img = Image.new("L", (400, 800), 0)
    full = layout.compose(img, 203, width_mm=103, height_mm=199, dpi=203, rotate="none", mode="fit")
    half = layout.compose(img, 203, width_mm=103, height_mm=199, dpi=203, rotate="none", mode="fit",
                          scale_percent=50)
    import numpy as np
    black = lambda im: int((np.asarray(im.convert("L")) == 0).sum())  # noqa: E731
    assert 0.2 < black(half) / black(full) < 0.3


def test_testprint_has_label_size():
    cfg = core.load_config(None, environ={})
    img = testprint.render(cfg)
    assert img.size == (round(103 / 25.4 * 203), round(199 / 25.4 * 203))


# ------------------------------------------------------------------ Strom
def test_power_waits_for_printer_and_turns_off(tmp_path):
    fake = FakePrinter()
    cfg = _base(tmp_path, host="127.0.0.1", port=fake.port)
    cfg["power"].update(enabled=True, on_topic="cmnd/zebra/POWER", boot_delay_s=1, wait_timeout_s=10,
                        off_after_min=0.01)  # 0,6 s
    bridge = FakeBridge()
    power = Power(lambda: cfg, bridge)
    threading.Timer(0.5, fake.on).start()  # Drucker „bootet“ erst nach 0,5 s
    t0 = time.time()
    power.ensure_on()
    assert time.time() - t0 >= 1.0  # Startzeit abgewartet
    assert ("cmnd/zebra/POWER", "ON") in bridge.sent and power.on
    t1 = time.time()
    power.ensure_on()  # schon an → keine Wartezeit
    assert time.time() - t1 < 0.5
    power.schedule_off()
    time.sleep(1.2)
    assert ("cmnd/zebra/POWER", "OFF") in bridge.sent and not power.on
    assert ("power/state", "OFF") in bridge.sent
    fake.off()


def test_power_timeout(tmp_path):
    cfg = _base(tmp_path, host="127.0.0.1", port=FakePrinter().port)
    cfg["power"].update(enabled=True, boot_delay_s=0, wait_timeout_s=1)
    with pytest.raises(RuntimeError, match="nicht erreichbar"):
        Power(lambda: cfg, FakeBridge()).ensure_on()


# ------------------------------------------------------------------ Weboberfläche
@pytest.fixture
def srv(tmp_path):
    from http.server import ThreadingHTTPServer

    from labelbridge import server as s
    fake = FakePrinter()
    fake.on()
    cfg = _base(tmp_path, host="127.0.0.1", port=fake.port)
    printer = s.Printer(cfg, tmp_path / "settings.json")
    s.Handler.printer = printer
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), s.Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield httpd.server_address[1], printer, fake, tmp_path
    httpd.shutdown()
    fake.off()


def _http(port, method, path, form=None, headers=None):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=20)
    body = urllib.parse.urlencode(form) if form is not None else None
    h = {"Content-Type": "application/x-www-form-urlencoded", **(headers or {})}
    c.request(method, path, body, h)
    r = c.getresponse()
    return r.status, dict(r.getheaders()), r.read()


def _wait_jobs(printer, n, timeout=20):
    end = time.time() + timeout
    while time.time() < end:
        done = [j for j in printer.jobs.values() if j.state in (8, 9)]
        if len(done) >= n:
            return done
        time.sleep(0.1)
    raise AssertionError("Jobs nicht fertig")


def _form(printer, **changes):
    return {**_browser_form(printer.cfg), **changes}


def _saved(tmp) -> dict:
    return json.loads((tmp / "settings.json").read_text())


def test_profile_save_preview_reset(srv):
    port, printer, _fake, tmp = srv
    st, _, body = _http(port, "GET", "/profiles/dhl")
    assert st == 200 and "Versatz X" in body.decode()

    # Vorschau: nichts speichern, Hinweis zeigen
    st, _, body = _http(port, "POST", "/profiles/dhl", _form(printer, **{"label.offset_x_mm": "2", "action": "preview"}))
    assert st == 200 and "noch nicht gespeichert" in body.decode()
    assert not (tmp / "settings.json").exists()

    # Pfeil: Versatz +0,5
    st, _, body = _http(port, "POST", "/profiles/dhl", _form(printer, nudge="x+0.5"))
    assert 'name="label.offset_x_mm" value="0.5"' in body.decode()

    # Ungültiger Wert → Fehler, nichts gespeichert
    st, _, body = _http(port, "POST", "/profiles/dhl", _form(printer, **{"output.darkness": "99", "action": "save"}))
    assert "Bitte die markierten Felder" in body.decode() and not (tmp / "settings.json").exists()

    # Speichern
    st, hdr, _ = _http(port, "POST", "/profiles/dhl", _form(printer, **{"label.offset_x_mm": "1.5",
                                                                         "label.scale_percent": "97",
                                                                         "action": "save"}))
    assert st == 303 and hdr["Location"] == "/profiles/dhl?m=saved"
    assert _saved(tmp)["profiles"][0] == {"id": "dhl", "overrides": {"label": {"offset_x_mm": 1.5,
                                                                                "scale_percent": 97.0}}}
    assert printer.cfg["label"]["offset_x_mm"] == 1.5
    assert "geändert" in _http(port, "GET", "/profiles/dhl")[2].decode()

    # Zurücksetzen
    st, hdr, _ = _http(port, "POST", "/profiles/dhl/reset", {})
    assert st == 303 and printer.cfg["label"]["offset_x_mm"] == 0.0
    assert _saved(tmp)["profiles"][0]["overrides"] == {}


def test_global_settings(srv):
    port, printer, _fake, tmp = srv
    st, _, body = _http(port, "GET", "/settings")
    assert st == 200 and "MQTT" in body.decode() and "Versatz X" not in body.decode()
    form = {**_browser_form(printer.cfg), "power.boot_delay_s": "17", "action": "save"}
    st, hdr, _ = _http(port, "POST", "/settings", form)
    assert hdr["Location"] == "/settings?m=saved" and _saved(tmp)["global"] == {"power": {"boot_delay_s": 17}}
    assert printer.pcfg("dhl")["power"]["boot_delay_s"] == 17
    _http(port, "POST", "/actions/reset", {})
    assert _saved(tmp)["global"] == {}


def test_testprint_reprint_and_status(srv):
    port, printer, fake, _tmp = srv
    j = printer._enqueue("Etikett", PDF)
    _wait_jobs(printer, 1)
    assert j.state == 9 and len(fake.received) == 1

    st, hdr, _ = _http(port, "POST", "/actions/test", {})
    assert st == 303
    st, hdr, _ = _http(port, "POST", f"/actions/reprint/{j.id}", {})
    assert hdr["Location"] == "/?m=reprint"
    _wait_jobs(printer, 3)
    assert len(fake.received) == 3 and all(d.startswith(b"^XA") for d in fake.received)

    status = json.loads(_http(port, "GET", "/api/status")[2])
    assert status["printer"]["reachable"] is True and status["mqtt"] == "aus"
    page = _http(port, "GET", "/")[2].decode()
    assert "Testdruck" in page and "Neu drucken" in page


def test_password_and_csrf(srv):
    port, printer, _fake, _tmp = srv
    printer.update_global({"web": {"password": "pw"}})
    assert _http(port, "GET", "/settings")[0] == 401
    auth = {"Authorization": "Basic " + base64.b64encode(b"admin:pw").decode()}
    assert _http(port, "GET", "/settings", headers=auth)[0] == 200
    assert _http(port, "GET", "/icon.png")[0] == 200  # Icon für Android ohne Login
    evil = {**auth, "Origin": "http://evil.example"}
    assert _http(port, "POST", "/actions/test", {}, headers=evil)[0] == 403


# ------------------------------------------------------------------ echter MQTT-Broker (optional)
MQTT_HOST = os.environ.get("MQTT_TEST_HOST", "127.0.0.1")


def _broker_up() -> bool:
    try:
        socket.create_connection((MQTT_HOST, 1883), timeout=0.5).close()
        return True
    except OSError:
        return False


@pytest.mark.skipif(not _broker_up(), reason="kein MQTT-Broker auf Port 1883")
def test_mqtt_end_to_end(tmp_path):
    mqtt = pytest.importorskip("paho.mqtt.client")
    from labelbridge import server as s

    fake = FakePrinter()
    prefix = f"lbtest{os.getpid()}"
    cfg = _base(tmp_path, host="127.0.0.1", port=fake.port)
    cfg["mqtt"].update(enabled=True, host=MQTT_HOST, prefix=prefix, discovery=True, discovery_prefix=f"{prefix}ha")
    cfg["power"].update(enabled=True, on_topic=f"{prefix}/plug", boot_delay_s=0, off_after_min=0)

    got: dict[str, str] = {}
    c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)

    def on_msg(_c, _u, m):
        got[m.topic] = m.payload.decode()
        if m.topic == f"{prefix}/plug" and m.payload == b"ON" and fake.sock is None:
            fake.on()  # „Steckdose“ schaltet den Drucker ein

    c.on_message = on_msg
    c.connect(MQTT_HOST, 1883)
    c.subscribe("#")
    c.loop_start()

    printer = s.Printer(cfg)
    printer.start_services()
    end = time.time() + 5
    while not printer.mqtt.connected and time.time() < end:
        time.sleep(0.1)
    assert printer.mqtt.connected
    c.publish(f"{prefix}/cmd/test_print", "1")
    _wait_jobs(printer, 1)
    time.sleep(0.5)
    assert got.get(f"{prefix}/plug") == "ON" and len(fake.received) == 1
    assert got.get(f"{prefix}/job/state") == "fertig" and got.get(f"{prefix}/status") == "online"
    assert json.loads(got[f"{prefix}ha/switch/label_bridge_{printer.uuid[:8]}/power/config"])["name"] == "Drucker-Strom"

    c.publish(f"{prefix}/cmd/power", "OFF")
    time.sleep(0.5)
    assert got.get(f"{prefix}/plug") == "OFF" and got.get(f"{prefix}/power/state") == "OFF"
    printer.mqtt.stop()
    c.loop_stop()
    fake.off()
