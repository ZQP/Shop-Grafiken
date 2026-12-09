# Changelog

Alle wesentlichen Änderungen an **ZQP Shop-Grafiken** werden in dieser Datei dokumentiert.

## [0.2.0] - 2026-12-09

### Neu
- **Windows-Installer (Inno Setup 6):** Pro-Benutzer-Setup (`ShopGrafiken-Setup-0.2.0.exe`, `PrivilegesRequired=lowest` ohne Admin-Rechte) inkl. Startmenü- und optionalem Desktop-Symbol (`installer/ShopGrafiken.iss`, `scripts/build_installer.ps1`).
- **Automatisches In-App-Update:** Beim Programmstart und manuell über `Hilfe → Nach Updates suchen…` prüft die App im Hintergrund auf neue GitHub Releases, lädt den Installer herunter, prüft die SHA-256-Signatur gegen `SHA256SUMS.txt` und startet das Silent-Update inkl. automatischem Neustart (`src/shop_grafiken/updater.py`, `src/shop_grafiken/ui/update_dialog.py`).
- **Automatisierte Release-Pipeline:** GitHub Actions Workflow (`.github/workflows/release.yml`) für Tests, PyInstaller-Build, Smoke-Test, Inno-Setup-Erzeugung und GitHub-Release-Veröffentlichung bei Tags `v*`.
- **Anwendungs-Icon:** Eigenes ZQP-App-Icon (`assets/app_icon.ico`, `assets/app_icon.png`, Generator `tools/generate_icon.py`) für Fenster, Windows-Taskleiste, `.exe` und Installer.

### Verbessert
- Vorlagen-Reihenfolge angepasst: `Tablet` und `Tablet (mit Hand)` stehen nebeneinander, `Poster / A4` an letzter Stelle.
- Qt-Darstellung der Überschrift `3. Skalierung & Export-Einstellungen` korrigiert (`&&`-Escaping).
- `tools/verify_psd_fidelity.py` auf optionale CLI-Parameter umgestellt (keine fest hinterlegten lokalen Pfade).

## [0.1.0] - 2026-12-09

### Neu
- Eigenständige Windows-Desktopanwendung (`PySide6-Essentials`) ohne Photoshop-Abhängigkeit.
- Unterstützung für **PDF-Dateien** (Seite 1, CMYK→sRGB, automatischer `TrimBox`-Beschnitt) sowie **Bilddateien** (`.png`, `.jpg`, `.jpeg`, `.webp`, `.tif`, `.tiff`, `.bmp` inkl. EXIF-Drehung und Transparenz auf Weiß).
- 7 vorkompilierte ZQP-Vorlagen unter `templates/` (`mockup-flyer`, `mockup-hand-flyer`, `mockup-magazin`, `mockup-hand-magazin`, `mockup-tablet`, `mockup-hand-tablet`, `mockup-poster`) inkl. ZQP-Dateinamenskonvention (`-<Suffix>.png`).
- Drei Skalierungsmodi (`cover`, `contain_bg`, `stretch`) und wahlweise transparenter PNG-Export (Standard) oder `#FCFAF8`-Hintergrund in exakt `1024×1024` px.
- PSD-Template-Compiler (`tools/import_psd.py`) mit SIFT+RANSAC-Kalibrierung für `mockup-hand-magazin` sowie 4×4-Bézier-Warp- und Photoshop-Blend-Mode-Engine (`Normal`, `Multiply`, `Linear Burn`, `Screen`, `Overlay`, `Soft Light`).
- Kommandozeilen-Werkzeug `shop-grafiken-cli` und PyInstaller-Build (`ShopGrafiken.spec`, `scripts/build_exe.ps1`).
