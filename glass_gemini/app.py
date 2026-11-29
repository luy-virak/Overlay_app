"""App entry point: API key prompt, tray icon, global hotkey."""

import os
import sys

from dotenv import set_key
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QApplication, QInputDialog, QLineEdit, QMenu, QSystemTrayIcon

from glass_gemini.config import ENV_PATH, IS_MAC
from glass_gemini.native import HotkeyListener, configure_app, disable_power_throttling
from glass_gemini.widgets import make_icon
from glass_gemini.window import GlassChat


def get_api_key() -> str | None:
    key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
    if key:
        return key
    key, ok = QInputDialog.getText(
        None, "Gemini API key",
        "Paste your Gemini API key (get one at aistudio.google.com/apikey).\nIt will be saved to .env next to this script.",
        QLineEdit.Password,
    )
    key = key.strip()
    if not ok or not key:
        return None
    ENV_PATH.touch(exist_ok=True)
    set_key(str(ENV_PATH), "GEMINI_API_KEY", key)
    return key


def main() -> int:
    disable_power_throttling()  # else auto mode stalls until the overlay is clicked once
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    icon = make_icon()
    app.setWindowIcon(icon)

    api_key = get_api_key()
    if not api_key:
        return 1

    configure_app()
    win = GlassChat(api_key)

    hotkey = HotkeyListener()
    hotkey.pressed.connect(win.toggle)
    hotkey.auto_pressed.connect(win.toggle_auto)
    hotkey.start()

    tray = QSystemTrayIcon(icon)
    tooltip = (
        "Glass Gemini (Cmd+Option+G show/hide, Ctrl+Option+A auto)"
        if IS_MAC
        else "Glass Gemini (Ctrl+Alt+G show/hide, Ctrl+Alt+A auto)"
    )
    tray.setToolTip(tooltip)
    menu = QMenu()
    show_act = QAction("Show / Hide", menu, triggered=win.toggle)
    auto_act = QAction("Toggle Auto Screenshot", menu, triggered=win.toggle_auto)
    quit_act = QAction("Quit", menu, triggered=app.quit)
    menu.addAction(show_act)
    menu.addAction(auto_act)
    menu.addSeparator()
    menu.addAction(quit_act)
    tray.setContextMenu(menu)
    if not IS_MAC:
        tray.activated.connect(lambda r: win.toggle() if r == QSystemTrayIcon.Trigger else None)
    tray.show()

    win.show()
    win.input.setFocus()
    return app.exec()
