# ZQP Shop-Grafiken

Eigenständiges Windows-Desktopprogramm zur automatisierten Erstellung von **1024×1024 px PNG-Shop-Grafiken** aus der 1. Seite von Publikations-PDFs auf Basis der ZQP-Mockup-Vorlagen — komplett ohne Adobe Photoshop.

## Ziel & Workflow

1. **PDF auswählen:** Beliebige PDF-Datei einer neuen Schrift laden (Drag & Drop oder Dateidialog).
2. **Vorlagen wählen:** Gewünschte Mockup-Vorlagen per Vorschau-Kacheln auswählen.
3. **Automatisch skalieren & einpassen:** Seite 1 wird hochauflösend gerendert, automatisch so skaliert, dass sie **100 % der Smart-Object-Fläche** ausfüllt (ohne weiße Ränder), perspektivisch bzw. per Bézier-Warp verformt und mit den Schatten-, Licht- und Maskenebenen der Vorlage verblendet.
4. **Exportieren:** Ausgabe als **1024×1024 px PNG**.

## Analysierte PSD-Vorlagen

| Vorlage | Smart-Object-Größe | Transformation & Besonderheiten |
| --- | --- | --- |
| `mockup-poster_1024x1024px` | `2480×3507` (DIN A4) | Gerades Rechteck, Schatten darunter |
| `mockup-tablet_1024x1024px` | `576×785` (~1:1,363) | Gerades Rechteck, Tablet-Korpus + Display-Schatten (`Multiply`) darüber |
| `mockup-hand-tablet_1024x1024` | `2480×3507` (DIN A4) | Gerades Rechteck, Tablet- & Display-Schatten + Hand-Gruppe darüber |
| `mockup-flyer_1024x1024px` | `1179×2480` (DIN lang) | 4-Eck-Perspektive (`nonAffineTransform`), Schatten & Flyer-Korpus darunter |
| `mockup-hand-flyer_1024x1024px` | `1179×2480` (DIN lang) | Wie `mockup-flyer`, zusätzlich Hand-Gruppe über der unteren linken Ecke |
| `mockup-magazin_1024x1024px` | `576×785` (~1:1,363) | 4-Eck-Perspektive (`nonAffineTransform`), Schatten & Magazin-Korpus darunter |
| `mockup-hand-magazin_1024x1024` | `576×785` (~1:1,363) | 4×4-Bézier-Warp (`warpCustom`), Füllmethode `Linear nachbelichten` (`lbrn`), Ebenenmaske für Hand/Finger |

## Geplante Projektstruktur

```text
Shop-Grafiken/
├── pyproject.toml
├── README.md
├── src/shop_grafiken/
│   ├── engine/        # PDF-Renderer, 100%-Cover-Scaler, Perspektiv-/Warp-Compositor
│   ├── ui/            # PySide6 Windows-Oberfläche
│   └── template_importer.py
├── tools/             # PSD-Template-Compiler (einmalige Konvertierung in Template-Pakete)
├── templates/         # Kompilierte Vorlagen-Pakete (ohne Photoshop nutzbar)
└── tests/             # Automatisierte Tests (pytest)
```
