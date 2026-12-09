"""Dialog zur Anzeige und Installation eines verfügbaren App-Updates."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QObject, QThread, Signal
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from shop_grafiken import __version__
from shop_grafiken.updater import (
    UpdateInfo,
    download_and_verify_installer,
    launch_installer_and_update,
)


class _DownloadWorker(QObject):
    progress = Signal(int, int)
    finished = Signal(str)
    failed = Signal(str)

    def __init__(self, info: UpdateInfo) -> None:
        super().__init__()
        self._info = info
        self._cancelled = False

    def cancel(self) -> None:
        self._cancelled = True

    def run(self) -> None:
        try:
            path = download_and_verify_installer(
                self._info,
                progress_cb=lambda done, total: self.progress.emit(done, total),
                cancel_check=lambda: self._cancelled,
            )
            self.finished.emit(str(path))
        except Exception as exc:
            self.failed.emit(str(exc))


class UpdateDialog(QDialog):
    """Fragt den Benutzer bei neuer Version und startet bei Zustimmung das Auto-Update."""

    def __init__(self, info: UpdateInfo, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.info = info
        self.skipped = False
        self.update_launched = False

        self._thread: QThread | None = None
        self._worker: _DownloadWorker | None = None

        self.setWindowTitle("Update verfügbar — ZQP Shop-Grafiken")
        self.setMinimumSize(500, 360)
        self.setModal(True)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(10)

        headline = QLabel(
            f"<b>Update verfügbar: Version {info.version}</b> "
            f"<span style='color:#475569;'>(aktuell installiert: {__version__})</span>"
        )
        headline.setStyleSheet("font-size: 14px; color: #1e293b;")
        layout.addWidget(headline)

        sub = QLabel("Möchtest du die neue Version jetzt herunterladen und automatisch installieren?")
        sub.setWordWrap(True)
        sub.setStyleSheet("color: #334155;")
        layout.addWidget(sub)

        notes = QTextEdit()
        notes.setReadOnly(True)
        notes.setPlainText(
            info.release_notes or f"Neue Version {info.tag_name} steht zum Download bereit."
        )
        notes.setStyleSheet(
            "background: #f8fafc; border: 1px solid #cbd5e1; border-radius: 6px; padding: 6px;"
        )
        layout.addWidget(notes, 1)

        self.progress_bar = QProgressBar()
        self.progress_bar.setVisible(False)
        self.status_label = QLabel("")
        self.status_label.setVisible(False)
        self.status_label.setStyleSheet("font-size: 12px; color: #475569;")
        layout.addWidget(self.progress_bar)
        layout.addWidget(self.status_label)

        btn_row = QHBoxLayout()
        self.btn_skip = QPushButton("Diese Version überspringen")
        self.btn_skip.clicked.connect(self._on_skip)

        self.btn_later = QPushButton("Später erinnern")
        self.btn_later.clicked.connect(self._on_later)

        self.btn_update = QPushButton("Jetzt aktualisieren")
        self.btn_update.setObjectName("primaryBtn")
        self.btn_update.setDefault(True)
        self.btn_update.clicked.connect(self._start_download)

        btn_row.addWidget(self.btn_skip)
        btn_row.addStretch(1)
        btn_row.addWidget(self.btn_later)
        btn_row.addWidget(self.btn_update)
        layout.addLayout(btn_row)

    def _on_skip(self) -> None:
        self.skipped = True
        self.reject()

    def _on_later(self) -> None:
        if self._worker is not None:
            self._worker.cancel()
        self.reject()

    def _start_download(self) -> None:
        self.btn_update.setEnabled(False)
        self.btn_skip.setEnabled(False)
        self.btn_later.setText("Abbrechen")
        self.progress_bar.setVisible(True)
        self.status_label.setVisible(True)
        self.progress_bar.setValue(0)
        self.status_label.setText("Lade Update herunter…")

        thread = QThread(self)
        worker = _DownloadWorker(self.info)
        worker.moveToThread(thread)
        thread.started.connect(worker.run)
        worker.progress.connect(self._on_progress)
        worker.finished.connect(self._on_download_finished)
        worker.failed.connect(self._on_download_failed)
        worker.finished.connect(thread.quit)
        worker.failed.connect(thread.quit)
        thread.finished.connect(worker.deleteLater)
        thread.finished.connect(thread.deleteLater)
        self._thread = thread
        self._worker = worker
        thread.start()

    def _on_progress(self, downloaded: int, total: int) -> None:
        if total > 0:
            self.progress_bar.setMaximum(100)
            self.progress_bar.setValue(min(100, int(downloaded * 100 / total)))
            mb_done = downloaded / (1024 * 1024)
            mb_total = total / (1024 * 1024)
            self.status_label.setText(f"Lade Update herunter… {mb_done:.1f} / {mb_total:.1f} MB")
        else:
            self.progress_bar.setMaximum(0)
            self.status_label.setText(
                f"Lade Update herunter… {downloaded / (1024 * 1024):.1f} MB"
            )

    def _on_download_finished(self, installer_path_str: str) -> None:
        self.status_label.setText("Starte Installation…")
        try:
            launch_installer_and_update(Path(installer_path_str))
        except Exception as exc:
            self._on_download_failed(f"Installer konnte nicht gestartet werden: {exc}")
            return
        self.update_launched = True
        self.accept()

    def _on_download_failed(self, message: str) -> None:
        self._thread = None
        self._worker = None
        self.btn_update.setEnabled(True)
        self.btn_skip.setEnabled(True)
        self.btn_later.setText("Später erinnern")
        self.status_label.setText(message)
        if "abgebrochen" not in message.lower():
            QMessageBox.critical(self, "Update fehlgeschlagen", message)
