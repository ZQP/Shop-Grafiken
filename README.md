# ZQP Shop-Grafiken

Eigenständiges Windows-Desktopprogramm zur automatisierten Erstellung von **1024×1024 px PNG-Shop-Grafiken** aus der 1. Seite von Publikations-PDFs oder fertigen Cover-Bilddateien auf Basis der ZQP-Mockup-Vorlagen — komplett **ohne installiertes Adobe Photoshop**.

## Funktionen

- **PDF- und Bild-Eingabe:** Verarbeitet Seite 1 von PDF-Dateien (inkl. CMYK→sRGB-Konvertierung und automatischem `TrimBox`-Beschnitt bei Druck-PDFs) sowie gängige Bildformate (`.png`, `.jpg`, `.jpeg`, `.webp`, `.tif`, `.tiff`, `.bmp`) per Drag & Drop oder Dateiauswahl.
- **7 kompilierte ZQP-Vorlagen (ohne Photoshop):**
  - `mockup-flyer` → `<Name>-Flyer.png` (`DIN lang`)
  - `mockup-hand-flyer` → `<Name>-Flyer-mit-Hand.png` (`DIN lang`)
  - `mockup-magazin` → `<Name>-Magazin.png` (`Magazin`)
  - `mockup-hand-magazin` → `<Name>-Magazin-mit-Hand.png` (`Magazin`, inkl. `Linear nachbelichten` & Handmaske)
  - `mockup-poster` → `<Name>-Poster.png` (`DIN A4`)
  - `mockup-tablet` → `<Name>-Tablet.png` (`Magazin / Tablet`)
  - `mockup-hand-tablet` → `<Name>-Tablet-mit-Hand.png` (`DIN A4`)
- **Drei Skalierungsmodi für 100-%-Füllung:**
  1. `100 % füllen (proportional)` *(Standard)* — skaliert proportional bis 100 % der Fläche gefüllt sind (zentrierter Beschnitt ohne Verzerrung und ohne weiße Ränder).
  2. `Einpassen + Randfarbe automatisch` — passt das vollständige Cover unbeschnitten ein und ergänzt überstehende Ränder automatisch in der Randfarbe des Covers (z. B. für DIN-lang-Flyer im Tablet-Mockup).
  3. `100 % einpassen (strecken)` — streckt exakt auf die Smart-Object-Abmessungen.
- **Export:** Immer exakt **1024×1024 px PNG**, wahlweise **transparent** (Standard) oder mit hellem Hintergrund (`#FCFAF8`).

## Windows-Programm starten & bauen

Nach dem Build liegt die eigenständige Windows-Anwendung unter:

```text
dist\ShopGrafiken\ShopGrafiken.exe
```

Der Ordner `dist\ShopGrafiken\` kann auf jeden Windows-PC kopiert werden (keine Python- oder Photoshop-Installation nötig). Der darin enthaltene Ordner `templates\` bleibt direkt austausch- und erweiterbar.

Build selbst neu erzeugen:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\build_exe.ps1
```

## Entwicklung & CLI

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

## Neue Photoshop-Vorlagen hinzufügen

Neue `.psd`-Vorlagen lassen sich einmalig mit dem Template-Compiler in das `templates\`-Format überführen:

```powershell
.\.venv\Scripts\python.exe tools\import_psd.py "Pfad\zur\neuen_vorlage.psd" --out templates
```
