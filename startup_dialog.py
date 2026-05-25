"""
startup_dialog.py
Beautiful dark-themed startup dialog for selecting the CSV file and save folder.
"""
from PyQt5.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QPushButton,
    QLabel, QFrame, QFileDialog, QGraphicsDropShadowEffect,
)
from PyQt5.QtCore import Qt, QPoint
from PyQt5.QtGui  import QFont, QColor


STYLE_SHEET = """
/* ── Dialog base ── */
QDialog {
    background-color: #0d0d14;
}

/* ── Picker card ── */
QFrame#pickerCard {
    background: #13131e;
    border: 1px solid #2a2a3e;
    border-radius: 12px;
}

/* ── Labels ── */
QLabel#dlgTitle {
    color: #a78bfa;
    font-size: 26px;
    font-weight: 700;
    font-family: 'Segoe UI', sans-serif;
}
QLabel#dlgSubtitle {
    color: #55557a;
    font-size: 13px;
    font-family: 'Segoe UI', sans-serif;
}
QLabel#cardTitle {
    color: #e8e8f0;
    font-size: 13px;
    font-weight: 600;
    font-family: 'Segoe UI', sans-serif;
    background: transparent;
    border: none;
}
QLabel#cardPath {
    font-size: 11px;
    font-family: 'Segoe UI', sans-serif;
    background: transparent;
    border: none;
}

/* ── Browse button ── */
QPushButton#browseBtn {
    background: #1e1e2e;
    color: #a78bfa;
    border: 1px solid #3a3a5e;
    border-radius: 7px;
    font-size: 12px;
    font-family: 'Segoe UI', sans-serif;
    padding: 4px 14px;
}
QPushButton#browseBtn:hover {
    background: #7c5cfc;
    color: white;
    border-color: #7c5cfc;
}
QPushButton#browseBtn:pressed {
    background: #5a3fd4;
}

/* ── Start button ── */
QPushButton#startBtn {
    background: qlineargradient(
        x1:0, y1:0, x2:1, y2:0,
        stop:0 #7c5cfc, stop:1 #a78bfa
    );
    color: white;
    border: none;
    border-radius: 12px;
    font-size: 15px;
    font-weight: 600;
    font-family: 'Segoe UI', sans-serif;
}
QPushButton#startBtn:hover {
    background: qlineargradient(
        x1:0, y1:0, x2:1, y2:0,
        stop:0 #9b7bff, stop:1 #c4a8ff
    );
}
QPushButton#startBtn:pressed {
    background: #5a3fd4;
}
QPushButton#startBtn:disabled {
    background: #1e1e2e;
    color: #3a3a5e;
}
"""


class StartupDialog(QDialog):
    """Modal dialog shown before the main window; collects CSV path and save folder."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.csv_path    = ''
        self.save_folder = ''
        self._drag_pos   = None

        self.setWindowTitle('Image Cropper — Setup')
        self.setFixedSize(540, 440)
        self.setWindowFlags(Qt.Dialog | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setStyleSheet(STYLE_SHEET)

        self._build_ui()

    # ── window drag (frameless) ───────────────────────────────────────────────

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._drag_pos = event.globalPos() - self.pos()

    def mouseMoveEvent(self, event):
        if self._drag_pos and event.buttons() == Qt.LeftButton:
            self.move(event.globalPos() - self._drag_pos)

    def mouseReleaseEvent(self, _event):
        self._drag_pos = None

    # ── UI construction ───────────────────────────────────────────────────────

    def _build_ui(self):
        # Outer container with rounded border
        container = QFrame(self)
        container.setGeometry(0, 0, self.width(), self.height())
        container.setStyleSheet("""
            QFrame {
                background: #0d0d14;
                border: 1px solid #2a2a3e;
                border-radius: 18px;
            }
        """)

        shadow = QGraphicsDropShadowEffect()
        shadow.setBlurRadius(40)
        shadow.setOffset(0, 8)
        shadow.setColor(QColor(0, 0, 0, 180))
        container.setGraphicsEffect(shadow)

        root = QVBoxLayout(container)
        root.setContentsMargins(44, 40, 44, 40)
        root.setSpacing(0)

        # ── Close button ──────────────────────────────────────────────────────
        close_row = QHBoxLayout()
        close_row.addStretch()
        close_btn = QPushButton('✕')
        close_btn.setFixedSize(28, 28)
        close_btn.setCursor(Qt.PointingHandCursor)
        close_btn.setStyleSheet("""
            QPushButton {
                background: transparent;
                color: #55557a;
                border: none;
                font-size: 14px;
            }
            QPushButton:hover { color: #ff6b8a; }
        """)
        close_btn.clicked.connect(self.reject)
        close_row.addWidget(close_btn)
        root.addLayout(close_row)

        # ── Title ─────────────────────────────────────────────────────────────
        title = QLabel('✂  Image Cropper')
        title.setObjectName('dlgTitle')
        title.setAlignment(Qt.AlignCenter)
        root.addWidget(title)

        root.addSpacing(8)

        subtitle = QLabel('Select your image list and the folder where crops will be saved.')
        subtitle.setObjectName('dlgSubtitle')
        subtitle.setAlignment(Qt.AlignCenter)
        subtitle.setWordWrap(True)
        root.addWidget(subtitle)

        root.addSpacing(28)

        # ── CSV picker ────────────────────────────────────────────────────────
        self._csv_path_label = self._add_card(
            root,
            icon='📄',
            title='CSV File  (Image URLs)',
            placeholder='No file selected…',
            callback=self._pick_csv,
        )

        root.addSpacing(14)

        # ── Folder picker ─────────────────────────────────────────────────────
        self._folder_path_label = self._add_card(
            root,
            icon='📁',
            title='Save Folder  (Cropped images destination)',
            placeholder='No folder selected…',
            callback=self._pick_folder,
        )

        root.addStretch()

        # ── Start button ──────────────────────────────────────────────────────
        self._start_btn = QPushButton('  Start Session  →')
        self._start_btn.setObjectName('startBtn')
        self._start_btn.setFixedHeight(50)
        self._start_btn.setEnabled(False)
        self._start_btn.setCursor(Qt.PointingHandCursor)
        self._start_btn.clicked.connect(self.accept)
        root.addWidget(self._start_btn)

    def _add_card(self, layout, *, icon, title, placeholder, callback) -> QLabel:
        """Create a picker card with a label, path display, and Browse button."""
        card = QFrame()
        card.setObjectName('pickerCard')

        row = QVBoxLayout(card)
        row.setContentsMargins(18, 14, 18, 14)
        row.setSpacing(6)

        top = QHBoxLayout()
        top.setSpacing(8)

        lbl = QLabel(f'{icon}  {title}')
        lbl.setObjectName('cardTitle')

        btn = QPushButton('Browse')
        btn.setObjectName('browseBtn')
        btn.setFixedHeight(30)
        btn.setCursor(Qt.PointingHandCursor)
        btn.clicked.connect(callback)

        top.addWidget(lbl)
        top.addStretch()
        top.addWidget(btn)

        path_lbl = QLabel(placeholder)
        path_lbl.setObjectName('cardPath')
        path_lbl.setStyleSheet('color: #3a3a5e;')
        path_lbl.setWordWrap(True)

        row.addLayout(top)
        row.addWidget(path_lbl)

        layout.addWidget(card)
        return path_lbl

    # ── pickers ────────────────────────────────────────────────────────────────

    def _pick_csv(self):
        path, _ = QFileDialog.getOpenFileName(
            self, 'Select CSV File', '',
            'CSV Files (*.csv);;All Files (*)',
        )
        if path:
            self.csv_path = path
            self._csv_path_label.setText(path)
            self._csv_path_label.setStyleSheet('color: #22d3a0;')
            self._check_ready()

    def _pick_folder(self):
        path = QFileDialog.getExistingDirectory(self, 'Select Save Folder')
        if path:
            self.save_folder = path
            self._folder_path_label.setText(path)
            self._folder_path_label.setStyleSheet('color: #22d3a0;')
            self._check_ready()

    def _check_ready(self):
        self._start_btn.setEnabled(bool(self.csv_path and self.save_folder))
