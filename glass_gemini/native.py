"""Cross-platform dispatch for OS-specific window, power, and hotkey helpers."""

from PySide6.QtCore import QObject, Signal

from glass_gemini.config import IS_MAC, IS_WIN

if IS_WIN:
    from glass_gemini.win32 import (
        HotkeyListener,
        disable_power_throttling,
        enable_acrylic as enable_glass,
        exclude_from_capture,
        set_topmost,
    )

    def configure_app() -> None:
        pass

    def ensure_screen_recording_permission() -> bool:
        return True
elif IS_MAC:
    from glass_gemini.macos import (
        MacHotkeyListener as HotkeyListener,
        configure_app,
        disable_app_nap as disable_power_throttling,
        enable_blur as enable_glass,
        ensure_screen_recording_permission,
        exclude_from_capture,
        set_topmost,
    )
else:
    def configure_app() -> None:
        pass

    def ensure_screen_recording_permission() -> bool:
        return True
    def enable_glass(_win_id: int) -> bool:
        return False

    def set_topmost(_win_id: int, _on: bool) -> None:
        pass

    def disable_power_throttling() -> None:
        pass

    def exclude_from_capture(_win_id: int) -> bool:
        return False

    class HotkeyListener(QObject):
        pressed = Signal()
        auto_pressed = Signal()

        def start(self) -> None:
            pass
