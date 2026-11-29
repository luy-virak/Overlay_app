"""The main glass chat window."""

import html
import os
import subprocess
import tempfile
import time

import markdown
from PySide6.QtCore import QBuffer, QIODevice, Qt, QTimer
from PySide6.QtGui import QColor, QCursor, QGuiApplication, QImage, QKeySequence, QPainter, QPainterPath, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QLabel,
    QSizeGrip,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from glass_gemini.config import AUTO_PROMPT, AUTO_SECONDS, GLASS_MODE, IS_MAC, IS_WIN, OUTLINE
from glass_gemini.gemini import GeminiSession
from glass_gemini.native import (
    enable_glass,
    ensure_screen_recording_permission,
    exclude_from_capture,
    set_topmost,
)
from glass_gemini.styles import CHAT_CSS, STYLE
from glass_gemini.widgets import InputBox, Outline, TitleBar

MD_EXT = ["fenced_code", "tables", "sane_lists", "nl2br"]
SHOT_MAX_WIDTH = 1600  # downscale screenshots: faster upload, fewer tokens
BUSY_TIMEOUT = 200  # s; > 2 x 90s HTTP timeout, so only truly hung requests get dropped


def _encode_jpeg(img) -> bytes:
    if img.width() > SHOT_MAX_WIDTH:
        img = img.scaledToWidth(SHOT_MAX_WIDTH, Qt.SmoothTransformation)
    buf = QBuffer()
    buf.open(QIODevice.WriteOnly)
    img.save(buf, "JPG", 88)
    return bytes(buf.data())


def grab_screen() -> bytes:
    """JPEG of the monitor under the mouse cursor."""
    screen = QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()
    if IS_MAC:
        if not ensure_screen_recording_permission():
            raise RuntimeError(
                "macOS Screen Recording permission is required. "
                "Enable your terminal/IDE in System Settings → Privacy & Security → "
                "Screen & System Audio Recording, then quit and relaunch it."
            )
        # Qt's grabWindow(0) relies on deprecated CGWindowListCreateImage on macOS 15+;
        # /usr/sbin/screencapture uses ScreenCaptureKit and respects NSWindowSharingNone.
        geo = screen.geometry()
        fd, tmp_path = tempfile.mkstemp(suffix=".jpg")
        os.close(fd)
        try:
            res = subprocess.run(
                [
                    "/usr/sbin/screencapture",
                    "-x",
                    "-t",
                    "jpg",
                    "-R",
                    f"{geo.x()},{geo.y()},{geo.width()},{geo.height()}",
                    tmp_path,
                ],
                capture_output=True,
                text=True,
                timeout=10,
            )
            if res.returncode == 0 and os.path.getsize(tmp_path) > 0:
                img = QImage(tmp_path)
                if not img.isNull():
                    return _encode_jpeg(img)
            detail = res.stderr.strip() or f"exit code {res.returncode}"
            raise RuntimeError(
                f"Screenshot failed ({detail}). Grant Screen Recording permission in "
                "System Settings → Privacy & Security → Screen & System Audio Recording "
                "and restart your terminal."
            )
        finally:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass
    return _encode_jpeg(screen.grabWindow(0))


class GlassChat(QWidget):
    def __init__(self, api_key: str):
        super().__init__()
        self.setWindowTitle("Glass Gemini")
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Tool | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setStyleSheet(STYLE)
        self.setMinimumSize(300, 220)
        self.resize(400, 420)

        self.blur_ok = False
        self.capture_hidden = False
        self.busy = False
        self.shot_on = False  # attach screenshot to next message (Ctrl+Shift+S / Cmd+Shift+S)
        self.auto_on = False  # auto-send screenshots (Ctrl+Alt+A / Ctrl+Option+A, global)
        self._drag_offset = None
        self.messages: list[list] = []  # [role, text] (+ has_screenshot for user)

        self.session = GeminiSession(api_key)
        self.session.chunk.connect(self.on_chunk)
        self.session.failed.connect(self.on_failed)
        self.session.finished.connect(self.on_finished)

        self.busy_since = 0.0  # monotonic time the current request started
        self.auto_timer = QTimer(self)
        self.auto_timer.setTimerType(Qt.PreciseTimer)  # don't let Windows coalesce it away
        self.auto_timer.setInterval(AUTO_SECONDS * 1000)
        self.auto_timer.timeout.connect(self.auto_tick)

        self._build_ui()
        QShortcut(QKeySequence("Esc"), self, self.hide)
        QShortcut(QKeySequence("Ctrl+L"), self, self.new_chat)
        QShortcut(QKeySequence("Ctrl+Shift+S"), self, self.toggle_shot)
        QShortcut(QKeySequence("Ctrl+Q"), self, QApplication.quit)

        self.render()
        self.place_default()

    def _build_ui(self) -> None:
        # --- title bar
        bar = TitleBar()
        hb = QHBoxLayout(bar)
        hb.setContentsMargins(4, 0, 0, 0)
        hb.setSpacing(2)
        self.title = QLabel("")
        self.title.setObjectName("title")
        hb.addWidget(self.title, 1)

        # --- chat view
        self.view = QTextBrowser()
        self.view.setOpenExternalLinks(True)
        self.view.document().setDefaultStyleSheet(CHAT_CSS)

        # --- input row
        self.input = InputBox()
        self.input.setPlaceholderText("(Enter to send, Shift+Enter for new line)")
        self.input.setFixedHeight(64)
        self.input.submitted.connect(self.send)

        # Resize grip floats over the bottom-right corner (no extra row below the input).
        self.grip = QSizeGrip(self)

        # No background behind text, so outline it to stay readable on any page.
        if OUTLINE > 0:
            for w in (bar, self.view, self.input):
                w.setGraphicsEffect(Outline(w))

        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 6, 10, 6)
        lay.setSpacing(6)
        lay.addWidget(bar)
        lay.addWidget(self.view, 1)
        lay.addWidget(self.input)
        self.bar = bar
        bar.hide()

    # ----- window behaviour
    def place_default(self) -> None:
        geo = QApplication.primaryScreen().availableGeometry()
        self.move(geo.right() - self.width() - 24, geo.center().y() - self.height() // 2)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        g = self.grip.sizeHint()
        self.grip.move(self.width() - g.width(), self.height() - g.height())
        self.grip.raise_()

    def mousePressEvent(self, e):
        # Drag the window by its edge (the title bar is usually hidden).
        if e.button() == Qt.LeftButton:
            handle = self.windowHandle()
            if not (handle and handle.startSystemMove()):
                self._drag_offset = e.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, e):
        if self._drag_offset is not None and (e.buttons() & Qt.LeftButton):
            self.move(e.globalPosition().toPoint() - self._drag_offset)

    def mouseReleaseEvent(self, e):
        self._drag_offset = None

    def showEvent(self, e):
        super().showEvent(e)
        self.blur_ok = enable_glass(int(self.winId()))
        # Keep this window out of screenshots so Gemini sees what's behind it.
        self.capture_hidden = exclude_from_capture(int(self.winId()))
        if IS_WIN or IS_MAC:
            set_topmost(int(self.winId()), True)
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        path = QPainterPath()
        path.addRoundedRect(self.rect().adjusted(0, 0, -1, -1), 8, 8)
        clear = self.blur_ok or GLASS_MODE == "none"
        p.fillPath(path, QColor(30, 30, 44, 1 if clear else 215))
        p.setPen(QColor(255, 255, 255, 45))  # faint edge so you can find the window
        p.drawPath(path)

    def toggle(self) -> None:
        if self.isVisible():
            self.hide()
        else:
            self.show()  # no activate / focus: keep typing in whatever app you were in
            self.raise_()

    def update_title(self) -> None:
        flags = []
        if self.auto_on:
            flags.append(f"⏱ auto {AUTO_SECONDS}s")
        if self.shot_on:
            flags.append("📷 next msg")
        self.title.setText("  ·  ".join(flags))
        self.bar.setVisible(bool(flags))

    def toggle_shot(self) -> None:
        self.shot_on = not self.shot_on
        self.update_title()

    # ----- chat
    def render(self) -> None:
        if not self.messages:
            if IS_MAC:
                hint = (
                    "⌘⌥G show/hide · Esc hide · ⌘L new chat · "
                    "Ctrl+Opt+A auto · ⌘⇧S screenshot · ⌘Q quit"
                )
            else:
                hint = (
                    "Ctrl+Alt+G show/hide · Esc hide · Ctrl+L new chat · "
                    "Ctrl+Alt+A auto · Ctrl+Shift+S screenshot · Ctrl+Q quit"
                )
            self.view.setHtml(f'<p class="hint">{hint}')
            return
        out = []
        for role, text, *extra in self.messages:
            if role == "user":
                shot = '<p class="hint">🖼 screenshot attached</p>' if extra and extra[0] else ""
                if len(extra) > 1 and extra[1]:  # auto turn: don't show the long prompt
                    out.append(f'<p class="you">⏱ Auto</p>{shot}')
                    continue
                out.append(f'<p class="you">You</p>{shot}<div>{html.escape(text).replace(chr(10), "<br>")}</div>')
            elif role == "ai":
                out.append('<p class="ai">Gemini</p>' + markdown.markdown(text or "…", extensions=MD_EXT))
            else:
                out.append(f'<p class="err">⚠ {html.escape(text)}</p>')
        self.view.setHtml("".join(out))
        sb = self.view.verticalScrollBar()
        sb.setValue(sb.maximum())

    def send(self) -> None:
        text = self.input.toPlainText().strip()
        if not text or self.busy:
            return
        image = None
        if self.shot_on:
            self.shot_on = False
            self.update_title()
            try:
                image = self.capture()
            except Exception as e:
                self.messages.append(["err", str(e)])
                self.render()
                return
        self.input.clear()
        self._send(text, image)

    def _send(self, text: str, image: bytes | None, auto: bool = False) -> None:
        self.busy = True
        self.busy_since = time.monotonic()
        self.messages += [["user", text, image is not None, auto], ["ai", ""]]
        self.render()
        self.session.send(text, image)

    def capture(self) -> bytes:
        if not self.capture_hidden:
            # Older Windows: can't exclude ourselves, so hide briefly while grabbing.
            self.setWindowOpacity(0)
            QApplication.processEvents()
        try:
            return grab_screen()
        finally:
            self.setWindowOpacity(1)

    # ----- auto mode (global hotkey Ctrl+Alt+A, see win32.HotkeyListener)
    def toggle_auto(self) -> None:
        self.set_auto(not self.auto_on)

    def set_auto(self, on: bool) -> None:
        self.auto_on = on
        self.update_title()
        if on:
            self.auto_timer.start()
            self.auto_tick()  # first shot right away
        else:
            self.auto_timer.stop()

    def auto_tick(self) -> None:
        if self.busy:
            if time.monotonic() - self.busy_since < BUSY_TIMEOUT:
                return  # previous reply still streaming; try again next tick
            self.busy = False  # request hung past the HTTP timeout: don't block auto forever
        try:
            shot = self.capture()
        except Exception as e:
            self.set_auto(False)
            self.messages.append(["err", str(e)])
            self.render()
            return
        self._send(AUTO_PROMPT, shot, auto=True)  # every tick, changed or not

    def on_chunk(self, s: str) -> None:
        self.messages[-1][1] += s
        self.render()

    def on_failed(self, err: str) -> None:
        if self.messages and self.messages[-1] == ["ai", ""]:
            self.messages.pop()
        self.messages.append(["err", err])
        self.render()

    def on_finished(self) -> None:
        self.busy = False
        self.input.setFocus()

    def new_chat(self) -> None:
        if self.busy:
            return
        self.session.reset()
        self.messages.clear()
        self.render()
