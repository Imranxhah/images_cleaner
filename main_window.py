"""
main_window.py
Primary application window: image viewer with crop overlay and navigation.
"""
from __future__ import annotations
import os
import threading
from PIL import Image

from PyQt5.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QPushButton, QLabel, QFrame, QProgressBar,
    QApplication, QSizePolicy,
)
from PyQt5.QtCore import Qt, QTimer, QPropertyAnimation, QEasingCurve
from PyQt5.QtGui  import QFont, QColor, QKeySequence

from cropper_widget import CropperWidget
from image_cache    import ImageCache
from csv_manager    import CSVManager
from downloader     import save_cropped


# ── background save worker ────────────────────────────────────────────────────

class _SaveWorker(threading.Thread):
    """Daemon thread: crops and saves an image without blocking the UI."""
    def __init__(self, pil_image: Image.Image, crop_box: tuple,
                 save_folder: str, url: str):
        super().__init__(daemon=True)
        self.pil_image   = pil_image
        self.crop_box    = crop_box
        self.save_folder = save_folder
        self.url         = url

    def run(self):
        save_cropped(self.pil_image, self.crop_box, self.save_folder, self.url)


# ── stylesheet ────────────────────────────────────────────────────────────────

APP_STYLE = """
QMainWindow, QWidget {
    background-color: #0d0d14;
    color: #e8e8f0;
    font-family: 'Segoe UI', sans-serif;
}

/* ── Header ── */
QFrame#header {
    background: #10101a;
    border-bottom: 1px solid #1e1e30;
}
QLabel#appTitle {
    color: #a78bfa;
    font-size: 15px;
    font-weight: 700;
}
QLabel#counterLabel {
    color: #55557a;
    font-size: 13px;
}
QLabel#statusLabel {
    color: #7c7c9e;
    font-size: 12px;
}

/* ── Navigation arrows ── */
QPushButton#navBtn {
    background: transparent;
    color: #3a3a5e;
    font-size: 52px;
    border: none;
    padding: 0 4px;
    min-width: 64px;
    max-width: 64px;
}
QPushButton#navBtn:enabled {
    color: #7c5cfc;
}
QPushButton#navBtn:enabled:hover {
    color: #ffffff;
    background: #1a1a2e;
    border-radius: 8px;
}
QPushButton#navBtn:enabled:pressed {
    background: #2a2a3e;
}
QPushButton#navBtn:disabled {
    color: #1e1e2e;
}

/* ── Bottom bar ── */
QFrame#bottomBar {
    background: #10101a;
    border-top: 1px solid #1e1e30;
}
QLabel#hintLabel {
    color: #2a2a4e;
    font-size: 11px;
    letter-spacing: 0.5px;
}

/* ── Progress bar ── */
QProgressBar {
    background: #13131e;
    border: none;
    border-radius: 0;
    max-height: 3px;
    min-height: 3px;
}
QProgressBar::chunk {
    background: qlineargradient(
        x1:0, y1:0, x2:1, y2:0,
        stop:0 #7c5cfc, stop:1 #a78bfa
    );
    border-radius: 0;
}

/* ── Delete button ── */
QPushButton#deleteBtn {
    background: transparent;
    color: #ff4466;
    border: 1px solid #3a1a22;
    border-radius: 8px;
    font-size: 13px;
    font-weight: 600;
    font-family: 'Segoe UI', sans-serif;
    padding: 0 20px;
    min-height: 32px;
}
QPushButton#deleteBtn:hover {
    background: #3a0f1a;
    color: #ff6680;
    border-color: #ff4466;
}
QPushButton#deleteBtn:pressed {
    background: #5a1428;
}
QPushButton#deleteBtn:disabled {
    color: #2a1a22;
    border-color: #1e1218;
}
"""


# ── main window ───────────────────────────────────────────────────────────────

class MainWindow(QMainWindow):
    def __init__(self, csv_path: str, save_folder: str):
        super().__init__()
        self.save_folder = save_folder

        # ── data layer ────────────────────────────────────────────────────────
        self.csv_manager    = CSVManager(csv_path)
        self.urls: list     = self.csv_manager.get_urls()
        self.total_original = len(self.urls)
        self.current_index  = 0

        # ── image cache ───────────────────────────────────────────────────────
        self.cache = ImageCache(self.urls)
        self.cache.image_ready.connect(self._on_image_ready)
        self.cache.preload_window(0)

        # ── window setup ──────────────────────────────────────────────────────
        self.setWindowTitle('Image Cropper')
        self.resize(1280, 860)
        self.setMinimumSize(800, 600)
        self.setStyleSheet(APP_STYLE)
        self._build_ui()
        self._center_on_screen()

        # ── timers ────────────────────────────────────────────────────────────
        # Poll for image readiness (fallback — signal is primary mechanism)
        self._poll_timer = QTimer(self)
        self._poll_timer.timeout.connect(self._try_display_current)
        self._poll_timer.start(300)

        # Spinner animation
        self._spinner_timer = QTimer(self)
        self._spinner_timer.timeout.connect(self.cropper.advance_spinner)
        self._spinner_timer.start(100)

        # Initial display
        self._try_display_current()

    # ── UI construction ───────────────────────────────────────────────────────

    def _build_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # Top progress bar
        self._progress = QProgressBar()
        self._progress.setRange(0, max(1, self.total_original))
        self._progress.setValue(0)
        self._progress.setTextVisible(False)
        root.addWidget(self._progress)

        # Compact header — status centre, counter right, no title
        header = QFrame()
        header.setObjectName('header')
        header.setFixedHeight(32)
        hl = QHBoxLayout(header)
        hl.setContentsMargins(16, 0, 16, 0)

        self._status_label = QLabel('')
        self._status_label.setObjectName('statusLabel')
        self._status_label.setAlignment(Qt.AlignCenter)

        self._counter_label = QLabel('')
        self._counter_label.setObjectName('counterLabel')
        self._counter_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)

        hl.addStretch()
        hl.addWidget(self._status_label)
        hl.addStretch()
        hl.addWidget(self._counter_label)
        root.addWidget(header)

        # Centre: left arrow | cropper | right arrow
        centre = QHBoxLayout()
        centre.setContentsMargins(0, 0, 0, 0)
        centre.setSpacing(0)

        self._left_btn = self._make_arrow_btn('‹', enabled=False)
        centre.addWidget(self._left_btn)

        self.cropper = CropperWidget()
        centre.addWidget(self.cropper, 1)

        self._right_btn = self._make_arrow_btn('›', enabled=True)
        self._right_btn.clicked.connect(self._go_next)
        centre.addWidget(self._right_btn)

        centre_widget = QWidget()
        centre_widget.setLayout(centre)
        root.addWidget(centre_widget, 1)

        # Bottom bar: hint (left/centre) | delete button (right)
        bottom = QFrame()
        bottom.setObjectName('bottomBar')
        bottom.setFixedHeight(48)
        bl = QHBoxLayout(bottom)
        bl.setContentsMargins(24, 0, 24, 0)
        bl.setSpacing(16)

        hint = QLabel('→  Save & advance     |     Del  Delete without saving')
        hint.setObjectName('hintLabel')
        hint.setAlignment(Qt.AlignCenter)

        self._delete_btn = QPushButton('🗑  Delete  (Del)')
        self._delete_btn.setObjectName('deleteBtn')
        self._delete_btn.setToolTip(
            'Remove this image from the list without saving it (Del or D)'
        )
        self._delete_btn.setCursor(Qt.PointingHandCursor)
        self._delete_btn.clicked.connect(self._delete_current)

        bl.addStretch()
        bl.addWidget(hint)
        bl.addStretch()
        bl.addWidget(self._delete_btn)
        root.addWidget(bottom)

    @staticmethod
    def _make_arrow_btn(text: str, enabled: bool) -> QPushButton:
        btn = QPushButton(text)
        btn.setObjectName('navBtn')
        btn.setEnabled(enabled)
        btn.setCursor(Qt.PointingHandCursor if enabled else Qt.ArrowCursor)
        btn.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Expanding)
        return btn

    def _center_on_screen(self):
        geom = QApplication.primaryScreen().availableGeometry()
        self.move(
            (geom.width()  - self.width())  // 2,
            (geom.height() - self.height()) // 2,
        )

    # ── navigation ────────────────────────────────────────────────────────────

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Right, Qt.Key_Space):
            self._go_next()
        elif event.key() in (Qt.Key_Delete, Qt.Key_D):
            self._delete_current()
        super().keyPressEvent(event)

    def _go_next(self):
        """Save current crop, delete URL from CSV, advance to next image."""
        if self.current_index >= len(self.urls):
            return

        state = self.cache.get(self.current_index)

        # Don't advance if the image hasn't loaded yet
        if state in ('loading', 'not_loaded'):
            self._set_status('⏳ Waiting for image to load…')
            return

        current_url = self.urls[self.current_index]

        # ── 1. Delete URL from CSV immediately ────────────────────────────────
        self.csv_manager.delete_url(current_url)

        # ── 2. Save cropped image in background (non-blocking) ────────────────
        if isinstance(state, Image.Image):
            crop_box = self.cropper.get_crop_in_image_coords()
            worker   = _SaveWorker(state, crop_box, self.save_folder, current_url)
            worker.start()
            fname = os.path.basename(current_url.split('/')[-1])
            self._set_status(f'💾 Saving  {fname}', clear_ms=3000)
        else:
            # state is None → load error; skip saving
            self._set_status('⏭ Skipped (load failed)', clear_ms=2000)

        # ── 3. Advance ────────────────────────────────────────────────────────
        self._advance()

    def _delete_current(self):
        """Discard current image — no save, just remove URL from CSV and advance."""
        if self.current_index >= len(self.urls):
            return

        state = self.cache.get(self.current_index)
        if state in ('loading', 'not_loaded'):
            self._set_status('⏳ Waiting for image to load…')
            return

        current_url = self.urls[self.current_index]

        # Remove from CSV immediately (no save)
        self.csv_manager.delete_url(current_url)
        self._set_status('🗑 Deleted — not saved', clear_ms=2500)

        self._advance()

    def _advance(self):
        """Move to the next image, updating cache and UI."""
        self.current_index += 1
        self.cache.on_navigate(self.current_index)
        self._update_progress()
        self._try_display_current()

    # ── display logic ─────────────────────────────────────────────────────────

    def _on_image_ready(self, index: int):
        """Slot called in main thread when background download finishes."""
        if index == self.current_index:
            self._try_display_current()

    def _try_display_current(self):
        """Inspect cache state and update the cropper widget accordingly."""
        if self.current_index >= len(self.urls):
            self._show_done()
            return

        state = self.cache.get(self.current_index)

        if state in ('loading', 'not_loaded'):
            if self.cropper._state != CropperWidget.STATE_LOADING:
                self.cropper.set_loading()
            self._right_btn.setEnabled(False)
            self._delete_btn.setEnabled(False)

        elif state is None:
            # Download failed
            if self.cropper._state != CropperWidget.STATE_ERROR:
                self.cropper.set_error()
            self._set_status('⚠ Failed to load — press  →  to skip or  Del  to delete')
            self._right_btn.setEnabled(True)
            self._delete_btn.setEnabled(True)

        else:
            # PIL Image ready
            if self.cropper._pil_image is not state:
                self.cropper.set_image(state)
            self._right_btn.setEnabled(True)
            self._delete_btn.setEnabled(True)
            if not self._status_label.text().startswith('💾'):
                self._set_status('')

        self._update_counter()

    def _show_done(self):
        self._poll_timer.stop()
        self._spinner_timer.stop()
        self.cropper.set_done()
        self._set_status('✅  All images processed!')
        self._right_btn.setEnabled(False)
        self._delete_btn.setEnabled(False)
        self._counter_label.setText(f'{self.total_original} / {self.total_original}  ✓')
        self._progress.setValue(self.total_original)

    # ── UI helpers ────────────────────────────────────────────────────────────

    def _update_counter(self):
        remaining = len(self.urls) - self.current_index
        done      = self.current_index
        self._counter_label.setText(
            f'Image  {self.current_index + 1} / {self.total_original}'
            f'   ·   {remaining} remaining'
        )

    def _update_progress(self):
        self._progress.setValue(self.current_index)

    def _set_status(self, text: str, clear_ms: int = 0):
        self._status_label.setText(text)
        if clear_ms > 0:
            QTimer.singleShot(clear_ms, lambda: self._status_label.setText(''))

    # ── cleanup ───────────────────────────────────────────────────────────────

    def closeEvent(self, event):
        self._poll_timer.stop()
        self._spinner_timer.stop()
        self.cache.cleanup()
        super().closeEvent(event)
