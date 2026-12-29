"""Windows-specific helpers: window detection under cursor, autostart.
All functions degrade gracefully (return None/False) on other platforms."""
import ctypes
import sys

IS_WINDOWS = sys.platform == "win32"


def _user32():
    if not IS_WINDOWS:
        return None
    return ctypes.windll.user32


def get_window_rect_under_cursor():
    """Window under the mouse cursor.
    Returns (logical_rect: QRect, physical: dict) or None."""
    if not IS_WINDOWS:
        return None
    try:
        user32 = _user32()

        class POINT(ctypes.Structure):
            _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]

        class RECT(ctypes.Structure):
            _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long),
                        ("right", ctypes.c_long), ("bottom", ctypes.c_long)]

        pt = POINT()
        user32.GetCursorPos(ctypes.byref(pt))
        hwnd = user32.WindowFromPoint(pt)
        if not hwnd:
            return None
        # climb to the top-level window
        GA_ROOT = 2
        hwnd = user32.GetAncestor(hwnd, GA_ROOT) or hwnd
        try:
            DWMWA_EXTENDED_FRAME_BOUNDS = 9
            rect = RECT()
            dwm = ctypes.windll.dwmapi
            if dwm.DwmGetWindowAttribute(
                    ctypes.c_void_p(hwnd), DWMWA_EXTENDED_FRAME_BOUNDS,
                    ctypes.byref(rect), ctypes.sizeof(rect)) == 0:
                left, top, right, bottom = rect.left, rect.top, rect.right, rect.bottom
            else:
                raise OSError
        except Exception:
            rect = RECT()
            user32.GetWindowRect(hwnd, ctypes.byref(rect))
            left, top, right, bottom = rect.left, rect.top, rect.right, rect.bottom
        physical = {"left": left, "top": top,
                    "width": right - left, "height": bottom - top}
        from app.core.capture import physical_to_logical_rect
        logical = physical_to_logical_rect(physical)
        return logical, physical
    except Exception:
        return None


def set_autostart(enabled: bool, exe_path: str | None = None):
    """Persist a Run-key entry so SnapForge starts with Windows."""
    if not IS_WINDOWS:
        return False
    try:
        import winreg
        key = winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Run",
            0, winreg.KEY_SET_VALUE)
        try:
            if enabled:
                path = exe_path or sys.executable
                if getattr(sys, "frozen", False):
                    path = sys.executable
                else:
                    path = f'"{sys.executable}" "{sys.argv[0]}"'
                winreg.SetValueEx(key, "SnapForge", 0, winreg.REG_SZ, path)
            else:
                try:
                    winreg.DeleteValue(key, "SnapForge")
                except FileNotFoundError:
                    pass
        finally:
            winreg.CloseKey(key)
        return True
    except Exception:
        return False


def recycle_file(path) -> bool:
    """Move a file to the Recycle Bin (SHFileOperationW with FOF_ALLOWUNDO).

    Returns False on non-Windows systems or on failure — callers should
    fall back to a permanent delete."""
    if not IS_WINDOWS:
        return False
    try:
        import ctypes
        from ctypes import wintypes

        class SHFILEOPSTRUCTW(ctypes.Structure):
            _fields_ = [
                ("hwnd", wintypes.HWND),
                ("wFunc", ctypes.c_uint),
                ("pFrom", ctypes.c_wchar_p),
                ("pTo", ctypes.c_wchar_p),
                ("fFlags", ctypes.c_uint16),
                ("fAnyOperationsAborted", wintypes.BOOL),
                ("hNameMappings", ctypes.c_void_p),
                ("lpszProgressTitle", ctypes.c_wchar_p),
            ]

        FO_DELETE = 3
        FOF_ALLOWUNDO = 0x40
        FOF_NOCONFIRMATION = 0x10
        FOF_SILENT = 0x4
        op = SHFILEOPSTRUCTW()
        op.wFunc = FO_DELETE
        op.pFrom = str(path) + "\0"
        op.pTo = None
        op.fFlags = FOF_ALLOWUNDO | FOF_NOCONFIRMATION | FOF_SILENT
        res = ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op))
        return res == 0 and not op.fAnyOperationsAborted
    except Exception:
        return False
