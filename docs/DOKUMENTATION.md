# Technische & Fachliche Dokumentation — ZQP Shop-Grafiken

Diese Dokumentation beschreibt den inneren Aufbau von **ZQP Shop-Grafiken**, die Verarbeitung von PDFs/Bildern und Photoshop-Vorlagen, das Windows-Packaging sowie den Update- und Release-Workflow.

---

## 1. Systemarchitektur

Die Anwendung arbeitet komplett **ohne Adobe Photoshop**. Alle `.psd`-Vorlagen werden einmalig durch den Template-Compiler in statische Grafik-Layer (`.png`) und Geometrie-/Verblendungs-Metadaten (`template.json`) überführt. Zur Laufzeit verarbeitet die Render-Engine beliebige neue PDFs oder Bilddateien in Sekundenbruchteilen.

```mermaid
flowchart LR
    IN["Eingabe\n(PDF Seite 1 oder Bild)"] --> L["Cover-Loader\n(pdf_loader.py:\nTrimBox/CropBox, CMYK→sRGB,\nEXIF & Alpha→Weiß)"]
    L --> S["100-%-Cover-Scaler\n(cover_scaler.py:\ncover / contain_bg / stretch)"]
    T["Template-Paket\n(templates/<id>/template.json)"] --> W
    S --> W["Perspektiv- & Warp-Engine\n(warp.py: 2× Supersampling,\nHomographie / 4×4-Bézier-Warp)"]
    W --> C["Ebenen-Compositor\n(compositor.py & blend.py:\nMasken + Multiply/Linear Burn)"]
    C --> OUT["Export\n1024×1024 px PNG\n(<Name>-<Suffix>.png)"]
```

### Modulübersicht (`src/shop_grafiken/`)

| Modul | Aufgabe |
| --- | --- |
| `__init__.py` | Definiert die zentrale Paketversion (`__version__`) |
| `paths.py` | Löst `templates/` und `assets/` sowohl im Dev-Modus als auch in der PyInstaller-`.exe` (`sys._MEIPASS` / EXE-Ordner) auf |
| `models.py` | Datenklassen (`TemplateSpec`, `SmartObjectSpec`, `LayerSpec`, `RenderOptions`, `PdfInfo`), Laden & Sortieren (`PREFERRED_TEMPLATE_ORDER`) |
| `engine/pdf_loader.py` | `inspect_cover_source` & `load_cover_source` für PDFs (PyMuPDF, TrimBox→CropBox, bis 4000 px) und Bilder (Pillow, EXIF-Korrektur, Alpha auf Weiß) |
| `engine/cover_scaler.py` | Skalierung auf exakt die Smart-Object-Pixelmaße (`cover`, `contain_bg` mit Median-Randfarbe, `stretch`) |
| `engine/warp.py` | Perspektivische Homographie (`cv2.warpPerspective`) und optionales 4×4-Bézier-Mesh (`cv2.remap` + Newton-Raphson) inkl. Premultiplied-Alpha-Downsampling |
| `engine/blend.py` | W3C/Adobe Porter-Duff-Alpha-Compositing mit `norm`, `mul `, `lbrn` (Linear Burn), `scrn`, `over`, `sLit` |
| `engine/compositor.py` | Setzt Hintergrund (`transparent` oder Hex-Farbe), `below_layers`, gewarptes/maskiertes Cover und `above_layers` zu `1024×1024` RGBA zusammen |
| `template_importer.py` | Liest `.psd`-Dateien über `psd-tools`, extrahiert Ebenen/Masken/Blend-Modes/Smart-Object-Geometrien und kalibriert gekrümmte Vorlagen via SIFT+RANSAC |
| `updater.py` | GitHub-Releases-Prüfung, Streaming-Download, SHA-256-Prüfung und Silent-Start des Installers |
| `ui/main_window.py` | PySide6-Hauptfenster (Drag & Drop, 2-spaltige Kachel-Auswahl, Live-Vorschau auf Schachbrett, asynchroner Export, Menü `Hilfe → Nach Updates suchen…`) |
| `ui/update_dialog.py` | Update-Dialog mit Release-Notes, Fortschrittsbalken und 1-Klick-Installation |
| `cli.py` | Kommandozeilen-Interface (`shop-grafiken-cli`) und `--cli`-Durchreichung über `ShopGrafiken.exe` |
| `app.py` | GUI-Einstiegspunkt, setzt Windows `AppUserModelID` (`ZQP.ShopGrafiken`), App-Icon und startet die automatische Update-Prüfung |

---

## 2. Vorlagen-System & PSD-Compiler

### Struktur eines Template-Pakets (`templates/<template_id>/`)

Jede Vorlage liegt als eigenständiger Ordner vor:
- `template.json` — Metadaten (`id`, `display_name`, `export_suffix`, `format_label`, `canvas_width`, `canvas_height`, `optional_bg_color`), `smart_object` (`width`, `height`, `quad`, optional `warp_mesh`, `blend_mode`, `opacity`, `mask_file`), sowie geordnete Listen `below_layers` und `above_layers`.
- `below_XX.png` / `above_XX.png` — statische Schatten-, Produkt- und Hand-Ebenen (1024×1024 RGBA, ohne eingerechnete Deckkraft — diese wird beim Compositing exakt gemäß `opacity` und `blend_mode` angewandt).
- `cover_mask.png` *(optional)* — Graustufen-Alphamaske für das Cover (z. B. damit Finger in `mockup-hand-magazin` das Cover sauber verdecken).
- `preview.png` — 256×256-Vorschaubild für die UI-Kacheln.

### Die 7 Standardvorlagen & ZQP-Exportnamen

| Vorlagen-ID | UI-Anzeige | Export-Dateiname | Smart-Object-Größe | Besonderheiten |
| --- | --- | --- | --- | --- |
| `mockup-flyer` | Flyer | `<Name>-Flyer.png` | `1179×2480` | 4-Eck-Perspektive |
| `mockup-hand-flyer` | Flyer (mit Hand) | `<Name>-Flyer-mit-Hand.png` | `1179×2480` | Hand-Gruppe über unterer linker Ecke |
| `mockup-magazin` | Magazin / Ratgeber | `<Name>-Magazin.png` | `576×785` | 4-Eck-Perspektive |
| `mockup-hand-magazin` | Magazin / Ratgeber (mit Hand) | `<Name>-Magazin-mit-Hand.png` | `576×785` | `Linear nachbelichten` (`lbrn`), `cover_mask.png`, SIFT+RANSAC-Kalibrierung |
| `mockup-tablet` | Tablet | `<Name>-Tablet.png` | `576×785` | Display-Schatten (`Multiply`) + Rahmen darüber |
| `mockup-hand-tablet` | Tablet (mit Hand) | `<Name>-Tablet-mit-Hand.png` | `2480×3507` | Display-Schatten, Rahmen & Hand-Gruppe darüber |
| `mockup-poster` | Poster / A4 | `<Name>-Poster.png` | `2480×3507` | Gerades Rechteck, Schatten darunter |

### Neue oder geänderte PSD-Vorlagen importieren & prüfen

1. Voraussetzung: Das Smart Object für das Cover enthält im Ebenennamen das Wort `COVER` (Groß-/Kleinschreibung egal).
2. Vorlage kompilieren:
   ```powershell
   .\.venv\Scripts\python.exe tools\import_psd.py "Pfad\zur\vorlage.psd" --out templates
   ```
3. Optional Pixelgenauigkeit gegen Photoshop prüfen:
   ```powershell
   .\.venv\Scripts\python.exe tools\verify_psd_fidelity.py --psd-dir "Pfad\zum\psd-ordner"
   ```
   Die Render-Engine reproduziert alle 7 Standardvorlagen mit einem mittleren Fehler (MAE über Weiß) von `0,48` bis `2,45` von `255` und einer Alpha-Abweichung von maximal `0,06 / 255`.

---

## 3. Anwendungs-Icon

Das App-Icon wird reproduzierbar über [`tools/generate_icon.py`](../tools/generate_icon.py) bei 1024×1024 px gerendert und nach `assets/app_icon.png` (256×256) sowie `assets/app_icon.ico` (Multigröße 16–256 px) exportiert:
- **Laufzeit (GUI):** `app.py` setzt unter Windows die `AppUserModelID` (`ZQP.ShopGrafiken`) sowie das Fenster-/Anwendungs-Icon.
- **Executable:** `ShopGrafiken.spec` bindet `assets/app_icon.ico` direkt in `ShopGrafiken.exe` ein.
- **Setup & Deinstallation:** `installer/ShopGrafiken.iss` verwendet `SetupIconFile` und `UninstallDisplayIcon`.

---

## 4. Windows-Installer & Build-Skripte

### PyInstaller-Bundle (`ShopGrafiken.spec` & `scripts/build_exe.ps1`)
- Erzeugt ein `onedir`-Bundle unter `dist\ShopGrafiken\ShopGrafiken.exe` (ohne Konsole).
- Unbenutzte Großmodule (`onnxruntime`, `pymupdf4llm`, `pymupdf_layout`, `matplotlib`, `tkinter`, `psd_tools`, `QtWebEngine*`, `QtQml`, `QtQuick`) werden explizit ausgeschlossen.
- `templates/` und `assets/` liegen direkt neben `ShopGrafiken.exe` (und zusätzlich im Bundle).
- Mit `-DistPath <Pfad>` lässt sich in ein beliebiges Staging-Verzeichnis bauen, auch wenn eine installierte/laufende App gerade geöffnet ist.

### Inno-Setup-Installer (`installer/ShopGrafiken.iss` & `scripts/build_installer.ps1`)
- **`PrivilegesRequired=lowest`:** Installation erfolgt pro Benutzer unter `%LOCALAPPDATA%\Programs\ZQP Shop-Grafiken` — es werden **keine Administratorrechte** und keine UAC-Abfrage benötigt (auch nicht bei automatischen Updates).
- **Feste `AppId` (`{7B6F4C1E-9C3D-4E57-A8D9-5C1F7E3B2A10}`):** Updates installieren nahtlos über bestehende Versionen hinweg.
- **`CloseApplications=force`:** Beendet ggf. noch offene Instanzen sauber während eines Updates.
- **`/AUTOUPDATE=1`:** Bei automatischen Updates wird der Installer mit `/SILENT /CLOSEAPPLICATIONS /SP- /AUTOUPDATE=1` gestartet; die `[Run]`-Sektion mit `Check: IsAutoUpdate` startet die aktualisierte Anwendung nach Abschluss direkt neu.
- `scripts/build_installer.ps1` erzeugt anschließend `dist\installer\ShopGrafiken-Setup-<Version>.exe` sowie `dist\installer\SHA256SUMS.txt`.

---

## 5. Auto-Update-Mechanismus

1. **Automatische Prüfung beim Start:** 700 ms nach Fensteraufbau startet `MainWindow` im Hintergrund `_UpdateCheckWorker` (`src/shop_grafiken/updater.py::check_for_update`), der `https://api.github.com/repos/ZQP/Shop-Grafiken/releases/latest` abfragt (Timeout 6 s; Netzwerkfehler im Auto-Modus werden still ignoriert, sodass die App offline problemlos startet).
2. **Versionsvergleich & Überspringen:** Erkennt die App ein höheres Release (ohne Draft/Prerelease) mit `*setup*.exe`, prüft sie über `QSettings("ZQP", "Shop-Grafiken")` (`skipped_version`), ob der Benutzer diese Version bereits übersprungen hat.
3. **Update-Dialog (`UpdateDialog`):** Zeigt alte & neue Version sowie die GitHub-Release-Notes.
   - **Jetzt aktualisieren:** Lädt die Setup-`.exe` in `%TEMP%\ZQP-ShopGrafiken-Updates\*.part` herunter (mit Live-Fortschritt in MB), lädt `SHA256SUMS.txt`, verifiziert den **SHA-256-Hash** (bei Abweichung wird die `.part`-Datei gelöscht und das Update abgebrochen), startet den Silent-Installer und beendet die laufende App sauber (`QApplication.quit()`).
   - **Später erinnern:** Schließt den Dialog; beim nächsten Start erscheint der Hinweis erneut.
   - **Diese Version überspringen:** Speichert die Versionsnummer in `QSettings`; erst bei einer noch neueren Version meldet sich die App wieder automatisch.
4. **Manuelle Prüfung:** Über **`Hilfe → Nach Updates suchen…`** wird jederzeit geprüft (unabhängig von übersprungenen Versionen, inkl. Rückmeldung falls bereits aktuell oder offline).

---

## 6. Release-Workflow (GitHub Actions & Agenten-Ablauf)

Bei jedem Push eines Git-Tags `v*` führt [`.github/workflows/release.yml`](../.github/workflows/release.yml) auf `windows-latest` automatisch aus:
1. Checkout & Python-Setup (`3.12`)
2. `pip install -e ".[dev]"` und `pytest -v`
3. `scripts/build_exe.ps1` + Headless-Smoke-Test (`ShopGrafiken.exe --smoke-test`)
4. `scripts/build_installer.ps1 -Version <Tag-Version> -SkipPyInstaller`
5. Veröffentlichung des GitHub Releases (`softprops/action-gh-release@v2`) mit `ShopGrafiken-Setup-<Version>.exe` und `SHA256SUMS.txt`.

Die vollständige Schritt-für-Schritt-Anleitung für KI-Agenten, um auf Zuruf neue Releases durchzuführen, ist in [`AGENTS.md`](../AGENTS.md) hinterlegt.
