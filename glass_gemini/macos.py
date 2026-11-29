"""macOS helpers: vibrancy blur, always-on-top overlay, capture exclusion, App Nap, global hotkeys."""

import ctypes
import ctypes.util

from PySide6.QtCore import QObject, Signal

from glass_gemini.config import GLASS_MODE, IS_MAC

if IS_MAC:
    _objc = ctypes.cdll.LoadLibrary(ctypes.util.find_library("objc"))
    # Ensure AppKit and Foundation classes are registered with the ObjC runtime.
    ctypes.cdll.LoadLibrary("/System/Library/Frameworks/Foundation.framework/Foundation")
    ctypes.cdll.LoadLibrary("/System/Library/Frameworks/AppKit.framework/AppKit")
    _cg = ctypes.cdll.LoadLibrary("/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics")
    _carbon = ctypes.cdll.LoadLibrary("/System/Library/Frameworks/Carbon.framework/Carbon")

    _cg.CGPreflightScreenCaptureAccess.argtypes = []
    _cg.CGPreflightScreenCaptureAccess.restype = ctypes.c_bool
    _cg.CGRequestScreenCaptureAccess.argtypes = []
    _cg.CGRequestScreenCaptureAccess.restype = ctypes.c_bool

    _objc.objc_getClass.argtypes = [ctypes.c_char_p]
    _objc.objc_getClass.restype = ctypes.c_void_p
    _objc.sel_registerName.argtypes = [ctypes.c_char_p]
    _objc.sel_registerName.restype = ctypes.c_void_p
    _objc_msgSend_addr = ctypes.cast(_objc.objc_msgSend, ctypes.c_void_p).value

    def _cls(name: str) -> int:
        return _objc.objc_getClass(name.encode("ascii"))

    def _sel(name: str) -> int:
        return _objc.sel_registerName(name.encode("ascii"))

    def _msg(obj: int, sel_name: str, restype=ctypes.c_void_p, argtypes=(), *args):
        """arm64-safe objc_msgSend wrapper using an exact CFUNCTYPE signature."""
        fn = ctypes.CFUNCTYPE(restype, ctypes.c_void_p, ctypes.c_void_p, *argtypes)(_objc_msgSend_addr)
        return fn(obj, _sel(sel_name), *args)

    def _nsstring(text: str) -> int:
        return _msg(
            _cls("NSString"),
            "stringWithUTF8String:",
            ctypes.c_void_p,
            (ctypes.c_char_p,),
            text.encode("utf-8"),
        )

    def _nswindow(win_id: int) -> int | None:
        """Convert a Qt winId() (QNSView*) to its owning NSWindow*."""
        if not win_id:
            return None
        win = _msg(win_id, "window", ctypes.c_void_p)
        return win or None

    class _NSPoint(ctypes.Structure):
        _fields_ = [("x", ctypes.c_double), ("y", ctypes.c_double)]

    class _NSSize(ctypes.Structure):
        _fields_ = [("width", ctypes.c_double), ("height", ctypes.c_double)]

    class _NSRect(ctypes.Structure):
        _fields_ = [("origin", _NSPoint), ("size", _NSSize)]

    class _EventTypeSpec(ctypes.Structure):
        _fields_ = [("eventClass", ctypes.c_uint32), ("eventKind", ctypes.c_uint32)]

    class _EventHotKeyID(ctypes.Structure):
        _fields_ = [("signature", ctypes.c_uint32), ("id", ctypes.c_uint32)]

    _EVENT_HANDLER_PROC = ctypes.CFUNCTYPE(ctypes.c_int32, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p)

    _carbon.GetApplicationEventTarget.argtypes = []
    _carbon.GetApplicationEventTarget.restype = ctypes.c_void_p

    _carbon.InstallEventHandler.argtypes = [
        ctypes.c_void_p,
        _EVENT_HANDLER_PROC,
        ctypes.c_uint32,
        ctypes.POINTER(_EventTypeSpec),
        ctypes.c_void_p,
        ctypes.POINTER(ctypes.c_void_p),
    ]
    _carbon.InstallEventHandler.restype = ctypes.c_int32

    _carbon.RegisterEventHotKey.argtypes = [
        ctypes.c_uint32,
        ctypes.c_uint32,
        _EventHotKeyID,
        ctypes.c_void_p,
        ctypes.c_uint32,
        ctypes.POINTER(ctypes.c_void_p),
    ]
    _carbon.RegisterEventHotKey.restype = ctypes.c_int32

    _carbon.GetEventParameter.argtypes = [
        ctypes.c_void_p,
        ctypes.c_uint32,
        ctypes.c_uint32,
        ctypes.POINTER(ctypes.c_uint32),
        ctypes.c_uint32,
        ctypes.POINTER(ctypes.c_uint32),
        ctypes.c_void_p,
    ]
    _carbon.GetEventParameter.restype = ctypes.c_int32

    _app_nap_token = None
    _blur_views: dict[int, int] = {}


def enable_blur(win_id: int) -> bool:
    """Apply macOS NSVisualEffectView behind-window blur when GLASS_MODE != 'none'."""
    if not IS_MAC or GLASS_MODE == "none":
        return False
    try:
        nswin = _nswindow(win_id)
        if not nswin:
            return False
        content_view = _msg(nswin, "contentView", ctypes.c_void_p)
        if not content_view:
            return False

        if win_id not in _blur_views:
            bounds = _msg(content_view, "bounds", _NSRect)
            vev_alloc = _msg(_cls("NSVisualEffectView"), "alloc", ctypes.c_void_p)
            vev = _msg(vev_alloc, "initWithFrame:", ctypes.c_void_p, (_NSRect,), bounds)
            # NSViewWidthSizable (2) | NSViewHeightSizable (16)
            _msg(vev, "setAutoresizingMask:", None, (ctypes.c_uint64,), 2 | 16)
            # NSVisualEffectBlendingModeBehindWindow = 0
            _msg(vev, "setBlendingMode:", None, (ctypes.c_int64,), 0)
            # NSVisualEffectStateActive = 1 (stay blurred even when unfocused)
            _msg(vev, "setState:", None, (ctypes.c_int64,), 1)
            # NSVisualEffectMaterialHUDWindow = 13 (dark translucent glass)
            _msg(vev, "setMaterial:", None, (ctypes.c_int64,), 13)
            # Rounded corners to match paintEvent (radius 8)
            _msg(vev, "setWantsLayer:", None, (ctypes.c_bool,), True)
            layer = _msg(vev, "layer", ctypes.c_void_p)
            if layer:
                _msg(layer, "setCornerRadius:", None, (ctypes.c_double,), 8.0)
                _msg(layer, "setMasksToBounds:", None, (ctypes.c_bool,), True)
            # NSWindowBelow = -1 -> place behind Qt's subviews
            _msg(
                content_view,
                "addSubview:positioned:relativeTo:",
                None,
                (ctypes.c_void_p, ctypes.c_int64, ctypes.c_void_p),
                vev,
                -1,
                None,
            )
            _blur_views[win_id] = vev
        return True
    except Exception:
        return False


def configure_app() -> None:
    """Switch to Accessory activation policy (LSUIElement) so macOS allows floating over full-screen Spaces."""
    if not IS_MAC:
        return
    try:
        nsapp = _msg(_cls("NSApplication"), "sharedApplication", ctypes.c_void_p)
        if nsapp:
            # NSApplicationActivationPolicyAccessory = 1
            _msg(nsapp, "setActivationPolicy:", ctypes.c_bool, (ctypes.c_int64,), 1)
    except Exception:
        pass


def set_topmost(win_id: int, on: bool) -> None:
    """Keep the overlay floating above all apps, across Spaces and full-screen windows."""
    if not IS_MAC:
        return
    try:
        nswin = _nswindow(win_id)
        if not nswin:
            return
        # Qt.Tool creates an NSPanel which hides on app deactivation by default; prevent that.
        if _msg(nswin, "respondsToSelector:", ctypes.c_bool, (ctypes.c_void_p,), _sel("setHidesOnDeactivate:")):
            _msg(nswin, "setHidesOnDeactivate:", None, (ctypes.c_bool,), False)
        # Add NSWindowStyleMaskNonactivatingPanel (1 << 7) so interacting with the overlay
        # does not switch Spaces away from a full-screen app.
        if on:
            mask = _msg(nswin, "styleMask", ctypes.c_uint64)
            _msg(nswin, "setStyleMask:", None, (ctypes.c_uint64,), mask | (1 << 7))
        # NSStatusWindowLevel = 25 floats above full-screen apps; NSNormalWindowLevel = 0.
        _msg(nswin, "setLevel:", None, (ctypes.c_int64,), 25 if on else 0)
        # CanJoinAllSpaces (1 << 0) | Stationary (1 << 4) | IgnoresCycle (1 << 6) | FullScreenAuxiliary (1 << 8)
        behavior = (1 << 0) | (1 << 4) | (1 << 6) | (1 << 8) if on else 0
        _msg(nswin, "setCollectionBehavior:", None, (ctypes.c_uint64,), behavior)
        # Avoid rectangular macOS shadow around the transparent frameless overlay.
        _msg(nswin, "setHasShadow:", None, (ctypes.c_bool,), False)
        if on:
            _msg(nswin, "orderFrontRegardless", None)
    except Exception:
        pass


def disable_app_nap() -> None:
    """Prevent macOS App Nap from throttling auto-screenshot timers in the background."""
    global _app_nap_token
    if not IS_MAC or _app_nap_token is not None:
        return
    try:
        proc_info = _msg(_cls("NSProcessInfo"), "processInfo", ctypes.c_void_p)
        # NSActivityUserInitiatedAllowingIdleSystemSleep = 0x00FFFFFF & ~(1 << 20)
        reason = _nsstring("Glass Gemini auto-screenshot timer")
        _app_nap_token = _msg(
            proc_info,
            "beginActivityWithOptions:reason:",
            ctypes.c_void_p,
            (ctypes.c_uint64, ctypes.c_void_p),
            0x00EFFFFF,
            reason,
        )
        if _app_nap_token:
            _msg(_app_nap_token, "retain", ctypes.c_void_p)
    except Exception:
        pass


def ensure_screen_recording_permission() -> bool:
    """Check macOS Screen Recording permission; trigger the system prompt if not granted."""
    if not IS_MAC:
        return True
    try:
        if _cg.CGPreflightScreenCaptureAccess():
            return True
        _cg.CGRequestScreenCaptureAccess()
        return False
    except Exception:
        return True


def exclude_from_capture(win_id: int) -> bool:
    """Hide this window from screenshots / screen share via NSWindowSharingNone."""
    if not IS_MAC:
        return False
    try:
        nswin = _nswindow(win_id)
        if not nswin:
            return False
        # NSWindowSharingNone = 0
        _msg(nswin, "setSharingType:", None, (ctypes.c_uint64,), 0)
        return True
    except Exception:
        return False


class MacHotkeyListener(QObject):
    """Global macOS hotkeys via Carbon RegisterEventHotKey (no Accessibility needed)."""

    pressed = Signal()  # Cmd+Option+G: show / hide
    auto_pressed = Signal()  # Ctrl+Option+A: toggle auto screenshots

    def __init__(self, parent=None):
        super().__init__(parent)
        self._handler_cb = None
        self._handler_ref = ctypes.c_void_p()
        self._hotkey_refs: list[ctypes.c_void_p] = []

    def start(self) -> None:
        if not IS_MAC:
            return
        try:
            kEventClassKeyboard = 0x6B657962  # 'keyb'
            kEventHotKeyPressed = 5
            kEventParamDirectObject = 0x2D2D2D2D  # '----'
            typeEventHotKeyID = 0x686B6964  # 'hkid'
            cmdKey = 1 << 8
            optionKey = 1 << 11
            controlKey = 1 << 12
            sig = 0x474C5353  # 'GLSS'

            signals = {
                1: ("Cmd+Option+G", 0x05, cmdKey | optionKey, self.pressed),  # kVK_ANSI_G
                2: ("Ctrl+Option+A", 0x00, controlKey | optionKey, self.auto_pressed),  # kVK_ANSI_A
            }

            def _on_hotkey(_next_handler, event_ref, _user_data) -> int:
                hk_id = _EventHotKeyID()
                err = _carbon.GetEventParameter(
                    event_ref,
                    kEventParamDirectObject,
                    typeEventHotKeyID,
                    None,
                    ctypes.sizeof(hk_id),
                    None,
                    ctypes.byref(hk_id),
                )
                if err == 0 and hk_id.signature == sig and hk_id.id in signals:
                    signals[hk_id.id][3].emit()
                return 0

            # Keep a reference to the ctypes callback so it is never garbage-collected.
            self._handler_cb = _EVENT_HANDLER_PROC(_on_hotkey)
            spec = _EventTypeSpec(kEventClassKeyboard, kEventHotKeyPressed)
            target = _carbon.GetApplicationEventTarget()
            status = _carbon.InstallEventHandler(
                target, self._handler_cb, 1, ctypes.byref(spec), None, ctypes.byref(self._handler_ref)
            )
            if status != 0:
                print(f"Could not install macOS hotkey handler (OSStatus {status}).")
                return

            for hid, (label, key_code, mods, _sig) in signals.items():
                hk_ref = ctypes.c_void_p()
                hk_id = _EventHotKeyID(sig, hid)
                err = _carbon.RegisterEventHotKey(
                    key_code, mods, hk_id, target, 0, ctypes.byref(hk_ref)
                )
                if err == 0:
                    self._hotkey_refs.append(hk_ref)
                else:
                    print(f"{label} could not be registered (OSStatus {err}); that hotkey is disabled.")
        except Exception as e:
            print(f"macOS global hotkeys disabled: {e}")
