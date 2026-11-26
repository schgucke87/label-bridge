# label-bridge

Virtueller Netzwerkdrucker, der A4-Versandetiketten (z. B. DHL Retoure) annimmt,
das eigentliche Etikett ausschneidet und **direkt auf einem Labeldrucker**
(103 × 199 mm, 4 × 8", …) ausgibt.

Auf **Android** braucht man **keine App**: Der Drucker meldet sich per mDNS als
IPP-Everywhere-Drucker an, und der eingebaute „Standard-Druckdienst“ findet ihn
automatisch. iPhone (AirPrint), Windows, macOS und Linux funktionieren ebenso.

```
Android ─IPP─▶ label-bridge (Unraid / Raspberry Pi / NAS)              ─9100/CUPS─▶ Labeldrucker
              ├─ IPP-Everywhere-Server, nur A4, randlos, PDF/PWG/URF/JPEG
              ├─ Schnittlinie finden → Hälfte mit Strichcodes wählen → zuschneiden
              ├─ automatisch drehen (Strichcodes nach unten), auf Etikett skalieren
              └─ 1-bit in Druckerauflösung → ZPL (Zebra & Co.) oder CUPS (Brother, DYMO …)
```

## Installation mit Docker Compose

Das fertige Image liegt unter `ghcr.io/schgucke87/label-bridge:latest`
(amd64 und arm64). Diese [`docker-compose.yml`](docker-compose.yml) reicht:

```yaml
services:
  label-bridge:
    image: ghcr.io/schgucke87/label-bridge:latest
    container_name: label-bridge
    restart: unless-stopped
    network_mode: host                 # wichtig: sonst findet Android den Drucker nicht
    volumes:
      - /mnt/user/appdata/label-bridge:/config   # Unraid; sonst z. B. ./config:/config
    environment:
      LB_SERVER_NAME: "DHL Etikett"
      LB_OUTPUT_BACKEND: "zpl"
      LB_OUTPUT_HOST: "192.168.178.1"  # IP des Labeldruckers (bzw. der FRITZ!Box, siehe unten)
      LB_OUTPUT_PORT: "9100"
      LB_LABEL_DPI: "203"              # 203 oder 300
      LB_LABEL_WIDTH_MM: "103"
      LB_LABEL_HEIGHT_MM: "199"
    labels:                            # nur für Unraid: Icon und WebUI-Link
      net.unraid.docker.webui: "http://[IP]:8631/"
      net.unraid.docker.icon: "https://raw.githubusercontent.com/schgucke87/label-bridge/main/unraid/icon.png"
```

```bash
docker compose up -d
```

`network_mode: host` ist Pflicht. Der Drucker wird per mDNS (Bonjour)
angekündigt, und das funktioniert aus einem Bridge-Netz heraus nicht.

Weboberfläche mit Job-Protokoll und Vorschau: `http://<server-ip>:8631/`

**Update:** `docker compose pull && docker compose up -d`

## Installation auf Unraid

### Variante 1: Plugin „Docker Compose Manager“ (empfohlen)

1. *Docker* → ganz unten im Bereich **Compose** → **Add New Stack** →
   Name `label-bridge` → *OK*.
2. Beim Stack auf das **Zahnrad** → **Edit Stack** → **Compose File**.
3. Den Inhalt aus dem Abschnitt [Docker Compose](#installation-mit-docker-compose)
   einfügen, `LB_OUTPUT_HOST` anpassen → **Save Changes**. Die Abfrage zu den
   UI-Labels einfach bestätigen.
4. Zahnrad → **Compose Up**.

**Einstellung ändern:** Zahnrad → *Edit Stack* → speichern → *Compose Up*.
**Update:** Zahnrad → *Update Stack*.

### Variante 2: Unraid-Vorlage

Im Unraid-Terminal (`>_` oben rechts):

```bash
wget -O /boot/config/plugins/dockerMan/templates-user/my-label-bridge.xml https://raw.githubusercontent.com/schgucke87/label-bridge/main/unraid/label-bridge.xml
```

Danach *Docker* → *Add Container* → bei *Template* **label-bridge** wählen →
**Labeldrucker IP** eintragen → *Apply*.

Falls deine Unraid-Version unten im Docker-Reiter das Feld *Template
repositories* hat, kannst du dort alternativ
`https://github.com/schgucke87/label-bridge` eintragen.

### Variante 3: Von Hand

*Docker* → *Add Container*:

- **Repository:** `ghcr.io/schgucke87/label-bridge:latest`
- **Network Type:** `Host`
- **Path:** `/config` → `/mnt/user/appdata/label-bridge`
- **Variable:** `LB_OUTPUT_HOST` = IP des Labeldruckers

Weitere Variablen siehe Tabelle unten.

## Beispiel: Zebra GK420d an einer FRITZ!Box

Der GK420d versteht ZPL, druckt mit 203 dpi und bis 104 mm Breite. Damit passt
er für das DHL-Format 103 × 199 mm.

### a) Zebra per USB an der FRITZ!Box

Die FRITZ!Box stellt USB-Drucker als Netzwerkdrucker auf **Port 9100** bereit.

1. `http://fritz.box` → **Heimnetz → USB / Speicher → USB-Fernanschluss**.
2. Den Haken bei **„Drucker“** entfernen bzw. den USB-Fernanschluss ganz
   abschalten → *Übernehmen*. Ist der Fernanschluss aktiv, belegt er den
   Drucker, und Port 9100 funktioniert nicht.
3. In der Compose-Datei die **IP der FRITZ!Box** eintragen, nicht die des
   Druckers:

```yaml
      LB_OUTPUT_HOST: "192.168.178.1"   # FRITZ!Box (Standard-IP)
      LB_OUTPUT_PORT: "9100"
      LB_LABEL_DPI: "203"
```

### b) Zebra mit Netzwerkanschluss (LAN-Kabel an der FRITZ!Box)

1. `http://fritz.box` → **Heimnetz → Netzwerk** → den Zebra suchen und die IP
   notieren.
2. Beim Gerät „**Diesem Netzwerkgerät immer die gleiche IPv4-Adresse
   zuweisen**“ aktivieren.
3. Diese IP als `LB_OUTPUT_HOST` eintragen (Port 9100, 203 dpi).

### Drucker vorbereiten (einmalig)

- Etikettenrolle 103 × 199 mm (Thermo-direkt) einlegen.
- **Kalibrieren:** den grünen Feed-Knopf gedrückt halten, bis die Lampe
  **zweimal** blinkt, dann loslassen. Der Drucker misst die Etikettenlänge.

### Prüfen

Nach dem ersten Druck vom Handy steht in der Weboberfläche
**„ZPL an 192.168.178.1:9100 gesendet“**.

| Problem | Lösung |
|---|---|
| `Connection refused` / `timed out` | USB-Fernanschluss noch aktiv oder falsche IP |
| Druck zu blass | `LB_OUTPUT_DARKNESS: "25"` (0–30) |
| Etikett versetzt | `LB_LABEL_OFFSET_X_MM` / `LB_LABEL_OFFSET_Y_MM`, z. B. `"-1.5"` |
| Drucker erscheint nicht auf dem Handy | Handy und Server im selben Netz (nicht im Gäste-WLAN); bei mehreren Netzen `LB_SERVER_ADVERTISE_IP` setzen |

## Einstellungen (Umgebungsvariablen)

Alle Werte aus `config.example.toml` lassen sich als `LB_<ABSCHNITT>_<SCHLÜSSEL>`
setzen. Leere Variablen werden ignoriert.

| Variable | Standard | Bedeutung |
|---|---|---|
| `LB_SERVER_NAME` | `DHL Etikett` | Druckername auf den Geräten |
| `LB_SERVER_PORT` | `8631` | IPP- und Web-Port |
| `LB_OUTPUT_BACKEND` | `zpl` | `zpl`, `cups` oder `file` |
| `LB_OUTPUT_HOST` | – | IP des ZPL-Labeldruckers; leer = nur Vorschau |
| `LB_OUTPUT_PORT` | `9100` | Raw-Port |
| `LB_OUTPUT_DARKNESS` | – | ZPL-Druckdichte 0–30 |
| `LB_OUTPUT_QUEUE` / `LB_OUTPUT_SERVER` | – | CUPS-Warteschlange und -Server (`host:631`) |
| `LB_LABEL_DPI` | `203` | Druckerauflösung (203 oder 300) |
| `LB_LABEL_WIDTH_MM` / `LB_LABEL_HEIGHT_MM` | `103` / `199` | Etikettengröße |
| `LB_LABEL_OFFSET_X_MM` / `LB_LABEL_OFFSET_Y_MM` | `0` | Feinjustage |
| `LB_LABEL_THRESHOLD` | `150` | Schwarz/Weiß-Schwelle; höher = fetter |
| `LB_LABEL_MODE` | `fit` | `fit` (auf Etikett skalieren) oder `actual` (1:1) |
| `LB_SERVER_ADVERTISE_IP` | automatisch | per mDNS angekündigte LAN-IP (bei mehreren Netzen) |
| `LB_ARCHIVE_KEEP_DAYS` | `30` | alte Jobs im Archiv löschen (0 = nie) |

Wahlweise legt man eine `config.toml` in den Appdata-Ordner
(`/mnt/user/appdata/label-bridge/config.toml`). Umgebungsvariablen haben Vorrang.
Nach einer Änderung den Container neu starten bzw. bei Compose `docker compose up -d`.

## Ohne Docker

**Ohne Docker (Raspberry Pi, Debian/Ubuntu):**

```bash
sudo mkdir -p /opt/label-bridge /etc/label-bridge /var/spool/label-bridge
sudo cp -r labelbridge requirements.txt /opt/label-bridge/
sudo python3 -m venv /opt/label-bridge/venv
sudo /opt/label-bridge/venv/bin/pip install -r /opt/label-bridge/requirements.txt
sudo cp config.example.toml /etc/label-bridge/config.toml   # IP des Labeldruckers eintragen
sudo useradd -r label-bridge && sudo chown label-bridge /var/spool/label-bridge
sudo cp contrib/label-bridge.service /etc/systemd/system/ && sudo systemctl enable --now label-bridge
```

## Drucken

Auf dem Handy das PDF öffnen → **Drucken** → Drucker **„DHL Etikett“** →
Papierformat A4 → Drucken.

## Labeldrucker

| Drucker | Einstellung |
|---|---|
| Zebra (GK420d, ZD420/421, ZT…) und ZPL-kompatible 4"-Drucker im LAN | `LB_OUTPUT_BACKEND=zpl`, `LB_OUTPUT_HOST=<ip>` |
| Zebra per USB an einer FRITZ!Box | `LB_OUTPUT_HOST=<FRITZ!Box-IP>`, USB-Fernanschluss für Drucker aus ([Beispiel](#beispiel-zebra-gk420d-an-einer-fritzbox)) |
| Brother QL-1100/1110, DYMO 5XL, TSC, Rollo … | im CUPS (z. B. eigener CUPS-Container) einrichten, dann `LB_OUTPUT_BACKEND=cups`, `LB_OUTPUT_QUEUE`, `LB_OUTPUT_SERVER` |

## Wie die Erkennung funktioniert

Rein bildbasiert. Das ist robust gegen ungewöhnliche PDFs und funktioniert
genauso, wenn Android Rasterdaten statt PDF schickt.

1. **Schnittlinie** (gestrichelt) nahe der Seitenmitte suchen.
2. Die Hälfte mit **1D-Strichcodes** wählen: viele identische, wechselreiche
   Scanlinien hintereinander. Ein QR-Code in der Infohälfte zählt nicht.
3. Auf den bedruckten Bereich zuschneiden, ins Hochformat drehen, bei Bedarf um
   180° wenden, sodass die Strichcodes unten liegen.
4. Auf das Etikett skalieren, harter Schwellwert ohne Dithering.

Wird kein Etikett erkannt, schlägt der Job fehl und ist in der Weboberfläche
sichtbar. Es wird also nie ein falsch beschnittenes Etikett gedruckt.

## Entwicklung

```bash
pip install -r requirements.txt pytest zxing-cpp
python -m pytest tests                       # synthetisches Test-Etikett
LABEL_PDF=/pfad/zu/echtem.pdf python -m pytest tests   # zusätzlich mit echtem Etikett
python -m labelbridge --config config.example.toml --out /tmp/test etikett.pdf   # einzelnes PDF
```

Jeder Push auf `main` wird getestet und als Multi-Arch-Image (amd64/arm64) nach
`ghcr.io/schgucke87/label-bridge` gebaut. Der Server besteht die
CUPS-Konformitätsprüfung `ipptool ipp-everywhere.test`.

| Datei | Aufgabe |
|---|---|
| `labelbridge/server.py` | IPP-Everywhere-Server, Job-Warteschlange, mDNS, Weboberfläche |
| `labelbridge/ipp.py` | IPP-Binärprotokoll (RFC 8010) |
| `labelbridge/rasterin.py` | PDF / PWG-Raster / URF / JPEG einlesen |
| `labelbridge/detect.py` | Schnittlinie, Etikett-Hälfte, Zuschnitt |
| `labelbridge/layout.py` | Drehen, Skalieren, 1-bit |
| `labelbridge/output.py` | ZPL, TCP 9100, CUPS, Datei |
| `labelbridge/core.py` | Konfiguration (Datei + Umgebungsvariablen) und Ablauf |
| `unraid/label-bridge.xml` | Unraid-Vorlage |
