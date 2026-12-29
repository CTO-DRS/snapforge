"""Global hotkeys (Windows). Callbacks are marshalled to the Qt main thread."""
from PySide6.QtCore import QObject, Signal

DEFAULT_BINDINGS = {
    "snip": "ctrl+alt+s",
    "fullscreen": "ctrl+alt+f",
    "window": "ctrl+alt+w",
    "record": "ctrl+alt+r",
    "stop": "ctrl+alt+x",
}


class HotkeyManager(QObject):
    triggered = Signal(str)  # action key, e.g. "snip"

    def __init__(self):
        super().__init__()
        self.available = False
        self._bindings = {}
        self._kb = None

    def start(self):
        try:
            import keyboard
            self._kb = keyboard
            self.available = True
        except Exception:
            self.available = False
        return self.available

    def apply_bindings(self, bindings: dict):
        """bindings: action -> combo string ('ctrl+alt+s')."""
        self._bindings = dict(bindings)
        if not self.available or self._kb is None:
            return
        try:
            self._kb.unhook_all_hotkeys()
        except Exception:
            pass
        for action, combo in bindings.items():
            if not combo:
                continue
            try:
                self._kb.add_hotkey(
                    combo, lambda a=action: self.triggered.emit(a),
                    suppress=False)
            except Exception:
                continue

    def combo_for(self, action) -> str:
        return self._bindings.get(action, "")
