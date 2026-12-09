"""Hauptfenster der Windows-Anwendung ZQP Shop-Grafiken."""

from __future__ import annotations

import os
from pathlib import Path

import numpy as np
from PIL import Image
from PySide6.QtCore import QObject, QSettings, Qt, QThread, QTimer, Signal
from PySide6.QtGui import QAction, QColor, QDragEnterEvent, QDropEvent, QImage, QPainter, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from shop_grafiken import __version__
from shop_grafiken.cli import build_output_filename
from shop_grafiken.engine.compositor import render_cover_image
from shop_grafiken.engine.pdf_loader import (
    inspect_cover_source,
    is_supported_input,
    load_cover_source,
)
from shop_grafiken.models import PdfInfo, RenderOptions, TemplateSpec, discover_templates
from shop_grafiken.paths import get_templates_dir
from shop_grafiken.ui.update_dialog import UpdateDialog
from shop_grafiken.updater import UpdateInfo, check_for_update


def _pil_to_qpixmap(img: Image.Image) -> QPixmap:
    rgba = img.convert("RGBA")
    data = rgba.tobytes("raw", "RGBA")
    qimg = QImage(data, rgba.width, rgba.height, rgba.width * 4, QImage.Format.Format_RGBA8888)
    return QPixmap.fromImage(qimg.copy())


def _rgb_array_to_qpixmap(arr: np.ndarray, max_size: int = 96) -> QPixmap:
    img = Image.fromarray(arr, mode="RGB")
    img.thumbnail((max_size, max_size), Image.Resampling.LANCZOS)
    return _pil_to_qpixmap(img)


class _PreviewWorker(QObject):
    """Rendert die Live-Vorschau im Hintergrund-Thread."""

    finished = Signal(int, QPixmap)
    failed = Signal(int, str)

    def __init__(
        self,
        request_id: int,
        cover_rgb: np.ndarray,
        template: TemplateSpec,
        options: RenderOptions,
    ) -> None:
        super().__init__()
        self.request_id = request_id
        self.cover_rgb = cover_rgb
        self.template = template
        self.options = options

    def run(self) -> None:
        try:
            img = render_cover_image(self.cover_rgb, self.template, self.options)
            self.finished.emit(self.request_id, _pil_to_qpixmap(img))
        except Exception as exc:
            self.failed.emit(self.request_id, str(exc))


class _ExportWorker(QObject):
    """Exportiert alle ausgewählten Vorlagen im Hintergrund-Thread."""

    progress = Signal(int, int, str)
    finished = Signal(list)
    failed = Signal(str)

    def __init__(
        self,
        pdf_stem: str,
        cover_rgb: np.ndarray,
        templates: list[TemplateSpec],
        out_dir: Path,
        options: RenderOptions,
    ) -> None:
        super().__init__()
        self.pdf_stem = pdf_stem
        self.cover_rgb = cover_rgb
        self.templates = templates
        self.out_dir = out_dir
        self.options = options

    def run(self) -> None:
        try:
            self.out_dir.mkdir(parents=True, exist_ok=True)
            total = len(self.templates)
            written: list[str] = []
            for idx, tpl in enumerate(self.templates, start=1):
                self.progress.emit(idx - 1, total, f"Rendere {tpl.display_name}…")
                image = render_cover_image(self.cover_rgb, tpl, self.options)
                out_path = self.out_dir / build_output_filename(self.pdf_stem, tpl)
                image.save(out_path, format="PNG", optimize=True)
                written.append(str(out_path))
                self.progress.emit(idx, total, f"Gespeichert: {out_path.name}")
            self.finished.emit(written)
        except Exception as exc:
            self.failed.emit(str(exc))


class _UpdateCheckWorker(QObject):
    """Prüft im Hintergrund auf eine neuere Version über GitHub Releases."""

    update_found = Signal(object, bool)
    up_to_date = Signal(bool)
    failed = Signal(str, bool)

    def __init__(self, manual: bool) -> None:
        super().__init__()
        self.manual = manual

    def run(self) -> None:
        try:
            info = check_for_update(__version__)
        except Exception as exc:
            self.failed.emit(str(exc), self.manual)
            return
        if info is not None:
            self.update_found.emit(info, self.manual)
        else:
            self.up_to_date.emit(self.manual)


class CheckerboardPreviewWidget(QWidget):
    """Zeigt ein 1024x1024-Bild mit Schachbrett-Hintergrund bei Transparenz."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._pixmap: QPixmap | None = None
        self.setPlaceholder = "PDF oder Bilddatei laden und Vorlage anklicken,\num die 1024×1024-Vorschau zu sehen."
        self._placeholder = self.setPlaceholder
        self.setMinimumSize(460, 460)

    def set_pixmap(self, pixmap: QPixmap | None) -> None:
        self._pixmap = pixmap
        self.update()

    def set_placeholder(self, text: str) -> None:
        self._placeholder = text
        self._pixmap = None
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

        rect = self.rect().adjusted(8, 8, -8, -8)
        side = min(rect.width(), rect.height())
        if side <= 20:
            return
        square = rect.adjusted(
            (rect.width() - side) // 2,
            (rect.height() - side) // 2,
            -(rect.width() - side + 1) // 2,
            -(rect.height() - side + 1) // 2,
        )

        # Schachbrett für Transparenz
        tile = 16
        c_light = QColor(248, 249, 251)
        c_dark = QColor(231, 234, 240)
        painter.save()
        painter.setClipRect(square)
        for y in range(square.top(), square.bottom() + 1, tile):
            for x in range(square.left(), square.right() + 1, tile):
                even = ((x - square.left()) // tile + (y - square.top()) // tile) % 2 == 0
                painter.fillRect(x, y, tile, tile, c_light if even else c_dark)
        if self._pixmap is not None and not self._pixmap.isNull():
            scaled = self._pixmap.scaled(
                square.size(),
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            px = square.left() + (square.width() - scaled.width()) // 2
            py = square.top() + (square.height() - scaled.height()) // 2
            painter.drawPixmap(px, py, scaled)
        else:
            painter.setPen(QColor(100, 110, 125))
            painter.drawText(square, Qt.AlignmentFlag.AlignCenter, self._placeholder)
        painter.restore()

        painter.setPen(QColor(205, 212, 222))
        painter.drawRect(square)


class TemplateCard(QFrame):
    """Auswahl-Kachel für eine einzelne Mockup-Vorlage."""

    toggled = Signal(str, bool)
    focused = Signal(str)

    def __init__(self, template: TemplateSpec, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.template = template
        self._is_focused = False
        self.setFrameShape(QFrame.Shape.StyledPanel)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(10)

        self.checkbox = QCheckBox()
        self.checkbox.toggled.connect(lambda checked: self.toggled.emit(self.template.id, checked))
        layout.addWidget(self.checkbox)

        thumb_label = QLabel()
        thumb_label.setFixedSize(56, 56)
        thumb_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        if template.preview_path.is_file():
            pix = QPixmap(str(template.preview_path))
            thumb_label.setPixmap(
                pix.scaled(54, 54, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            )
        layout.addWidget(thumb_label)

        text_col = QVBoxLayout()
        text_col.setSpacing(2)
        title = QLabel(template.display_name)
        title.setStyleSheet("font-weight: 600; font-size: 13px; color: #1b2430;")
        subtitle = QLabel(f"{template.format_label} · -{template.export_suffix}.png")
        subtitle.setStyleSheet("font-size: 11px; color: #5f6c7b;")
        text_col.addWidget(title)
        text_col.addWidget(subtitle)
        layout.addLayout(text_col, 1)

        self._update_style()

    def set_focused(self, value: bool) -> None:
        self._is_focused = value
        self._update_style()

    def _update_style(self) -> None:
        border = "#1e66f5" if self._is_focused else "#d8dee9"
        bg = "#eef4ff" if self._is_focused else "#ffffff"
        self.setStyleSheet(
            f"TemplateCard {{ background: {bg}; border: 1.5px solid {border}; border-radius: 8px; }}"
        )

    def mousePressEvent(self, event) -> None:  # noqa: N802
        self.focused.emit(self.template.id)
        super().mousePressEvent(event)


class MainWindow(QMainWindow):
    """Hauptfenster für die PDF-zu-1024x1024-PNG-Generierung."""

    def __init__(
        self,
        templates_dir: Path | None = None,
        auto_check_updates: bool = True,
    ) -> None:
        super().__init__()
        self.setWindowTitle(
            f"ZQP Shop-Grafiken v{__version__} — 1024×1024 Mockup-Generator"
        )
        self.setMinimumSize(1120, 740)
        self.setAcceptDrops(True)

        self._templates_dir = templates_dir or get_templates_dir()
        self._templates = discover_templates(self._templates_dir)
        self._cards: dict[str, TemplateCard] = {}
        self._focused_template_id: str | None = (
            self._templates[0].id if self._templates else None
        )

        self._pdf_info: PdfInfo | None = None
        self._cover_rgb: np.ndarray | None = None
        self._last_export_dir: Path | None = None

        self._preview_req_id = 0
        self._preview_thread: QThread | None = None
        self._preview_worker: _PreviewWorker | None = None
        self._export_thread: QThread | None = None
        self._export_worker: _ExportWorker | None = None
        self._update_thread: QThread | None = None
        self._update_worker: _UpdateCheckWorker | None = None

        self._preview_timer = QTimer(self)
        self._preview_timer.setSingleShot(True)
        self._preview_timer.setInterval(80)
        self._preview_timer.timeout.connect(self._start_preview_render)

        self._build_menu()
        self._build_ui()
        self._apply_stylesheet()
        if self._focused_template_id:
            self._focus_template(self._focused_template_id)

        if auto_check_updates:
            QTimer.singleShot(700, lambda: self.check_updates(manual=False))

    def _build_menu(self) -> None:
        help_menu = self.menuBar().addMenu("Hilfe")
        act_update = QAction("Nach Updates suchen…", self)
        act_update.triggered.connect(lambda: self.check_updates(manual=True))
        act_about = QAction("Über ZQP Shop-Grafiken", self)
        act_about.triggered.connect(self._show_about_dialog)
        help_menu.addAction(act_update)
        help_menu.addSeparator()
        help_menu.addAction(act_about)

    def _show_about_dialog(self) -> None:
        QMessageBox.about(
            self,
            "Über ZQP Shop-Grafiken",
            f"<b>ZQP Shop-Grafiken</b><br>"
            f"Version {__version__}<br><br>"
            "Automatische Erstellung von 1024×1024-PNG-Mockups aus PDF-Covern "
            "und Bilddateien ohne Photoshop.",
        )

    def _apply_stylesheet(self) -> None:
        self.setStyleSheet(
            """
            QMainWindow { background-color: #f5f7fa; }
            QGroupBox {
                font-weight: 600;
                font-size: 13px;
                color: #1f2937;
                background-color: #ffffff;
                border: 1px solid #dce2ec;
                border-radius: 10px;
                margin-top: 10px;
                padding: 12px 10px 10px 10px;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 12px;
                padding: 0 6px;
                background-color: #ffffff;
            }
            QPushButton {
                background-color: #ffffff;
                border: 1px solid #cbd5e1;
                border-radius: 6px;
                padding: 6px 12px;
                font-size: 12px;
                color: #1e293b;
            }
            QPushButton:hover { background-color: #f1f5f9; border-color: #94a3b8; }
            QPushButton#primaryBtn {
                background-color: #1e66f5;
                border-color: #1e66f5;
                color: #ffffff;
                font-weight: 600;
                font-size: 14px;
                padding: 10px 18px;
            }
            QPushButton#primaryBtn:hover { background-color: #1554d1; }
            QPushButton#primaryBtn:disabled { background-color: #94a3b8; border-color: #94a3b8; }
            """
        )

    def _build_ui(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        root_layout = QHBoxLayout(central)
        root_layout.setContentsMargins(14, 14, 14, 14)
        root_layout.setSpacing(14)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        root_layout.addWidget(splitter)

        # Linke Spalte: PDF + Vorlagen + Optionen
        left_widget = QWidget()
        left_layout = QVBoxLayout(left_widget)
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.setSpacing(10)

        left_layout.addWidget(self._build_pdf_group())
        left_layout.addWidget(self._build_templates_group(), 1)
        left_layout.addWidget(self._build_options_group())

        # Rechte Spalte: Live-Vorschau + Export
        right_widget = QWidget()
        right_layout = QVBoxLayout(right_widget)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(10)

        right_layout.addWidget(self._build_preview_group(), 1)
        right_layout.addWidget(self._build_export_group())

        splitter.addWidget(left_widget)
        splitter.addWidget(right_widget)
        splitter.setStretchFactor(0, 5)
        splitter.setStretchFactor(1, 5)

    def _build_pdf_group(self) -> QGroupBox:
        box = QGroupBox("1. PDF oder Bilddatei laden")
        layout = QHBoxLayout(box)
        layout.setSpacing(12)

        self.pdf_thumb = QLabel("PDF /\nBild")
        self.pdf_thumb.setFixedSize(72, 92)
        self.pdf_thumb.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.pdf_thumb.setStyleSheet(
            "background: #f8fafc; border: 1.5px dashed #94a3b8; border-radius: 6px; color: #64748b;"
        )
        layout.addWidget(self.pdf_thumb)

        info_col = QVBoxLayout()
        info_col.setSpacing(6)
        self.pdf_name_label = QLabel(
            "PDF oder Bild (JPG/PNG/WEBP/TIF) hierher ziehen oder auswählen…"
        )
        self.pdf_name_label.setWordWrap(True)
        self.pdf_name_label.setStyleSheet("font-weight: 600; color: #1e293b;")
        self.pdf_meta_label = QLabel("Noch keine Datei geladen.")
        self.pdf_meta_label.setStyleSheet("font-size: 12px; color: #475569;")

        btn_row = QHBoxLayout()
        self.btn_choose_pdf = QPushButton("Datei auswählen…")
        self.btn_choose_pdf.clicked.connect(self._choose_pdf_dialog)
        btn_row.addWidget(self.btn_choose_pdf)
        btn_row.addStretch(1)

        info_col.addWidget(self.pdf_name_label)
        info_col.addWidget(self.pdf_meta_label)
        info_col.addLayout(btn_row)
        layout.addLayout(info_col, 1)
        return box

    def _build_templates_group(self) -> QGroupBox:
        box = QGroupBox("2. Mockup-Vorlagen auswählen")
        layout = QVBoxLayout(box)
        layout.setSpacing(8)

        toolbar = QHBoxLayout()
        btn_all = QPushButton("Alle")
        btn_all.clicked.connect(lambda: self._set_all_checked(True))
        btn_none = QPushButton("Keine")
        btn_none.clicked.connect(lambda: self._set_all_checked(False))
        btn_match = QPushButton("Passend zum PDF-Format")
        btn_match.clicked.connect(self._select_matching_templates)
        toolbar.addWidget(btn_all)
        toolbar.addWidget(btn_none)
        toolbar.addWidget(btn_match)
        toolbar.addStretch(1)
        self.selection_count_label = QLabel("0 ausgewählt")
        self.selection_count_label.setStyleSheet("font-size: 12px; color: #475569;")
        toolbar.addWidget(self.selection_count_label)
        layout.addLayout(toolbar)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        container = QWidget()
        grid = QGridLayout(container)
        grid.setContentsMargins(2, 2, 2, 2)
        grid.setSpacing(8)

        for idx, tpl in enumerate(self._templates):
            card = TemplateCard(tpl)
            card.toggled.connect(self._on_template_toggled)
            card.focused.connect(self._focus_template)
            if tpl.id in ("mockup-hand-magazin", "mockup-magazin", "mockup-hand-tablet"):
                card.checkbox.setChecked(True)
            self._cards[tpl.id] = card
            grid.addWidget(card, idx // 2, idx % 2)
        grid.setRowStretch((len(self._templates) + 1) // 2, 1)
        scroll.setWidget(container)
        layout.addWidget(scroll, 1)
        self._update_selection_count()
        return box

    def _build_options_group(self) -> QGroupBox:
        box = QGroupBox("3. Skalierung && Export-Einstellungen")
        grid = QGridLayout(box)
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(8)

        grid.addWidget(QLabel("Cover-Skalierung:"), 0, 0)
        self.scale_combo = QComboBox()
        self.scale_combo.addItem("100 % füllen (proportional, Standard)", "cover")
        self.scale_combo.addItem("Einpassen + Randfarbe automatisch", "contain_bg")
        self.scale_combo.addItem("100 % einpassen (strecken)", "stretch")
        self.scale_combo.currentIndexChanged.connect(self._schedule_preview)
        grid.addWidget(self.scale_combo, 0, 1, 1, 2)

        grid.addWidget(QLabel("Hintergrund:"), 1, 0)
        self.bg_combo = QComboBox()
        self.bg_combo.addItem("Transparent (PNG)", None)
        self.bg_combo.addItem("Hellgrau (#FCFAF8)", "#FCFAF8")
        self.bg_combo.currentIndexChanged.connect(self._schedule_preview)
        grid.addWidget(self.bg_combo, 1, 1, 1, 2)

        self.trimbox_check = QCheckBox("Druckbeschnitt (TrimBox) automatisch anwenden")
        self.trimbox_check.setChecked(True)
        self.trimbox_check.toggled.connect(self._reload_current_pdf)
        grid.addWidget(self.trimbox_check, 2, 0, 1, 3)

        grid.addWidget(QLabel("Zielordner:"), 3, 0)
        self.out_dir_edit = QLineEdit()
        self.out_dir_edit.setPlaceholderText("Standard: Ordner der geladenen Quelldatei")
        btn_browse = QPushButton("Durchsuchen…")
        btn_browse.clicked.connect(self._choose_out_dir)
        grid.addWidget(self.out_dir_edit, 3, 1)
        grid.addWidget(btn_browse, 3, 2)
        return box

    def _build_preview_group(self) -> QGroupBox:
        box = QGroupBox("Live-Vorschau (1024 × 1024 px)")
        layout = QVBoxLayout(box)
        self.preview_title = QLabel("Vorlage: —")
        self.preview_title.setStyleSheet("font-size: 12px; color: #475569;")
        layout.addWidget(self.preview_title)

        self.preview_widget = CheckerboardPreviewWidget()
        layout.addWidget(self.preview_widget, 1)
        return box

    def _build_export_group(self) -> QGroupBox:
        box = QGroupBox("4. PNG-Export")
        layout = QVBoxLayout(box)
        layout.setSpacing(8)

        self.progress_bar = QProgressBar()
        self.progress_bar.setValue(0)
        self.status_label = QLabel("Bereit.")
        self.status_label.setStyleSheet("font-size: 12px; color: #475569;")

        btn_row = QHBoxLayout()
        self.btn_export = QPushButton("1024×1024 PNGs exportieren")
        self.btn_export.setObjectName("primaryBtn")
        self.btn_export.setEnabled(False)
        self.btn_export.clicked.connect(self._start_export)

        self.btn_open_folder = QPushButton("Ausgabeordner öffnen")
        self.btn_open_folder.setEnabled(False)
        self.btn_open_folder.clicked.connect(self._open_export_folder)

        btn_row.addWidget(self.btn_export, 1)
        btn_row.addWidget(self.btn_open_folder)

        layout.addWidget(self.progress_bar)
        layout.addWidget(self.status_label)
        layout.addLayout(btn_row)
        return box

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:  # noqa: N802
        if event.mimeData().hasUrls():
            for url in event.mimeData().urls():
                if is_supported_input(Path(url.toLocalFile())):
                    event.acceptProposedAction()
                    return
        event.ignore()

    def dropEvent(self, event: QDropEvent) -> None:  # noqa: N802
        for url in event.mimeData().urls():
            local = Path(url.toLocalFile())
            if is_supported_input(local) and local.is_file():
                self.load_pdf(local)
                event.acceptProposedAction()
                return

    def _choose_pdf_dialog(self) -> None:
        start_dir = str(self._pdf_info.path.parent) if self._pdf_info else str(Path.home())
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "PDF- oder Bilddatei auswählen",
            start_dir,
            "PDF & Bilddateien (*.pdf *.png *.jpg *.jpeg *.webp *.tif *.tiff *.bmp);;"
            "PDF-Dateien (*.pdf);;"
            "Bilddateien (*.png *.jpg *.jpeg *.webp *.tif *.tiff *.bmp)",
        )
        if file_path:
            self.load_pdf(Path(file_path))

    def _choose_out_dir(self) -> None:
        start_dir = self.out_dir_edit.text().strip() or (
            str(self._pdf_info.path.parent) if self._pdf_info else str(Path.home())
        )
        chosen = QFileDialog.getExistingDirectory(self, "Zielordner auswählen", start_dir)
        if chosen:
            self.out_dir_edit.setText(chosen)

    def load_source(self, source_path: Path) -> None:
        """Lädt Seite 1 eines PDFs oder eine Bilddatei und aktualisiert Vorschau."""
        self.load_pdf(source_path)

    def load_pdf(self, pdf_path: Path) -> None:
        """Lädt Seite 1 eines PDFs oder eine Bilddatei und aktualisiert Vorschau."""
        try:
            use_trim = self.trimbox_check.isChecked()
            info = inspect_cover_source(pdf_path, use_trimbox=use_trim)
            cover = load_cover_source(pdf_path, use_trimbox=use_trim)
        except Exception as exc:
            QMessageBox.critical(
                self,
                "Datei konnte nicht geladen werden",
                f"Die Datei '{pdf_path.name}' konnte nicht verarbeitet werden:\n{exc}",
            )
            return

        self._pdf_info = info
        self._cover_rgb = cover
        self.pdf_name_label.setText(info.path.name)
        is_pdf = info.source_kind == "pdf"
        self.trimbox_check.setEnabled(is_pdf)
        if is_pdf:
            trim_hint = " · TrimBox aktiv" if (info.has_trimbox and use_trim) else ""
            self.pdf_meta_label.setText(
                f"{info.format_label} ({info.width_mm:.0f}×{info.height_mm:.0f} mm) · "
                f"{info.page_count} Seite(n){trim_hint}"
            )
        else:
            self.pdf_meta_label.setText(f"{info.format_label} · Bildquelle")
        self.pdf_thumb.setPixmap(_rgb_array_to_qpixmap(cover, max_size=88))
        if not self.out_dir_edit.text().strip():
            self.out_dir_edit.setText(str(info.path.parent))
        self._update_export_button()
        self._schedule_preview()

    def _reload_current_pdf(self) -> None:
        if self._pdf_info is not None:
            self.load_pdf(self._pdf_info.path)

    def _on_template_toggled(self, template_id: str, checked: bool) -> None:
        self._update_selection_count()
        self._update_export_button()
        if checked:
            self._focus_template(template_id)

    def _focus_template(self, template_id: str) -> None:
        self._focused_template_id = template_id
        for tid, card in self._cards.items():
            card.set_focused(tid == template_id)
        tpl = self._get_template(template_id)
        if tpl:
            self.preview_title.setText(
                f"Vorlage: {tpl.display_name} ({tpl.format_label}) · "
                f"Smart Object {tpl.smart_object.width}×{tpl.smart_object.height}"
            )
        self._schedule_preview()

    def _get_template(self, template_id: str | None) -> TemplateSpec | None:
        if not template_id:
            return None
        for tpl in self._templates:
            if tpl.id == template_id:
                return tpl
        return None

    def _selected_templates(self) -> list[TemplateSpec]:
        return [
            tpl
            for tpl in self._templates
            if tpl.id in self._cards and self._cards[tpl.id].checkbox.isChecked()
        ]

    def _set_all_checked(self, checked: bool) -> None:
        for card in self._cards.values():
            card.checkbox.blockSignals(True)
            card.checkbox.setChecked(checked)
            card.checkbox.blockSignals(False)
        self._update_selection_count()
        self._update_export_button()

    def _select_matching_templates(self) -> None:
        if self._pdf_info is None:
            return
        ratio = self._pdf_info.aspect_ratio
        for tpl in self._templates:
            match = abs(tpl.aspect_ratio - ratio) <= 0.14 or "tablet" in tpl.id
            card = self._cards[tpl.id]
            card.checkbox.blockSignals(True)
            card.checkbox.setChecked(match)
            card.checkbox.blockSignals(False)
        self._update_selection_count()
        self._update_export_button()

    def _update_selection_count(self) -> None:
        count = len(self._selected_templates())
        self.selection_count_label.setText(f"{count} ausgewählt")

    def _update_export_button(self) -> None:
        ready = (
            self._cover_rgb is not None
            and len(self._selected_templates()) > 0
            and self._export_thread is None
        )
        self.btn_export.setEnabled(ready)

    def current_options(self) -> RenderOptions:
        return RenderOptions(
            scale_mode=str(self.scale_combo.currentData() or "cover"),
            use_trimbox=self.trimbox_check.isChecked(),
            background_color=self.bg_combo.currentData(),
        )

    def _schedule_preview(self) -> None:
        if self._cover_rgb is None or self._focused_template_id is None:
            return
        self._preview_timer.start()

    def _start_preview_render(self) -> None:
        if self._cover_rgb is None:
            return
        tpl = self._get_template(self._focused_template_id)
        if tpl is None:
            return
        self._preview_req_id += 1
        req_id = self._preview_req_id
        self.status_label.setText(f"Aktualisiere Vorschau: {tpl.display_name}…")

        thread = QThread(self)
        worker = _PreviewWorker(req_id, self._cover_rgb, tpl, self.current_options())
        worker.moveToThread(thread)
        thread.started.connect(worker.run)
        worker.finished.connect(self._on_preview_finished)
        worker.failed.connect(self._on_preview_failed)
        worker.finished.connect(thread.quit)
        worker.failed.connect(thread.quit)
        thread.finished.connect(worker.deleteLater)
        thread.finished.connect(thread.deleteLater)
        self._preview_thread = thread
        self._preview_worker = worker
        thread.start()

    def _on_preview_finished(self, req_id: int, pixmap: QPixmap) -> None:
        if req_id == self._preview_req_id:
            self.preview_widget.set_pixmap(pixmap)
            self.status_label.setText("Vorschau aktualisiert.")

    def _on_preview_failed(self, req_id: int, message: str) -> None:
        if req_id == self._preview_req_id:
            self.status_label.setText(f"Vorschau-Fehler: {message}")

    def _start_export(self) -> None:
        if self._cover_rgb is None or self._pdf_info is None:
            return
        selected = self._selected_templates()
        if not selected:
            QMessageBox.warning(
                self, "Keine Vorlage gewählt", "Bitte wähle mindestens eine Mockup-Vorlage aus."
            )
            return

        out_dir_text = self.out_dir_edit.text().strip()
        out_dir = Path(out_dir_text) if out_dir_text else self._pdf_info.path.parent
        self._last_export_dir = out_dir

        self.btn_export.setEnabled(False)
        self.progress_bar.setMaximum(len(selected))
        self.progress_bar.setValue(0)

        thread = QThread(self)
        worker = _ExportWorker(
            self._pdf_info.path.stem,
            self._cover_rgb,
            selected,
            out_dir,
            self.current_options(),
        )
        worker.moveToThread(thread)
        thread.started.connect(worker.run)
        worker.progress.connect(self._on_export_progress)
        worker.finished.connect(self._on_export_finished)
        worker.failed.connect(self._on_export_failed)
        worker.finished.connect(thread.quit)
        worker.failed.connect(thread.quit)
        thread.finished.connect(worker.deleteLater)
        thread.finished.connect(thread.deleteLater)
        thread.finished.connect(self._cleanup_export_thread)
        self._export_thread = thread
        self._export_worker = worker
        thread.start()

    def _on_export_progress(self, current: int, total: int, message: str) -> None:
        self.progress_bar.setMaximum(total)
        self.progress_bar.setValue(current)
        self.status_label.setText(message)

    def _on_export_finished(self, written: list[str]) -> None:
        self.progress_bar.setValue(len(written))
        self.status_label.setText(f"{len(written)} PNG-Datei(en) erfolgreich exportiert.")
        self.btn_open_folder.setEnabled(True)
        names = "\n".join(Path(p).name for p in written)
        QMessageBox.information(
            self,
            "Export abgeschlossen",
            f"Es wurden {len(written)} Grafik(en) (1024×1024 px) gespeichert:\n\n{names}",
        )

    def _on_export_failed(self, message: str) -> None:
        self.status_label.setText(f"Export fehlgeschlagen: {message}")
        QMessageBox.critical(self, "Export fehlgeschlagen", message)

    def _cleanup_export_thread(self) -> None:
        self._export_thread = None
        self._export_worker = None
        self._update_export_button()

    def _open_export_folder(self) -> None:
        if self._last_export_dir and self._last_export_dir.exists():
            os.startfile(str(self._last_export_dir))  # noqa: S606

    def check_updates(self, manual: bool = True) -> None:
        """Startet eine asynchrone Update-Prüfung gegen GitHub Releases."""
        if self._update_thread is not None:
            return
        if manual:
            self.status_label.setText("Suche nach Updates…")

        thread = QThread(self)
        worker = _UpdateCheckWorker(manual=manual)
        worker.moveToThread(thread)
        thread.started.connect(worker.run)
        worker.update_found.connect(self._on_update_found)
        worker.up_to_date.connect(self._on_update_up_to_date)
        worker.failed.connect(self._on_update_failed)
        worker.update_found.connect(thread.quit)
        worker.up_to_date.connect(thread.quit)
        worker.failed.connect(thread.quit)
        thread.finished.connect(worker.deleteLater)
        thread.finished.connect(thread.deleteLater)
        thread.finished.connect(self._cleanup_update_thread)
        self._update_thread = thread
        self._update_worker = worker
        thread.start()

    def _cleanup_update_thread(self) -> None:
        self._update_thread = None
        self._update_worker = None

    def _on_update_found(self, info: UpdateInfo, manual: bool) -> None:
        settings = QSettings("ZQP", "Shop-Grafiken")
        skipped_ver = str(settings.value("skipped_version", "") or "")
        if not manual and skipped_ver == info.version:
            return

        dlg = UpdateDialog(info, parent=self)
        dlg.exec()
        if dlg.skipped:
            settings.setValue("skipped_version", info.version)
        elif dlg.update_launched:
            app = QApplication.instance()
            if app is not None:
                app.quit()

    def _on_update_up_to_date(self, manual: bool) -> None:
        if manual:
            self.status_label.setText("Die Anwendung ist auf dem neuesten Stand.")
            QMessageBox.information(
                self,
                "Kein Update verfügbar",
                f"Du verwendest bereits die aktuelle Version ({__version__}).",
            )

    def _on_update_failed(self, message: str, manual: bool) -> None:
        if manual:
            self.status_label.setText("Update-Prüfung fehlgeschlagen.")
            QMessageBox.warning(
                self,
                "Update-Prüfung nicht möglich",
                f"Es konnte nicht nach Updates gesucht werden:\n{message}",
            )
