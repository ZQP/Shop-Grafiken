# AGENTS.md — Hinweise für KI-Agenten in `ZQP/Shop-Grafiken`

Dieses Dokument beschreibt die Projektstruktur, verbindliche Regeln sowie das standardisierte Release-Verfahren, das du ausführst, wenn der Benutzer ein neues Release anfordert (z. B. *„Mach ein Release“*, *„Neue Version veröffentlichen“*).

## Projektüberblick

**ZQP Shop-Grafiken** ist eine eigenständige Windows-Desktopanwendung (PySide6 + PyMuPDF + OpenCV + Pillow + PyInstaller + Inno Setup), die aus der 1. Seite von Publikations-PDFs oder Cover-Bilddateien automatisch **1024×1024 px PNG-Shop-Grafiken** anhand kompilierter PSD-Vorlagen erzeugt — komplett ohne installiertes Adobe Photoshop.

Wichtige Pfade:
- `src/shop_grafiken/__init__.py` — zentrale Versionsnummer (`__version__`)
- `pyproject.toml` — Paketmetadaten und synchrone `version`
- `src/shop_grafiken/engine/` — PDF-/Bild-Import, 100-%-Skalierung, Perspektiv-/Bézier-Warp, Photoshop-Blend-Modes, Compositor
- `src/shop_grafiken/ui/` — Windows-GUI (`MainWindow`, `UpdateDialog`)
- `src/shop_grafiken/updater.py` — GitHub-Releases-Auto-Updater mit SHA-256-Prüfung
- `src/shop_grafiken/template_importer.py` & `tools/import_psd.py` — PSD-Template-Compiler
- `templates/` — kompilierte Vorlagen-Pakete (`template.json`, Layer-PNGs, `preview.png`)
- `assets/` — Anwendungs-Icons (`app_icon.ico`, `app_icon.png`, erzeugt via `tools/generate_icon.py`)
- `installer/ShopGrafiken.iss` & `scripts/build_installer.ps1` — Inno-Setup-6-Installer (`PrivilegesRequired=lowest`)
- `.github/workflows/release.yml` — automatische Build- & Release-Pipeline bei Tags `v*`
- `tests/` — automatisierte Tests (`pytest`)
- `docs/DOKUMENTATION.md` — ausführliche technische & fachliche Gesamtdokumentation

## Verbindliche Regeln

1. **Versions-Synchronität:** `__version__` in `src/shop_grafiken/__init__.py` und `version` in `pyproject.toml` müssen immer exakt identisch sein (wird durch `tests/test_updater.py::test_version_sync` geprüft).
2. **Öffentliches Repository:** Keine persönlichen Pfade (z. B. `C:\Users\...`), keine internen Netzlaufwerk-Pfade, keine Secrets/Tokens und keine Roh-`.psd`-Dateien committen.
3. **Git-Ausschlüsse beachten:** `.venv/`, `build/`, `dist/`, `output/` und `*.psd` werden nicht versioniert. Kompilierte Vorlagen unter `templates/` sowie `assets/` gehören dagegen ins Repo.
4. **Tests vor jedem Push:** Vor jedem Commit/Tag `.venv\Scripts\pytest.exe -v` ausführen.

## Eigenständiger Release-Prozess (auf Aufforderung des Benutzers)

Wenn der Benutzer dich auffordert, ein neues Release zu erstellen bzw. auszurollen:

1. **Änderungen seit dem letzten Tag prüfen:**
   ```powershell
   git describe --tags --abbrev=0
   git log <letzter_tag>..HEAD --oneline
   ```
   Die nächste SemVer-Version festlegen (vom Benutzer gewünschte Version oder z. B. Patch `v0.2.1` / Minor `v0.3.0`).
2. **Versionsnummer synchron erhöhen:**
   - `src/shop_grafiken/__init__.py`: `__version__ = "X.Y.Z"`
   - `pyproject.toml`: `version = "X.Y.Z"`
3. **`CHANGELOG.md` aktualisieren:**
   - Oben einen deutschen Abschnitt `## [X.Y.Z] - YYYY-MM-DD` mit den wesentlichen Neuerungen und Fixes ergänzen.
4. **Tests & Arbeitsbaum prüfen:**
   ```powershell
   .\.venv\Scripts\pytest.exe -v
   git status --short
   ```
   Bei fehlgeschlagenen Tests sofort abbrechen und beheben.
5. **Release-Commit erstellen & auf `main` pushen:**
   ```powershell
   git add src/shop_grafiken/__init__.py pyproject.toml CHANGELOG.md
   git commit -m "chore(release): prepare release vX.Y.Z"
   git push origin main
   ```
6. **Annotierten Tag setzen & pushen (triggert GitHub Actions):**
   ```powershell
   git tag -a vX.Y.Z -m "Release vX.Y.Z: <Kurzbeschreibung>"
   git push origin vX.Y.Z
   ```
7. **GitHub-Actions-Lauf überwachen & verifizieren:**
   ```powershell
   gh run list --repo ZQP/Shop-Grafiken --limit 3
   gh run watch <run_id> --repo ZQP/Shop-Grafiken --exit-status
   ```
8. **Veröffentlichtes Release & Release-Notes prüfen:**
   ```powershell
   gh release view vX.Y.Z --repo ZQP/Shop-Grafiken --json url,tagName,assets
   ```
   Sicherstellen, dass sowohl `ShopGrafiken-Setup-X.Y.Z.exe` als auch `SHA256SUMS.txt` angehängt sind. Optional den Release-Text sauber aus `CHANGELOG.md` setzen (`gh release edit vX.Y.Z --repo ZQP/Shop-Grafiken --notes ...`), damit der `UpdateDialog` der installierten Apps verständliche deutsche Hinweise anzeigt.
9. **Abschlussmeldung:** Dem Benutzer die Release-URL, die neue Versionsnummer und die wichtigsten Änderungen nennen.
