# ZQP Shop-Grafiken

Eigenständiges Windows-Desktopprogramm (inkl. Windows-Installer und automatischer Updates) zur Erstellung von **1024×1024 px PNG-Shop-Grafiken** aus der 1. Seite von Publikations-PDFs oder fertigen Cover-Bilddateien auf Basis der ZQP-Mockup-Vorlagen — komplett **ohne installiertes Adobe Photoshop**.

## Installation für Anwender (Windows)

1. Unter [**Releases**](https://github.com/ZQP/Shop-Grafiken/releases) die aktuelle Datei `ShopGrafiken-Setup-x.y.z.exe` herunterladen und ausführen.
2. Die Installation erfolgt **pro Benutzer** (keine Admin-Rechte nötig) mit Startmenü- und optionalem Desktop-Icon.
3. **Automatische Updates:** Beim Start prüft die App im Hintergrund, ob auf GitHub eine neuere Version vorliegt, und bietet bei Verfügbarkeit ein 1-Klick-Update (inkl. SHA-256-Prüfung) an. Über `Hilfe → Nach Updates suchen…` lässt sich die Prüfung auch jederzeit manuell starten.

## Funktionen

- **PDF- und Bild-Eingabe:** Verarbeitet Seite 1 von PDF-Dateien (inkl. CMYK→sRGB-Konvertierung und automatischem `TrimBox`-Beschnitt bei Druck-PDFs) sowie gängige Bildformate (`.png`, `.jpg`, `.jpeg`, `.webp`, `.tif`, `.tiff`, `.bmp`) per Drag & Drop oder Dateiauswahl.
- **7 kompilierte ZQP-Vorlagen (ohne Photoshop):**
  - `mockup-flyer` → `<Name>-Flyer.png` (`DIN lang`)
  - `mockup-hand-flyer` → `<Name>-Flyer-mit-Hand.png` (`DIN lang`)
  - `mockup-magazin` → `<Name>-Magazin.png` (`Magazin`)
  - `mockup-hand-magazin` → `<Name>-Magazin-mit-Hand.png` (`Magazin`, inkl. `Linear nachbelichten`, Handmaske & Perspektiv-Kalibrierung)
  - `mockup-tablet` → `<Name>-Tablet.png` (`Magazin / Tablet`)
  - `mockup-hand-tablet` → `<Name>-Tablet-mit-Hand.png` (`DIN A4`)
  - `mockup-poster` → `<Name>-Poster.png` (`DIN A4`)
- **Drei Skalierungsmodi für 100-%-Füllung:**
  1. `100 % füllen (proportional)` *(Standard)* — skaliert proportional bis 100 % der Fläche gefüllt sind (zentrierter Beschnitt ohne Verzerrung und ohne weiße Ränder).
  2. `Einpassen + Randfarbe automatisch` — passt das vollständige Cover unbeschnitten ein und ergänzt überstehende Ränder automatisch in der Randfarbe des Covers (z. B. für DIN-lang-Flyer im Tablet-Mockup).
  3. `100 % einpassen (strecken)` — streckt exakt auf die Smart-Object-Maße.
- **Export:** Immer exakt **1024×1024 px PNG**, wahlweise **transparent** (Standard) oder mit hellem Hintergrund (`#FCFAF8`).

## Entwicklung, Installer-Build & neue Releases veröffentlichen

### Lokale Entwicklung

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"

# GUI starten
.\.venv\Scripts\shop-grafiken.exe

# CLI-Stapelverarbeitung (PDF oder Bilddatei)
.\.venv\Scripts\shop-grafiken-cli.exe "Pfad\zur\Datei.pdf" --templates all --out-dir ".\export"

# Tests ausführen
.\.venv\Scripts\pytest.exe -v
```

### Windows-EXE und Installer lokal bauen

Voraussetzung: Inno Setup 6 (`winget install JRSoftware.InnoSetup`).

```powershell
powershell -ExecutionPolicy Bypass -File scripts\build_installer.ps1
```

Erzeugt `dist\ShopGrafiken\ShopGrafiken.exe` sowie den signier-/prüfbaren Installer unter `dist\installer\ShopGrafiken-Setup-<Version>.exe` samt `SHA256SUMS.txt`.

## Dokumentation & Release-Prozess

- **[Technische & fachliche Dokumentation](docs/DOKUMENTATION.md)** — Architektur, Template-Aufbau, PSD-Importer, Installer, Auto-Update-Ablauf und Build-Details.
- **[Änderungshistorie (CHANGELOG)](CHANGELOG.md)** — Übersicht aller veröffentlichten Versionen.
- **[Agenten-Leitfaden & Release-Runbook](AGENTS.md)** — Verbindliche Projektregeln und Ablauf, nach dem der KI-Assistent auf Aufforderung selbstständig neue Releases erstellt und ausrollt.

### Neues Update für alle Anwender ausrollen

Releases werden auf Aufforderung vom KI-Assistenten gemäß [AGENTS.md](AGENTS.md) (oder manuell per Tag-Push) durchgeführt:

1. Versionsnummer in `src/shop_grafiken/__init__.py` (`__version__`) und `pyproject.toml` (`version`) erhöhen (z. B. `0.3.0`) und `CHANGELOG.md` ergänzen.
2. Tests ausführen (`.\.venv\Scripts\pytest.exe -v`), Änderungen committen und auf `main` pushen.
3. Release-Tag setzen und pushen:
   ```powershell
   git tag -a v0.3.0 -m "Release v0.3.0"
   git push origin v0.3.0
   ```
   GitHub Actions (`.github/workflows/release.yml`) testet, baut `ShopGrafiken-Setup-0.3.0.exe` + `SHA256SUMS.txt` automatisch und veröffentlicht das Release — beim nächsten Start erhalten alle installierten Apps direkt den Update-Hinweis.

## Neue Photoshop-Vorlagen hinzufügen

```powershell
.\.venv\Scripts\python.exe tools\import_psd.py "Pfad\zur\neuen_vorlage.psd" --out templates
```
