"""Small reusable widgets and the app icon."""

from PySide6.QtCore import QPointF, Qt, Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap, QRadialGradient
from PySide6.QtWidgets import QGraphicsEffect, QPlainTextEdit, QPushButton, QWidget

from glass_gemini.config import OUTLINE


class Outline(QGraphicsEffect):
    """Crisp black outline around whatever the widget draws (keeps text readable on any background).

    Stamps a black silhouette of the widget at the 8 surrounding pixel offsets, then draws it on top.
    """

    def __init__(self, parent=None, width: float = OUTLINE):
        super().__init__(parent)
        self.width = width

    def boundingRectFor(self, rect):
        m = max(1, round(self.width + 0.5))
        return rect.adjusted(-m, -m, m, m)

    def draw(self, p):
        src = self.sourcePixmap(Qt.LogicalCoordinates)
        off = self.sourceBoundingRect(Qt.LogicalCoordinates).topLeft().toPoint()
        sil = QPixmap(src.size())
        sil.setDevicePixelRatio(src.devicePixelRatio())
        sil.fill(Qt.transparent)
        q = QPainter(sil)
        q.drawPixmap(0, 0, src)
        q.setCompositionMode(QPainter.CompositionMode_SourceIn)
        q.fillRect(sil.rect(), Qt.black)
        q.end()
        # Fractional width: smooth transform blends the sub-pixel shift into a thinner edge.
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        w = self.width
        for dx in (-w, 0, w):
            for dy in (-w, 0, w):
                if dx or dy:
                    p.drawPixmap(QPointF(off.x() + dx, off.y() + dy), sil)
        p.drawPixmap(off, src)


class InputBox(QPlainTextEdit):
    """Enter submits, Shift+Enter inserts a new line."""

    submitted = Signal()

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Return, Qt.Key_Enter) and not (e.modifiers() & Qt.ShiftModifier):
            self.submitted.emit()
            return
        super().keyPressEvent(e)


class TitleBar(QWidget):
    """Drag to move the frameless window."""

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            handle = self.window().windowHandle()
            if not (handle and handle.startSystemMove()):
                e.ignore()


def tool_button(text: str, tip: str, name: str = "tb", checkable: bool = False) -> QPushButton:
    b = QPushButton(text)
    b.setObjectName(name)
    b.setToolTip(tip)
    b.setCheckable(checkable)
    b.setCursor(Qt.PointingHandCursor)
    b.setFocusPolicy(Qt.NoFocus)
    return b


def make_icon() -> QIcon:
    pm = QPixmap(64, 64)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    g = QRadialGradient(24, 20, 44)
    g.setColorAt(0, QColor("#C9A2FF"))
    g.setColorAt(1, QColor("#4A6FE0"))
    p.setBrush(g)
    p.setPen(Qt.NoPen)
    p.drawEllipse(4, 4, 56, 56)
    p.end()
    return QIcon(pm)
