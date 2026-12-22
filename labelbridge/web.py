"""HTML der Weboberfläche (ohne externe Abhängigkeiten, funktioniert auch ohne Internet)."""
from __future__ import annotations

import base64
import html
import time

from .settings import Field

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
.plist{display:grid;grid-template-columns:repeat(auto-fill,minmax(270px,1fr));gap:12px;margin-bottom:16px}
.pcard h2{display:flex;gap:8px;align-items:center;flex-wrap:wrap}.pcard .meta{color:var(--muted);font-size:13px;margin:6px 0 10px}
.pcard .acts{display:flex;gap:6px;flex-wrap:wrap}.pcard form{display:inline}
.row{display:flex;gap:8px;flex-wrap:wrap;align-items:center}
.sheet{position:relative;background:#fff;border:1px solid var(--line);touch-action:none;user-select:none;
max-width:100%;margin:0 auto}
.sheet img{display:block;width:100%;height:auto;pointer-events:none}
.sel{position:absolute;border:2px solid var(--accent);background:rgba(212,5,17,.12);cursor:move;box-sizing:border-box}
.sel i{position:absolute;width:16px;height:16px;background:var(--accent);border:2px solid #fff;border-radius:50%}
.sel i.nw{left:-9px;top:-9px;cursor:nwse-resize}.sel i.ne{right:-9px;top:-9px;cursor:nesw-resize}
.sel i.sw{left:-9px;bottom:-9px;cursor:nesw-resize}.sel i.se{right:-9px;bottom:-9px;cursor:nwse-resize}
.editor{display:grid;grid-template-columns:minmax(0,1fr) 340px;gap:16px;align-items:start}
@media (max-width:900px){.editor{grid-template-columns:1fr}}
.presets{display:flex;gap:6px;flex-wrap:wrap;margin-top:6px}
.tabs{display:flex;gap:6px;flex-wrap:wrap;margin-bottom:14px}
.tabs a{padding:6px 12px;border-radius:8px;border:1px solid var(--line);background:var(--card);color:var(--text);
text-decoration:none;font-weight:600;font-size:14px}.tabs a.on{border-color:var(--accent);color:var(--accent)}
@media (max-width:600px){.bar{gap:8px;padding:8px 12px}.brand{font-size:16px}.brand img{width:24px;height:24px}
nav{margin-left:0;width:100%}nav a{padding:6px 8px;font-size:14px}}
.mobile-save{display:none;gap:8px;margin:0 0 14px}
@media (max-width:900px){.mobile-save{display:flex}}
"""

STATE_NAMES = {3: ("wartet", "mute"), 5: ("druckt", "warn"), 9: ("fertig", "ok"), 8: ("Fehler", "bad"),
               7: ("abgebrochen", "mute")}


def esc(v) -> str:
    return html.escape("" if v is None else str(v))


def page(title: str, active: str, body: str, flash: tuple[str, str] | None = None, refresh: int = 0) -> bytes:
    nav = "".join(f'<a href="{href}" class="{"on" if key == active else ""}">{name}</a>'
                  for key, href, name in (("jobs", "/", "Druckjobs"), ("profiles", "/profiles", "Drucker & Etiketten"),
                                            ("settings", "/settings", "Einstellungen")))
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

    lines = []
    for pr in st["printers"]:
        state = (pill(pr["reachable"], "erreichbar" if pr["reachable"] else "nicht erreichbar")
                 if pr["reachable"] is not None else pill(None, pr["label"]))
        lines.append(f'<div class="v">{esc(pr["target"])}</div>{state}')
    power_acts = ""
    if st["power_available"]:
        power_acts = ('<div class="acts"><form method="post" action="/actions/power/on">'
                      '<button class="btn small">Einschalten</button></form>'
                      '<form method="post" action="/actions/power/off">'
                      '<button class="btn small">Ausschalten</button></form></div>')
    power_state = st["power"]
    active = [p for p in st["profiles"] if p["enabled"]]
    names = "".join(f'<div class="v">„{esc(p["name"])}“</div>' for p in active[:4])
    more = f'<div class="k">+ {len(active) - 4} weitere</div>' if len(active) > 4 else ""
    return f"""<div class="cards">
<div class="card"><div class="k">Labeldrucker</div>{''.join(lines)}</div>
<div class="card"><div class="k">MQTT</div><div class="v">{pill(st['mqtt'] == 'verbunden' if st['mqtt'] != 'aus' else None, st['mqtt'])}</div></div>
<div class="card"><div class="k">Drucker-Strom</div><div class="v">{pill(power_state == 'ein' if power_state != 'nicht genutzt' else None, power_state)}</div>{power_acts}</div>
<div class="card"><div class="k">Auf dem Handy</div>{names or '<div class="v">–</div>'}{more}
<div class="acts"><a class="btn small" href="/profiles">Profile verwalten</a></div></div>
</div>"""


def jobs_page(st: dict, jobs: list, flash=None) -> bytes:
    pnames = {p["id"]: p["name"] for p in st["profiles"]}
    rows = []
    for j in jobs:
        name, cls = STATE_NAMES.get(j.state, (str(j.state), "mute"))
        thumb = (f'<a href="/jobs/{j.id}/label.png"><img class="thumb" src="/jobs/{j.id}/label.png" alt="Etikett {j.id}"></a>'
                 if j.dir and (j.dir / "label.png").exists() else "")
        has_input = j.dir and any((j.dir / n).exists() for n in ("input.pdf", "input.bin"))
        reprint = (f'<form method="post" action="/actions/reprint/{j.id}"><button class="btn small">Neu drucken</button></form>'
                   if has_input and j.state in (8, 9) else "")
        rows.append(f"<tr><td>{j.id}</td><td>{time.strftime('%d.%m. %H:%M', time.localtime(j.created))}</td>"
                    f"<td>{esc(j.name)}</td><td>{esc(pnames.get(j.profile, j.profile))}</td>"
                    f"<td><span class='pill {cls}'>{name}</span></td>"
                    f"<td class='msg'>{esc(j.message)}</td><td>{thumb}</td><td>{reprint}</td></tr>")
    table = (f"<div class='scroll'><table><tr><th>#</th><th>Zeit</th><th>Dokument</th><th>Drucker</th><th>Status</th>"
             f"<th>Meldung</th><th>Etikett</th><th></th></tr>{''.join(rows)}</table></div>" if rows else
             '<div class="card empty">Noch keine Druckjobs. Auf dem Handy ein Versandetikett an '
             f'„{esc(st["name"])}“ (oder ein anderes Profil) drucken.</div>')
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


def _groups(groups, cfg, base, overrides, errors, skip=()) -> str:
    out = []
    for g in groups:
        fields = "".join(_field(f, cfg, base, overrides, errors) for f in g.fields if f.name not in skip)
        if not fields:
            continue
        intro = f'<p class="intro">{g.intro}</p>' if g.intro else ""
        extra = ""
        if g.id == "label":
            extra = ('<div class="presets"><span class="intro">Format:</span>' + "".join(
                f'<button type="button" class="btn small" onclick="fmt({w},{h})">{t}</button>'
                for w, h, t in ((103, 199, "DHL 103×199"), (100, 150, "100×150"), (101.6, 152.4, "4×6″"),
                                (100, 200, "100×200"), (101.6, 203.2, "4×8″"), (62, 100, "62×100")))
                     + "</div><script>function fmt(w,h){document.querySelector('[name=\"label.width_mm\"]').value=w;"
                       "document.querySelector('[name=\"label.height_mm\"]').value=h}</script>")
        out.append(f'<fieldset id="{g.id}"><legend>{esc(g.title)}</legend>{intro}<div class="grid">{fields}</div>'
                   f'{extra}</fieldset>')
    return "".join(out)


def _nudge() -> str:
    return "".join(f'<button class="btn" name="nudge" value="{v}" title="{t}">{s}</button>' if v else "<span></span>"
                   for v, s, t in (("", "", ""), ("y-0.5", "↑", "0,5 mm nach oben"), ("", "", ""),
                                   ("x-0.5", "←", "0,5 mm nach links"), ("", "", ""),
                                   ("x+0.5", "→", "0,5 mm nach rechts"), ("", "", ""),
                                   ("y+0.5", "↓", "0,5 mm nach unten"), ("", "", "")))


def _figs(previews: dict) -> str:
    figs = []
    if previews.get("label"):
        src = f' ({esc(previews["source"])})' if previews.get("source") else ""
        figs.append(f'<figure><img src="{_img(previews["label"])}" alt="Etikett"><br>Etikett{src}</figure>')
    if previews.get("test"):
        figs.append(f'<figure><img src="{_img(previews["test"])}" alt="Testmuster"><br>Testmuster</figure>')
    err = (f'<p class="intro"><span class="pill bad">Vorschau: {esc(previews["error"])}</span></p>'
           if previews.get("error") else "")
    return err + (f'<div class="preview">{"".join(figs)}</div>' if figs else
                  '<p class="intro">Noch kein Etikett vorhanden. Im Seiten-Editor eine Beispielseite hochladen '
                  'oder einmal vom Handy drucken.</p>')


def settings_page(st: dict, cfg: dict, base: dict, overrides: dict, errors: dict, flash=None) -> bytes:
    """Globale Einstellungen: Strom, MQTT, Allgemein."""
    from .settings import GLOBAL_GROUPS
    body = f"""<h1>Einstellungen</h1>
<p class="intro">Gilt für alle Drucker. Etikett, Erkennung und Zieldrucker stellst du je Profil unter
<a href="/profiles">Drucker &amp; Etiketten</a> ein.</p>
<form method="post" action="/settings">{_groups(GLOBAL_GROUPS, cfg, base, overrides, errors)}
<div class="row"><button class="btn primary" name="action" value="save">Speichern</button></div></form>
<form method="post" action="/actions/reset" style="margin-top:16px"
onsubmit="return confirm('Globale Einstellungen auf Ausgangswerte zurücksetzen?')">
<button class="btn">Auf Ausgangswerte zurücksetzen</button>
<span class="intro"> Ausgangswerte = Docker-Umgebungsvariablen bzw. config.toml.</span></form>"""
    return page("Einstellungen", "settings", body, flash)


METHOD = {"auto": "automatisch (Strichcode-Hälfte)", "region": "fester Bereich", "page": "ganze Seite"}


def profiles_page(st: dict, items: list[dict], flash=None) -> bytes:
    cards = []
    for it in items:
        c = it["cfg"]
        lab, det = c["label"], c["detect"]
        on = c["profile"].get("enabled", True)
        badge = '<span class="pill ok">aktiv</span>' if on else '<span class="pill mute">inaktiv</span>'
        std = ' <span class="badge">Standard</span>' if it["default"] else ""
        delete = ("" if it["default"] else
                  f'<form method="post" action="/profiles/{it["id"]}/delete" onsubmit="return confirm(this.dataset.q)" '
                  f'data-q="Profil „{esc(c["server"]["name"])}“ löschen?"><button class="btn small">Löschen</button></form>')
        cards.append(f"""<div class="card pcard"><h2>{esc(c['server']['name'])}{std} {badge}</h2>
<div class="meta">{lab['width_mm']:g} × {lab['height_mm']:g} mm · {esc(METHOD.get(det.get('method'), det.get('method')))}<br>
→ {esc(it['target'])}<br><code>ipp://…/{esc(it['rp'])}</code></div>
<div class="acts"><a class="btn small primary" href="/profiles/{it['id']}">Bearbeiten</a>
<a class="btn small" href="/profiles/{it['id']}/editor">Seiten-Editor</a>
<form method="post" action="/profiles/{it['id']}/test"><button class="btn small">Testdruck</button></form>
<form method="post" action="/profiles/{it['id']}/duplicate"><button class="btn small">Kopieren</button></form>
{delete}</div></div>""")
    opts = "".join(f'<option value="copy:{it["id"]}">Kopie von „{esc(it["cfg"]["server"]["name"])}“</option>'
                   for it in items)
    body = f"""<h1>Drucker &amp; Etiketten</h1>
<p class="intro">Jedes Profil erscheint auf dem Handy als eigener Drucker – z. B. „DHL Etikett“ und
„Hermes Etikett“. Beim Drucken wählst du einfach den passenden aus.</p>
<div class="plist">{''.join(cards)}</div>
<form method="post" action="/profiles/new" class="card"><h2>Neues Profil</h2>
<div class="grid" style="margin-top:8px">
<label class="f"><span class="l">Name (so erscheint der Drucker)</span><input type="text" name="name" placeholder="z. B. Hermes Etikett" required></label>
<label class="f"><span class="l">Vorlage</span><select name="template">
<option value="region">Eigenes Etikett – Bereich im Seiten-Editor festlegen</option>
<option value="page">Fertiges Etikett-PDF (z. B. 10×15 cm), ganze Seite</option>
<option value="auto">Automatisch wie DHL (Schnittlinie + Strichcodes)</option>{opts}</select></label>
</div><div class="row" style="margin-top:12px"><button class="btn primary">Anlegen</button></div></form>"""
    return page("Drucker & Etiketten", "profiles", body, flash)


def profile_page(st: dict, pid: str, cfg: dict, base: dict, overrides: dict, errors: dict, previews: dict,
                 is_default: bool, flash=None, unsaved: bool = False) -> bytes:
    from .settings import PROFILE_GROUPS
    region_fields = {"detect.region_x_mm", "detect.region_y_mm", "detect.region_w_mm", "detect.region_h_mm"}
    hidden = "".join(f'<input type="hidden" name="{n}" value="{esc(cfg["detect"][n.split(".")[1]])}">'
                     for n in sorted(region_fields))
    note = ('<p class="intro"><span class="pill warn">Vorschau – noch nicht gespeichert</span></p>'
            if unsaved else '<p class="intro">Gestrichelt = Etikettenrand.</p>')
    det = cfg["detect"]
    region = (f'<p class="intro">Bereich: {det["region_x_mm"]:g}/{det["region_y_mm"]:g} mm, '
              f'{det["region_w_mm"]:g} × {det["region_h_mm"]:g} mm</p>' if det.get("method") == "region" else "")
    side = f"""<aside class="side"><div class="card"><h2>Vorschau</h2>{note}{_figs(previews)}
<p class="intro" style="text-align:center;margin-top:10px">Versatz schieben (0,5 mm)</p><div class="nudge">{_nudge()}</div>
<div class="stack">
<a class="btn" href="/profiles/{pid}/editor">Seiten-Editor öffnen</a>{region}
<button class="btn" name="action" value="preview">Vorschau aktualisieren</button>
<button class="btn primary" name="action" value="save">Speichern</button>
<button class="btn" name="action" value="save_test">Speichern &amp; Testdruck</button>
</div></div></aside>"""
    reset = ("Auf DHL-Standard zurücksetzen" if is_default else "Einstellungen wie Ausgangswerte")
    body = f"""<div class="tabs"><a href="/profiles">← Alle Profile</a><a class="on" href="/profiles/{pid}">Einstellungen</a>
<a href="/profiles/{pid}/editor">Seiten-Editor</a></div>
<h1>{esc(cfg['server']['name'])}</h1>
<form method="post" action="/profiles/{pid}" class="layout"><div>{hidden}
{_groups(PROFILE_GROUPS, cfg, base, overrides, errors, skip=region_fields)}
<div class="mobile-save"><button class="btn primary" name="action" value="save">Speichern</button>
<button class="btn" name="action" value="preview">Vorschau</button></div></div>{side}</form>
<form method="post" action="/profiles/{pid}/reset" onsubmit="return confirm('Alle Einstellungen dieses Profils zurücksetzen?')">
<button class="btn">{reset}</button></form>"""
    return page(cfg["server"]["name"], "profiles", body, flash)


def editor_page(pid: str, cfg: dict, page_mm: tuple[float, float] | None, previews: dict, source: str,
                flash=None, unsaved: bool = False, errors: dict | None = None) -> bytes:
    det, lab = cfg["detect"], cfg["label"]
    errors = errors or {}
    name = esc(cfg["server"]["name"])

    def num(key, label, step="0.5"):
        err = f'<div class="err">{esc(errors[f"detect.{key}"])}</div>' if f"detect.{key}" in errors else ""
        return (f'<label class="f"><span class="l">{label}</span><input type="number" step="{step}" '
                f'name="detect.{key}" id="{key}" value="{det[key]:g}" inputmode="decimal">{err}</label>')

    from .settings import ROTATE_CHOICES
    rot = "".join(f'<option value="{c}"{" selected" if lab["rotate"] == c else ""}>{esc(t)}</option>'
                  for c, t in ROTATE_CHOICES)
    pages = "".join(f'<option value="{c}"{" selected" if det.get("region_pages") == c else ""}>{t}</option>'
                    for c, t in (("first", "nur erste Seite"), ("all", "jede Seite")))
    trim = " checked" if det.get("region_trim", True) else ""
    if page_mm:
        pw, ph = page_mm
        sheet = f"""<div class="sheet" id="sheet" data-w="{pw:.2f}" data-h="{ph:.2f}"
style="aspect-ratio:{pw:.2f}/{ph:.2f};width:min(100%,calc(78vh*{pw / ph:.4f}))">
<img src="/profiles/{pid}/page.png?t={int(__import__('time').time())}" alt="Vorlage">
<div class="sel" id="sel"><i class="nw"></i><i class="ne"></i><i class="sw"></i><i class="se"></i></div></div>
<p class="intro" style="text-align:center">Vorlage: {esc(source)} · Seite {pw:.0f} × {ph:.0f} mm.
Rahmen ziehen, verschieben oder an den Ecken anpassen – oder auf leerer Fläche neu aufziehen.</p>"""
    else:
        sheet = ('<div class="card empty">Noch keine Vorlage. Lade unten eine Beispielseite (PDF) des '
                 'Versanddienstleisters hoch oder drucke sie einmal vom Handy an diesen Drucker.</div>')
    note = ('<span class="pill warn">Vorschau – noch nicht gespeichert</span>' if unsaved else "")
    result = (_figs({k: v for k, v in previews.items() if k != "test"}) if page_mm else
              '<p class="intro">Erscheint, sobald eine Vorlage da ist.</p>')
    method_note = ("" if det.get("method") == "region" else
                   '<p class="intro"><span class="pill warn">Methode ist noch nicht „fester Bereich“ – '
                   'Speichern stellt sie um.</span></p>')
    body = f"""<div class="tabs"><a href="/profiles">← Alle Profile</a><a href="/profiles/{pid}">Einstellungen</a>
<a class="on" href="/profiles/{pid}/editor">Seiten-Editor</a></div>
<h1>Seiten-Editor: {name}</h1>
<p class="intro">Markiere auf der A4-Seite, wo das Etikett steht. Dieser Bereich wird bei jedem Druck an
„{name}“ ausgeschnitten, gedreht und auf {lab['width_mm']:g} × {lab['height_mm']:g} mm gebracht.</p>
<form method="post" action="/profiles/{pid}/editor" class="editor">
<div>{sheet}</div>
<aside class="side"><div class="card"><h2>Bereich</h2>{method_note}
<div class="grid" style="grid-template-columns:1fr 1fr">{num("region_x_mm", "links (mm)")}{num("region_y_mm", "oben (mm)")}
{num("region_w_mm", "Breite (mm)")}{num("region_h_mm", "Höhe (mm)")}</div>
<label class="f" style="margin-top:8px"><span class="check"><input type="checkbox" name="detect.region_trim" value="1"{trim}>
Auf Inhalt zuschneiden</span><span class="h">Entfernt weißen Rand im Bereich.</span></label>
<label class="f" style="margin-top:8px"><span class="l">Drehung</span><select name="label.rotate">{rot}</select></label>
<label class="f" style="margin-top:8px"><span class="l">Seiten</span><select name="detect.region_pages">{pages}</select></label>
<div class="stack"><button class="btn" name="action" value="auto">Automatisch erkennen</button>
<button class="btn" type="button" onclick="labelSize()">Rahmen auf Etikettengröße</button></div>
<h2 style="margin-top:16px">Ergebnis</h2><p class="intro">{note}</p>{result}
<div class="stack"><button class="btn" name="action" value="preview">Vorschau aktualisieren</button>
<button class="btn primary" name="action" value="save">Bereich speichern</button>
<button class="btn" name="action" value="save_test">Speichern &amp; Testdruck</button></div></div>
<div class="card" style="margin-top:12px"><h2>Vorlage</h2>
<p class="intro">Beispielseite des Versanddienstleisters (PDF oder Bild).</p>
<input type="file" id="file" accept="application/pdf,image/*">
<div class="stack"><button class="btn" type="button" onclick="upload()">Hochladen</button>
<button class="btn" name="action" value="use_last">Letzten Druckjob verwenden</button></div>
<p class="intro" id="upmsg"></p></div></aside></form>
<script>
(function(){{
const sheet=document.getElementById('sheet'); if(!sheet) return;
const sel=document.getElementById('sel'), W=+sheet.dataset.w, H=+sheet.dataset.h;
const f={{x:document.getElementById('region_x_mm'),y:document.getElementById('region_y_mm'),
 w:document.getElementById('region_w_mm'),h:document.getElementById('region_h_mm')}};
let r={{x:+f.x.value,y:+f.y.value,w:+f.w.value,h:+f.h.value}};
const r1=v=>Math.round(v*2)/2;
function clamp(){{r.w=Math.max(5,Math.min(r.w,W));r.h=Math.max(5,Math.min(r.h,H));
 r.x=Math.max(0,Math.min(r.x,W-r.w));r.y=Math.max(0,Math.min(r.y,H-r.h));}}
function draw(write){{clamp();sel.style.left=r.x/W*100+'%';sel.style.top=r.y/H*100+'%';
 sel.style.width=r.w/W*100+'%';sel.style.height=r.h/H*100+'%';
 if(write){{f.x.value=r1(r.x);f.y.value=r1(r.y);f.w.value=r1(r.w);f.h.value=r1(r.h);}}}}
function mm(e){{const b=sheet.getBoundingClientRect();return {{x:(e.clientX-b.left)/b.width*W,y:(e.clientY-b.top)/b.height*H}};}}
let drag=null;
sheet.addEventListener('pointerdown',e=>{{const p=mm(e);sheet.setPointerCapture(e.pointerId);
 const c=e.target.tagName==='I'?e.target.className:(e.target===sel?'move':'new');
 drag={{c,p,o:{{...r}}}}; if(c==='new'){{r={{x:p.x,y:p.y,w:0,h:0}};}} e.preventDefault();}});
sheet.addEventListener('pointermove',e=>{{if(!drag)return;const p=mm(e),dx=p.x-drag.p.x,dy=p.y-drag.p.y,o=drag.o;
 if(drag.c==='move'){{r.x=o.x+dx;r.y=o.y+dy;}}
 else if(drag.c==='new'){{r.x=Math.min(p.x,drag.p.x);r.y=Math.min(p.y,drag.p.y);r.w=Math.abs(dx);r.h=Math.abs(dy);}}
 else{{let x1=o.x,y1=o.y,x2=o.x+o.w,y2=o.y+o.h;
  if(drag.c.includes('w'))x1=Math.min(o.x+dx,x2-5); if(drag.c.includes('e'))x2=Math.max(o.x+o.w+dx,x1+5);
  if(drag.c.includes('n'))y1=Math.min(o.y+dy,y2-5); if(drag.c.includes('s'))y2=Math.max(o.y+o.h+dy,y1+5);
  r={{x:x1,y:y1,w:x2-x1,h:y2-y1}};}}
 draw(true);}});
sheet.addEventListener('pointerup',()=>{{drag=null;}});
Object.values(f).forEach(i=>i.addEventListener('input',()=>{{r={{x:+f.x.value,y:+f.y.value,w:+f.w.value,h:+f.h.value}};draw(false);}}));
window.labelSize=function(){{const lw={lab['width_mm']:g},lh={lab['height_mm']:g};
 const land=r.w>r.h; r.w=land?lh:lw; r.h=land?lw:lh; draw(true);}};
draw(false);
}})();
window.upload=async function(){{const i=document.getElementById('file'),m=document.getElementById('upmsg');
 if(!i.files.length){{m.textContent='Bitte zuerst eine Datei wählen.';return;}}
 m.textContent='Lade hoch …';
 const res=await fetch('/profiles/{pid}/sample',{{method:'POST',body:i.files[0],
  headers:{{'Content-Type':i.files[0].type||'application/octet-stream'}}}});
 if(res.ok){{location.href='/profiles/{pid}/editor?m=sample';}} else {{m.textContent='Fehler: '+await res.text();}}}};
</script>"""
    return page("Seiten-Editor – " + cfg["server"]["name"], "profiles", body, flash)
