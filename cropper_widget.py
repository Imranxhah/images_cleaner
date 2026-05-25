"""
cropper_widget.py
Custom QWidget that displays an image with a draggable, resizable 1:1 square crop overlay.
"""
from __future__ import annotations
from PIL import Image
from PyQt5.QtWidgets import QWidget
from PyQt5.QtCore    import Qt, QRect, QPoint, pyqtSignal
from PyQt5.QtGui     import (
    QPainter, QPixmap, QColor, QPen, QBrush,
    QFont, QImage, QLinearGradient,
)

# Corner handle dimensions
HANDLE_SIZE = 12      # visual square size (px)
HANDLE_HIT  = 18      # hit-test radius around each corner (px)
MIN_CROP_PX = 60      # minimum allowed crop-box side length in widget pixels


# ── helpers ─────────────────────────────────────────────────────────────────

def pil_to_qpixmap(pil_img: Image.Image) -> QPixmap:
    """Convert a PIL RGB/RGBA image to a QPixmap (safe for main thread)."""
    img = pil_img.convert('RGBA')
    data = img.tobytes('raw', 'RGBA')
    qimg = QImage(data, img.width, img.height, img.width * 4,
                  QImage.Format_RGBA8888)
    # QPixmap.fromImage performs a deep copy, so `data` can go out of scope
    return QPixmap.fromImage(qimg)


# ── widget ───────────────────────────────────────────────────────────────────

class CropperWidget(QWidget):
    """
    Displays one image at a time with an interactive square crop overlay.

    Crop box behaviour
    ──────────────────
    • Default position:  largest centred square that fits the displayed image.
    • Drag inside box  → moves the box (clamped to image bounds).
    • Drag a corner    → resizes keeping 1:1 ratio (clamped to image bounds).
    • Rule-of-thirds grid is drawn inside the crop box as a subtle guide.
    """
    crop_changed = pyqtSignal(QRect)   # emitted on every crop-box change

    # Internal state machine values
    STATE_EMPTY   = 'empty'
    STATE_LOADING = 'loading'
    STATE_ERROR   = 'error'
    STATE_READY   = 'ready'
    STATE_DONE    = 'done'

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(400, 400)
        self.setMouseTracking(True)

        self._pil_image:    Image.Image | None = None
        self._pixmap:       QPixmap     | None = None
        self._display_rect: QRect              = QRect()
        self._crop_rect:    QRect              = QRect()
        self._state:        str                = self.STATE_EMPTY

        # Drag state
        self._drag_mode:  str   | None = None  # 'move' | 'resize_N'
        self._drag_start: QPoint        = QPoint()
        self._crop_start: QRect         = QRect()

        # Theme colours
        self._accent      = QColor(124, 92, 252)      # #7c5cfc
        self._accent_lite = QColor(167, 139, 250)     # #a78bfa
        self._overlay_bg  = QColor(0, 0, 0, 160)
        self._bg          = QColor(13, 13, 20)        # #0d0d14

        # Spinner animation for loading state
        self._spinner_frame = 0
        self._spinner_chars = ['⠋','⠙','⠹','⠸','⠼','⠴','⠦','⠧','⠇','⠏']

    # ── public API ────────────────────────────────────────────────────────────

    def set_image(self, pil_image: Image.Image):
        self._pil_image = pil_image
        self._pixmap    = pil_to_qpixmap(pil_image)
        self._state     = self.STATE_READY
        self._update_display_rect()
        self._reset_crop_to_default()
        self.update()

    def set_loading(self):
        self._state     = self.STATE_LOADING
        self._pixmap    = None
        self._pil_image = None
        self.update()

    def set_error(self):
        self._state     = self.STATE_ERROR
        self._pixmap    = None
        self._pil_image = None
        self.update()

    def set_done(self):
        self._state     = self.STATE_DONE
        self._pixmap    = None
        self._pil_image = None
        self.update()

    def advance_spinner(self):
        """Call periodically to animate the loading spinner."""
        self._spinner_frame = (self._spinner_frame + 1) % len(self._spinner_chars)
        if self._state == self.STATE_LOADING:
            self.update()

    def get_crop_in_image_coords(self) -> tuple:
        """
        Map the current crop box from widget-display coordinates back to
        original image pixel coordinates.
        Returns (left, top, right, bottom).
        """
        if self._pil_image is None or self._display_rect.isEmpty():
            return (0, 0, 0, 0)

        sx = self._pil_image.width  / self._display_rect.width()
        sy = self._pil_image.height / self._display_rect.height()
        # sx ≈ sy because we maintain aspect ratio — use average for robustness
        scale = (sx + sy) / 2.0

        cx = self._crop_rect.x()      - self._display_rect.x()
        cy = self._crop_rect.y()      - self._display_rect.y()
        cw = self._crop_rect.width()
        ch = self._crop_rect.height()

        left   = int(cx * sx)
        top    = int(cy * sy)
        right  = int((cx + cw) * sx)
        bottom = int((cy + ch) * sy)

        return (left, top, right, bottom)

    # ── Qt overrides ─────────────────────────────────────────────────────────

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self._state == self.STATE_READY:
            self._update_display_rect()
            self._reset_crop_to_default()

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)

        # Background
        p.fillRect(self.rect(), self._bg)

        if self._state == self.STATE_READY and self._pixmap:
            self._draw_image(p)
            self._draw_overlay(p)
        elif self._state == self.STATE_LOADING:
            self._draw_message(p,
                self._spinner_chars[self._spinner_frame] +
                '  Loading image…',
                QColor(167, 139, 250))
        elif self._state == self.STATE_ERROR:
            self._draw_message(p,
                '⚠  Failed to load image\nPress  →  to skip',
                QColor(255, 107, 138))
        elif self._state == self.STATE_DONE:
            self._draw_message(p,
                '✓  All images processed!',
                QColor(34, 211, 160))

        p.end()

    def mousePressEvent(self, event):
        if event.button() != Qt.LeftButton or self._state != self.STATE_READY:
            return
        pos    = event.pos()
        corner = self._corner_at(pos)
        if corner >= 0:
            self._drag_mode = f'resize_{corner}'
        elif self._crop_rect.contains(pos):
            self._drag_mode = 'move'
        else:
            return
        self._drag_start = pos
        self._crop_start = QRect(self._crop_rect)

    def mouseMoveEvent(self, event):
        pos = event.pos()
        self._update_cursor(pos)

        if self._drag_mode is None:
            return

        if self._drag_mode == 'move':
            delta = pos - self._drag_start
            moved = QRect(
                self._crop_start.x() + delta.x(),
                self._crop_start.y() + delta.y(),
                self._crop_start.width(),
                self._crop_start.height(),
            )
            self._crop_rect = self._clamp_move(moved)

        elif self._drag_mode.startswith('resize_'):
            corner = int(self._drag_mode[-1])
            self._crop_rect = self._resize_from_corner(corner, pos)

        self.update()
        self.crop_changed.emit(self._crop_rect)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._drag_mode = None

    # ── drawing helpers ───────────────────────────────────────────────────────

    def _draw_image(self, p: QPainter):
        p.drawPixmap(self._display_rect, self._pixmap)

    def _draw_overlay(self, p: QPainter):
        cr = self._crop_rect
        dr = self._display_rect

        # ── dark vignette outside crop box (4 rects) ──────────────────────
        ol = self._overlay_bg
        # top
        if cr.top() > dr.top():
            p.fillRect(QRect(dr.left(), dr.top(),
                             dr.width(), cr.top() - dr.top()), ol)
        # bottom
        if cr.bottom() < dr.bottom():
            p.fillRect(QRect(dr.left(), cr.bottom() + 1,
                             dr.width(), dr.bottom() - cr.bottom()), ol)
        # left
        if cr.left() > dr.left():
            p.fillRect(QRect(dr.left(), cr.top(),
                             cr.left() - dr.left(), cr.height()), ol)
        # right
        if cr.right() < dr.right():
            p.fillRect(QRect(cr.right() + 1, cr.top(),
                             dr.right() - cr.right(), cr.height()), ol)

        # ── rule-of-thirds grid ────────────────────────────────────────────
        grid_pen = QPen(QColor(255, 255, 255, 35), 1)
        p.setPen(grid_pen)
        tw = cr.width()  // 3
        th = cr.height() // 3
        for i in range(1, 3):
            p.drawLine(cr.left() + i * tw, cr.top(),
                       cr.left() + i * tw, cr.bottom())
            p.drawLine(cr.left(), cr.top() + i * th,
                       cr.right(), cr.top() + i * th)

        # ── crop border (dashed purple) ────────────────────────────────────
        border_pen = QPen(self._accent, 2, Qt.DashLine)
        border_pen.setDashPattern([6, 4])
        p.setPen(border_pen)
        p.setBrush(Qt.NoBrush)
        p.drawRect(cr)

        # ── corner handles ─────────────────────────────────────────────────
        half = HANDLE_SIZE // 2
        corners = [
            QRect(cr.left()  - half, cr.top()    - half, HANDLE_SIZE, HANDLE_SIZE),
            QRect(cr.right() - half, cr.top()    - half, HANDLE_SIZE, HANDLE_SIZE),
            QRect(cr.right() - half, cr.bottom() - half, HANDLE_SIZE, HANDLE_SIZE),
            QRect(cr.left()  - half, cr.bottom() - half, HANDLE_SIZE, HANDLE_SIZE),
        ]
        p.setBrush(QBrush(self._accent_lite))
        p.setPen(QPen(self._accent, 1))
        for rect in corners:
            p.drawRoundedRect(rect, 3, 3)

        # ── size label inside crop box (top-left) ─────────────────────────
        if self._pil_image:
            lft, top, rgt, bot = self.get_crop_in_image_coords()
            size_txt = f'{rgt - lft} × {bot - top} px'
            p.setFont(QFont('Segoe UI', 9))
            p.setPen(QColor(255, 255, 255, 180))
            p.drawText(cr.adjusted(8, 6, 0, 0), Qt.AlignTop | Qt.AlignLeft, size_txt)

    def _draw_message(self, p: QPainter, text: str, colour: QColor):
        p.setFont(QFont('Segoe UI', 15, QFont.Normal))
        p.setPen(colour)
        p.drawText(self.rect(), Qt.AlignCenter, text)

    # ── geometry helpers ──────────────────────────────────────────────────────

    def _update_display_rect(self):
        """Compute letterboxed display rect that fits the image in the widget."""
        if self._pixmap is None:
            self._display_rect = QRect()
            return
        w, h   = self.width(), self.height()
        iw, ih = self._pixmap.width(), self._pixmap.height()
        scale  = min(w / iw, h / ih)
        dw, dh = int(iw * scale), int(ih * scale)
        self._display_rect = QRect((w - dw) // 2, (h - dh) // 2, dw, dh)

    def _reset_crop_to_default(self):
        """Largest centred square inside the display rect."""
        dr   = self._display_rect
        size = min(dr.width(), dr.height())
        x    = dr.x() + (dr.width()  - size) // 2
        y    = dr.y() + (dr.height() - size) // 2
        self._crop_rect = QRect(x, y, size, size)
        self.crop_changed.emit(self._crop_rect)

    def _corner_at(self, pos: QPoint) -> int:
        """Return corner index 0-3 if pos is within hit radius, else -1."""
        cr = self._crop_rect
        corners = [
            QPoint(cr.left(),  cr.top()),
            QPoint(cr.right(), cr.top()),
            QPoint(cr.right(), cr.bottom()),
            QPoint(cr.left(),  cr.bottom()),
        ]
        for i, c in enumerate(corners):
            if (abs(pos.x() - c.x()) <= HANDLE_HIT and
                    abs(pos.y() - c.y()) <= HANDLE_HIT):
                return i
        return -1

    def _update_cursor(self, pos: QPoint):
        if self._state != self.STATE_READY:
            return
        corner = self._corner_at(pos)
        if corner in (0, 2):
            self.setCursor(Qt.SizeFDiagCursor)
        elif corner in (1, 3):
            self.setCursor(Qt.SizeBDiagCursor)
        elif self._crop_rect.contains(pos):
            self.setCursor(Qt.SizeAllCursor)
        else:
            self.setCursor(Qt.ArrowCursor)

    def _resize_from_corner(self, corner: int, mouse: QPoint) -> QRect:
        """
        Resize the square crop box by dragging `corner`, keeping the opposite
        corner fixed.  Returns clamped QRect.

        Corner indices:
          0 = top-left    (anchor: bottom-right)
          1 = top-right   (anchor: bottom-left)
          2 = bottom-right (anchor: top-left)
          3 = bottom-left  (anchor: top-right)
        """
        cs = self._crop_start

        if corner == 0:     # TL → anchor BR
            ax, ay    = cs.right(), cs.bottom()
            new_size  = max(MIN_CROP_PX,
                            max(abs(ax - mouse.x()), abs(ay - mouse.y())))
            new_rect  = QRect(ax - new_size, ay - new_size, new_size, new_size)

        elif corner == 1:   # TR → anchor BL
            ax, ay    = cs.left(), cs.bottom()
            new_size  = max(MIN_CROP_PX,
                            max(abs(mouse.x() - ax), abs(ay - mouse.y())))
            new_rect  = QRect(ax, ay - new_size, new_size, new_size)

        elif corner == 2:   # BR → anchor TL
            ax, ay    = cs.left(), cs.top()
            new_size  = max(MIN_CROP_PX,
                            max(abs(mouse.x() - ax), abs(mouse.y() - ay)))
            new_rect  = QRect(ax, ay, new_size, new_size)

        else:               # BL (corner 3) → anchor TR
            ax, ay    = cs.right(), cs.top()
            new_size  = max(MIN_CROP_PX,
                            max(abs(ax - mouse.x()), abs(mouse.y() - ay)))
            new_rect  = QRect(ax - new_size, ay, new_size, new_size)

        return self._clamp_square(new_rect)

    def _clamp_move(self, rect: QRect) -> QRect:
        """Shift rect so it stays inside display_rect without resizing."""
        dr = self._display_rect
        x  = max(dr.left(), min(rect.x(), dr.right()  - rect.width()))
        y  = max(dr.top(),  min(rect.y(), dr.bottom() - rect.height()))
        return QRect(x, y, rect.width(), rect.height())

    def _clamp_square(self, rect: QRect) -> QRect:
        """Clamp a square rect so it fits inside display_rect, shrinking if needed."""
        dr   = self._display_rect
        size = min(rect.width(), dr.width(), dr.height())
        size = max(size, MIN_CROP_PX)
        x    = max(dr.left(), min(rect.x(), dr.right()  - size))
        y    = max(dr.top(),  min(rect.y(), dr.bottom() - size))
        return QRect(x, y, size, size)
