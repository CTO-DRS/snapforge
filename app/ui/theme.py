"""Theme: palettes, stylesheet, icon helper."""
from PySide6.QtGui import QIcon

PALETTES = {
    "dark": {
        "bg": "#12141c", "panel": "#1a1d29", "panel2": "#20242f",
        "border": "#2a2f42", "text": "#e7e9f2", "muted": "#8b91a7",
        "accent": "#7c5cff", "accent2": "#22c3ae", "danger": "#ff5c7a",
        "sel": "#2c2450", "input": "#161923",
    },
    "light": {
        "bg": "#f3f4f9", "panel": "#ffffff", "panel2": "#f7f8fc",
        "border": "#dfe2ec", "text": "#22252f", "muted": "#6d7284",
        "accent": "#6d4df0", "accent2": "#0ea996", "danger": "#e0355b",
        "sel": "#ece7ff", "input": "#ffffff",
    },
}


def build_qss(theme: str = "dark") -> str:
    c = PALETTES.get(theme, PALETTES["dark"])
    return f"""
* {{ outline: none; }}
QWidget {{ background: {c['bg']}; color: {c['text']}; font-size: 13px;
  font-family: "Segoe UI", "Tahoma", "Noto Sans Arabic", "DejaVu Sans",
    sans-serif; }}
QLabel#heroTitle {{ font-size: 21px; font-weight: 700; }}
QLabel#muted {{ color: {c['muted']}; }}
QLabel#cardTitle {{ font-size: 14px; font-weight: 600; }}
QFrame#card {{ background: {c['panel']}; border: 1px solid {c['border']};
  border-radius: 12px; }}
QPushButton {{ background: {c['panel2']}; border: 1px solid {c['border']};
  border-radius: 8px; padding: 7px 14px; }}
QPushButton:hover {{ border-color: {c['accent']}; }}
QPushButton:pressed {{ background: {c['sel']}; }}
QPushButton:disabled {{ color: {c['muted']}; }}
QPushButton[variant="primary"] {{ background: {c['accent']}; color: #ffffff;
  border: none; font-weight: 600; }}
QPushButton[variant="primary"]:hover {{ background: #8d73ff; }}
QPushButton[variant="danger"] {{ background: {c['danger']}; color: #fff;
  border: none; font-weight: 600; }}
QPushButton[variant="ghost"] {{ background: transparent; border: none;
  color: {c['muted']}; padding: 6px; }}
QPushButton[variant="ghost"]:hover {{ color: {c['text']}; background: {c['panel2']}; }}
QToolButton {{ background: transparent; border: none; border-radius: 6px;
  padding: 5px; }}
QToolButton:hover {{ background: {c['panel2']}; }}
QToolButton:checked {{ background: {c['sel']}; border: 1px solid {c['accent']}; }}
QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox {{
  background: {c['input']}; border: 1px solid {c['border']};
  border-radius: 8px; padding: 6px 10px; selection-background-color: {c['accent']}; }}
QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus {{
  border-color: {c['accent']}; }}
QComboBox::drop-down {{ border: none; width: 24px; }}
QComboBox::down-arrow {{ image: none; border-left: 5px solid transparent;
  border-right: 5px solid transparent; border-top: 6px solid {c['muted']};
  margin-right: 8px; }}
QComboBox QAbstractItemView {{ background: {c['panel']};
  border: 1px solid {c['border']}; selection-background-color: {c['sel']}; }}
QSlider::groove:horizontal {{ height: 6px; background: {c['input']};
  border-radius: 3px; }}
QSlider::handle:horizontal {{ width: 14px; height: 14px; margin: -4px 0;
  border-radius: 7px; background: {c['accent']}; }}
QSlider::sub-page:horizontal {{ background: {c['accent']}; border-radius: 3px; }}
QProgressBar {{ background: {c['input']}; border: 1px solid {c['border']};
  border-radius: 7px; text-align: center; height: 16px; }}
QProgressBar::chunk {{ background: {c['accent']}; border-radius: 6px; }}
QListWidget {{ background: {c['panel']}; border: 1px solid {c['border']};
  border-radius: 10px; }}
QListWidget::item {{ padding: 6px; border-radius: 6px; }}
QListWidget::item:selected {{ background: {c['sel']}; color: {c['text']}; }}
QListWidget::item:hover {{ background: {c['panel2']}; }}
QListWidget#sidebar {{ background: transparent; border: none; }}
QListWidget#sidebar::item {{ padding: 10px 14px; margin: 2px 8px;
  border-radius: 8px; color: {c['muted']}; font-size: 13px; }}
QListWidget#sidebar::item:selected {{ background: {c['sel']};
  color: {c['text']}; border-left: 3px solid {c['accent']}; }}
QListWidget#sidebar::item:hover {{ color: {c['text']}; }}
QMenu {{ background: {c['panel']}; border: 1px solid {c['border']};
  border-radius: 8px; padding: 6px; }}
QMenu::item {{ padding: 6px 22px; border-radius: 6px; }}
QMenu::item:selected {{ background: {c['sel']}; }}
QToolTip {{ background: {c['panel']}; color: {c['text']};
  border: 1px solid {c['border']}; padding: 5px 8px; border-radius: 6px; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {c['border']};
  border-radius: 5px; min-height: 30px; }}
QScrollBar::handle:vertical:hover {{ background: {c['muted']}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
QScrollBar::handle:horizontal {{ background: {c['border']};
  border-radius: 5px; min-width: 30px; }}
QCheckBox {{ spacing: 8px; }}
QCheckBox::indicator {{ width: 16px; height: 16px; border-radius: 4px;
  border: 1px solid {c['border']}; background: {c['input']}; }}
QCheckBox::indicator:checked {{ background: {c['accent']};
  border-color: {c['accent']}; }}
QStatusBar {{ background: {c['panel']}; color: {c['muted']}; }}
QDialog {{ background: {c['bg']}; }}
"""


def apply_theme(app, theme: str = "dark"):
    app.setStyleSheet(build_qss(theme))


# legacy 'md.*' names -> Material Design Icons (mdi6) names
ICON_MAP = {
    "md.create": "mdi6.pencil",
    "md.highlight": "mdi6.format-color-highlight",
    "md.show_chart": "mdi6.vector-line",
    "md.arrow_forward": "mdi6.arrow-right",
    "md.crop_square": "mdi6.square-outline",
    "md.radio_button_unchecked": "mdi6.circle-outline",
    "md.text_format": "mdi6.format-text",
    "md.looks_one": "mdi6.numeric-1-circle",
    "md.blur_on": "mdi6.blur",
    "md.grid_on": "mdi6.grid",
    "md.crop_free": "mdi6.crop-free",
    "md.fullscreen": "mdi6.fullscreen",
    "md.web_asset": "mdi6.window-maximize",
    "md.videocam": "mdi6.video",
    "md.photo_camera": "mdi6.camera",
    "md.photo_library": "mdi6.image-multiple",
    "md.settings": "mdi6.cog",
    "md.undo": "mdi6.undo",
    "md.redo": "mdi6.redo",
    "md.rotate_left": "mdi6.rotate-left",
    "md.rotate_right": "mdi6.rotate-right",
    "md.flip": "mdi6.flip-horizontal",
    "md.aspect_ratio": "mdi6.resize",
    "md.zoom_out": "mdi6.magnify-minus",
    "md.zoom_in": "mdi6.magnify-plus",
    "md.content_copy": "mdi6.content-copy",
    "md.save": "mdi6.content-save",
    "md.refresh": "mdi6.refresh",
    "md.folder_open": "mdi6.folder-open",
    "md.open_in_new": "mdi6.open-in-new",
    "md.delete": "mdi6.delete",
    "md.edit": "mdi6.pencil",
    "md.insert_drive_file": "mdi6.file-outline",
    "md.link": "mdi6.link",
    "md.folder": "mdi6.folder",
    "md.pin": "mdi6.pin",
    "md.content_paste": "mdi6.content-paste",
    "md.text_recognition": "mdi6.text-recognition",
    "md.printer": "mdi6.printer",
    "md.auto_fix": "mdi6.auto-fix",
    "md.gray": "mdi6.image-filter-black-white",
    "md.pdf": "mdi6.file-pdf-box",
    "md.share": "mdi6.share-variant",
    "md.quick": "mdi6.bolt",
    "md.swap_vertical": "mdi6.arrow-up-down",
    "md.translate": "mdi6.translate",
    "md.select": "mdi6.cursor-default-pointer",
}


def icon(name: str, color: str = None, **kwargs) -> QIcon:
    """qtawesome wrapper with graceful fallback."""
    try:
        import qtawesome as qta
        from app.utils.settings import get_settings
        name = ICON_MAP.get(name, name)
        if color is None:
            color = PALETTES[get_settings().get("theme")]["text"]
        return qta.icon(name, color=color, **kwargs)
    except Exception:
        return QIcon()
