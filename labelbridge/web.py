"""HTML der Weboberfläche (ohne externe Abhängigkeiten, funktioniert auch ohne Internet)."""
from __future__ import annotations

import base64
import html
import time

from .settings import GROUPS, Field

CSS = """
:root{--bg:#f6f7f9;--card:#fff;--text:#1d2330;--muted:#646d7d;--line:#e2e5ea;--accent:#d40511;
--accent-text:#fff;--ok:#127a3a;--ok-bg:#e5f5eb;--bad:#b3261e;--bad-bg:#fbe9e7;--warn:#8a5a00;--warn-bg:#fff4d6;
--input:#fff;--chip:#eef0f3;--yellow:#ffcc00}
@media (prefers-color-scheme:dark){:root{--bg:#121418;--card:#1b1e24;--text:#e7e9ee;--muted:#9aa3b2;
--line:#2c313a;--accent:#ff4b55;--accent-text:#fff;--ok:#5fd38a;--ok-bg:#163222;--bad:#ff8a80;--bad-bg:#3a1a18;
--warn:#ffd36b;--warn-bg:#3a2f12;--input:#14161b;--chip:#262a33}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--text);font:15px/1.45 system-ui,-apple-system,"Segoe UI",sans-serif}
header{background:var(--yellow);color:#1d2330}
.bar{max-width:1180px;margin:0 auto;padding:10px 16px;display:flex;gap:16px;align-items:center;flex-wrap:wrap}
.brand{font-weight:700;font-size:18px;display:flex;align-items:center;gap:10px}
.brand img{width:30px;height:30px}
nav{display:flex;gap:4px;margin-left:auto}
nav a{color:#1d2330;text-decoration:none;padding:7px 12px;border-radius:8px;font-weight:600}
nav a.on,nav a:hover{background:rgba(0,0,0,.1)}
main{max-width:1180px;margin:0 auto;padding:16px}
h1{font-size:22px;margin:4px 0 14px}h2{font-size:17px;margin:0 0 4px}
.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:12px;margin-bottom:16px}
.card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:14px}
.card .k{color:var(--muted);font-size:13px}.card .v{font-size:16px;font-weight:600;margin-top:2px;word-break:break-word}
.card form{display:inline}.card .acts{margin-top:8px;display:flex;gap:6px;flex-wrap:wrap}
.pill{display:inline-block;padding:2px 9px;border-radius:99px;font-size:13px;font-weight:600}
.ok{background:var(--ok-bg);color:var(--ok)}.bad{background:var(--bad-bg);color:var(--bad)}
.warn{background:var(--warn-bg);color:var(--warn)}.mute{background:var(--chip);color:var(--muted)}
.btn{display:inline-block;border:1px solid var(--line);background:var(--card);color:var(--text);
padding:7px 13px;border-radius:8px;font:inherit;font-weight:600;cursor:pointer;text-decoration:none}
.btn:hover{border-color:var(--muted)}.btn.primary{background:var(--accent);border-color:var(--accent);color:var(--accent-text)}
.btn.small{padding:4px 9px;font-size:13px}
.flash{padding:10px 14px;border-radius:10px;margin-bottom:14px}
table{width:100%;border-collapse:collapse;background:var(--card);border:1px solid var(--line);border-radius:12px;overflow:hidden}
th,td{padding:9px 10px;text-align:left;vertical-align:top;border-bottom:1px solid var(--line)}
th{font-size:13px;color:var(--muted);font-weight:600}tr:last-child td{border-bottom:0}
td.msg{color:var(--muted);font-size:13px;max-width:380px;word-break:break-word}
.thumb{height:110px;border:1px solid var(--line);border-radius:4px;background:#fff}
.layout{display:grid;grid-template-columns:minmax(0,1fr) 340px;gap:16px;align-items:start}
@media (max-width:900px){.layout{grid-template-columns:1fr}.side{position:static!important}}
fieldset{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:14px 16px;margin:0 0 14px}
legend{font-weight:700;padding:0 6px}
.intro{color:var(--muted);font-size:13px;margin:0 0 10px}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(230px,1fr));gap:12px 16px}
label.f{display:block}label.f .l{font-weight:600;font-size:14px;display:flex;gap:6px;align-items:center;flex-wrap:wrap}
label.f .h{color:var(--muted);font-size:12px;margin-top:3px}
input[type=text],input[type=number],input[type=password],select{width:100%;margin-top:4px;padding:8px 10px;
border:1px solid var(--line);border-radius:8px;background:var(--input);color:var(--text);font:inherit}
input:focus,select:focus{outline:2px solid var(--accent);outline-offset:0}
.check{display:flex;gap:8px;align-items:center;margin-top:8px;font-weight:600}
.check input{width:18px;height:18px}
.err{color:var(--bad);font-size:12px;margin-top:3px;font-weight:600}
.badge{font-size:11px;font-weight:700;padding:1px 6px;border-radius:99px;background:var(--chip);color:var(--muted)}
.side{position:sticky;top:12px}
.preview{display:flex;gap:10px;justify-content:center;flex-wrap:wrap}
.preview figure{margin:0;text-align:center;font-size:12px;color:var(--muted)}
.preview img{height:300px;max-width:150px;object-fit:contain;background:#fff;
outline:2px dashed var(--muted);outline-offset:2px;margin-bottom:6px}
.stack{display:flex;flex-direction:column;gap:8px;margin-top:12px}
.stack .btn{text-align:center}
.nudge{display:grid;grid-template-columns:repeat(3,1fr);gap:6px;max-width:180px;margin:8px auto 0}
.nudge .btn{padding:5px 0;text-align:center}
code{background:var(--chip);padding:1px 5px;border-radius:5px;font-size:13px}
.empty{padding:30px;text-align:center;color:var(--muted)}
.scroll{overflow-x:auto;border-radius:12px}
.mobile-save{display:none;gap:8px;margin:0 0 14px}
@media (max-width:900px){.mobile-save{display:flex}}
"""

STATE_NAMES = {3: ("wartet", "mute"), 5: ("druckt", "warn"), 9: ("fertig", "ok"), 8: ("Fehler", "bad"),
               7: ("abgebrochen", "mute")}


def esc(v) -> str:
    return html.escape("" if v is None else str(v))


def page(title: str, active: str, body: str, flash: tuple[str, str] | None = None, refresh: int = 0) -> bytes:
    nav = "".join(f'<a href="{href}" class="{"on" if key == active else ""}">{name}</a>'
                  for key, href, name in (("jobs", "/", "Druckjobs"), ("settings", "/settings", "Einstellungen")))
    fl = f'<div class="flash {flash[0]}">{flash[1]}</div>' if flash else ""
    meta = f'<meta http-equiv="refresh" content="{refresh}">' if refresh else ""
    return f"""<!doctype html><html lang="de"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">{meta}
<title>{esc(title)}</title><link rel="icon" href="/icon.png"><style>{CSS}</style></head><body>
<header><div class="bar"><div class="brand"><img src="/icon.png" alt="">label-bridge</div><nav>{nav}</nav></div></header>
<main>{fl}{body}</main></body></html>""".encode()


def status_cards(st: dict) -> str:
    def pill(ok, text):
        return f'<span class="pill {"ok" if ok is True else "bad" if ok is False else "mute"}">{esc(text)}</span>'

    pr = st["printer"]
    printer = (pill(pr["reachable"], "erreichbar" if pr["reachable"] else "nicht erreichbar")
               if pr["reachable"] is not None else pill(None, pr["label"]))
    power_acts = ""
    if st["power_available"]:
        power_acts = ('<div class="acts"><form method="post" action="/actions/power/on">'
                      '<button class="btn small">Einschalten</button></form>'
                      '<form method="post" action="/actions/power/off">'
                      '<button class="btn small">Ausschalten</button></form></div>')
    power_state = st["power"]
    return f"""<div class="cards">
<div class="card"><div class="k">Drucker</div><div class="v">{esc(pr['target'])}</div>{printer}</div>
<div class="card"><div class="k">MQTT</div><div class="v">{pill(st['mqtt'] == 'verbunden' if st['mqtt'] != 'aus' else None, st['mqtt'])}</div></div>
<div class="card"><div class="k">Drucker-Strom</div><div class="v">{pill(power_state == 'ein' if power_state != 'nicht genutzt' else None, power_state)}</div>{power_acts}</div>
<div class="card"><div class="k">Auf dem Handy</div><div class="v">„{esc(st['name'])}“</div>
<div class="acts"><form method="post" action="/actions/test"><button class="btn small">Testdruck</button></form></div></div>
</div>"""


def jobs_page(st: dict, jobs: list, flash=None) -> bytes:
    rows = []
    for j in jobs:
        name, cls = STATE_NAMES.get(j.state, (str(j.state), "mute"))
        thumb = (f'<a href="/jobs/{j.id}/label.png"><img class="thumb" src="/jobs/{j.id}/label.png" alt="Etikett {j.id}"></a>'
                 if j.dir and (j.dir / "label.png").exists() else "")
        has_input = j.dir and any((j.dir / n).exists() for n in ("input.pdf", "input.bin"))
        reprint = (f'<form method="post" action="/actions/reprint/{j.id}"><button class="btn small">Neu drucken</button></form>'
                   if has_input and j.state in (8, 9) else "")
        rows.append(f"<tr><td>{j.id}</td><td>{time.strftime('%d.%m. %H:%M', time.localtime(j.created))}</td>"
                    f"<td>{esc(j.name)}</td><td><span class='pill {cls}'>{name}</span></td>"
                    f"<td class='msg'>{esc(j.message)}</td><td>{thumb}</td><td>{reprint}</td></tr>")
    table = (f"<div class='scroll'><table><tr><th>#</th><th>Zeit</th><th>Dokument</th><th>Status</th>"
             f"<th>Meldung</th><th>Etikett</th><th></th></tr>{''.join(rows)}</table></div>" if rows else
             '<div class="card empty">Noch keine Druckjobs. Auf dem Handy ein Versandetikett an '
             f'„{esc(st["name"])}“ drucken.</div>')
    body = f"<h1>Druckjobs</h1>{status_cards(st)}{table}"
    return page(st["name"], "jobs", body, flash, refresh=0 if flash else 10)


def _field(f: Field, cfg: dict, base: dict, overrides: dict, errors: dict) -> str:
    val = cfg[f.section].get(f.key)
    changed = f.key in overrides.get(f.section, {})
    badges = ""
    if changed:
        badges += f'<span class="badge" title="Ausgangswert: {esc(base[f.section].get(f.key))}">geändert</span>'
    if f.restart:
        badges += '<span class="badge">nach Neustart</span>'
    err = f'<div class="err">{esc(errors[f.name])}</div>' if f.name in errors else ""
    hlp = f'<div class="h">{esc(f.help)}</div>' if f.help else ""
    if f.kind == "bool":
        chk = " checked" if val else ""
        return (f'<label class="f"><span class="check"><input type="checkbox" name="{f.name}" value="1"{chk}>'
                f'{esc(f.label)} {badges}</span>{hlp}{err}</label>')
    if f.kind == "choice":
        opts = "".join(f'<option value="{esc(c)}"{" selected" if str(val) == c else ""}>{esc(t)}</option>'
                       for c, t in f.choices)
        ctl = f'<select name="{f.name}">{opts}</select>'
    elif f.kind == "password":
        ph = "gesetzt – leer lassen zum Behalten" if val else ""
        ctl = f'<input type="password" name="{f.name}" value="" placeholder="{ph}" autocomplete="new-password">'
    elif f.kind in ("int", "float", "optint"):
        rng = "".join(f' {a}="{v:g}"' for a, v in (("min", f.min), ("max", f.max)) if v is not None)
        shown = "" if val in (None, "") else (f"{val:g}" if isinstance(val, float) else str(val))
        ctl = f'<input type="number" name="{f.name}" value="{esc(shown)}" step="{f.step}"{rng} inputmode="decimal">'
    else:
        ctl = f'<input type="text" name="{f.name}" value="{esc(val)}">'
    return f'<label class="f"><span class="l">{esc(f.label)} {badges}</span>{ctl}{hlp}{err}</label>'


def _img(png: bytes | None) -> str:
    return ("data:image/png;base64," + base64.b64encode(png).decode()) if png else ""


def settings_page(st: dict, cfg: dict, base: dict, overrides: dict, errors: dict, previews: dict,
                  flash=None, unsaved: bool = False) -> bytes:
    groups = []
    for g in GROUPS:
        fields = "".join(_field(f, cfg, base, overrides, errors) for f in g.fields)
        intro = f'<p class="intro">{esc(g.intro)}</p>' if g.intro else ""
        groups.append(f'<fieldset id="{g.id}"><legend>{esc(g.title)}</legend>{intro}<div class="grid">{fields}</div></fieldset>')
    figs = []
    if previews.get("label"):
        figs.append(f'<figure><img src="{_img(previews["label"])}" alt="Letztes Etikett"><br>letztes Etikett</figure>')
    if previews.get("test"):
        figs.append(f'<figure><img src="{_img(previews["test"])}" alt="Testmuster"><br>Testmuster</figure>')
    note = ('<p class="intro"><span class="pill warn">Vorschau – noch nicht gespeichert</span></p>'
            if unsaved else '<p class="intro">Gestrichelt = Etikettenrand.</p>')
    nudge = "".join(f'<button class="btn" name="nudge" value="{v}" title="{t}">{s}</button>' if v else "<span></span>"
                    for v, s, t in (("", "", ""), ("y-0.5", "↑", "0,5 mm nach oben"), ("", "", ""),
                                    ("x-0.5", "←", "0,5 mm nach links"), ("", "", ""),
                                    ("x+0.5", "→", "0,5 mm nach rechts"), ("", "", ""),
                                    ("y+0.5", "↓", "0,5 mm nach unten"), ("", "", "")))
    side = f"""<aside class="side"><div class="card"><h2>Vorschau</h2>{note}
<div class="preview">{''.join(figs) or '<p class="intro">Noch kein Etikett vorhanden.</p>'}</div>
<p class="intro" style="text-align:center;margin-top:10px">Versatz schieben (0,5 mm)</p><div class="nudge">{nudge}</div>
<div class="stack">
<button class="btn" name="action" value="preview">Vorschau aktualisieren</button>
<button class="btn primary" name="action" value="save">Speichern</button>
<button class="btn" name="action" value="save_test">Speichern &amp; Testdruck</button>
</div></div></aside>"""
    body = f"""<h1>Einstellungen</h1>
<form method="post" action="/settings" class="layout"><div>{''.join(groups)}
<div class="mobile-save"><button class="btn primary" name="action" value="save">Speichern</button>
<button class="btn" name="action" value="preview">Vorschau</button></div></div>{side}</form>
<form method="post" action="/actions/reset" onsubmit="return confirm('Alle in der Weboberfläche geänderten Werte verwerfen?')">
<button class="btn">Auf Ausgangswerte zurücksetzen</button>
<span class="intro"> Ausgangswerte = Docker-Umgebungsvariablen bzw. config.toml. Werte aus der Weboberfläche haben Vorrang.</span></form>"""
    return page("Einstellungen – " + st["name"], "settings", body, flash)
