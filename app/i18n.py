"""Bilingual UI strings (English / Arabic) + layout direction.

All user-facing strings go through tr()/trf(). Language changes apply on
restart (standard practice); direction is applied at startup in main().
"""
from PySide6.QtCore import Qt

_STRINGS = {
    # ---- navigation ----
    "nav.capture": ("Capture", "الالتقاط"),
    "nav.record": ("Record", "التسجيل"),
    "nav.gallery": ("Gallery", "المعرض"),
    "nav.settings": ("Settings", "الإعدادات"),

    # ---- capture page ----
    "capture.title": ("What do you want to capture?", "ماذا تريد أن تلتقط؟"),
    "capture.subtitle": ("Press a hotkey anytime — even when {app} is in the tray.",
                         "اضغط اختصارًا في أي وقت — حتى عندما يكون {app} في شريط النظام"),
    "capture.region": ("Region snip", "قص منطقة"),
    "capture.region.desc": ("Drag to select any area", "اسحب لتحديد أي منطقة"),
    "capture.fullscreen": ("Full screen", "شاشة كاملة"),
    "capture.fullscreen.desc": ("Capture an entire monitor", "التقاط شاشة كاملة"),
    "capture.window": ("Window", "نافذة"),
    "capture.window.desc": ("Capture the window under the cursor",
                            "التقاط النافذة تحت مؤشر الفأرة"),
    "capture.record": ("Record screen", "تسجيل الشاشة"),
    "capture.record.desc": ("Region or full-screen video + audio",
                            "فيديو لمنطقة أو شاشة كاملة مع الصوت"),
    "capture.pin": ("Pin to screen", "تثبيت على الشاشة"),
    "capture.pin.desc": ("Keep a snapshot floating above your work",
                         "لقطة تظل عائمة فوق نوافذك أثناء العمل"),
    "capture.delay": ("Delay", "تأخير"),
    "capture.recent": ("Recent captures", "أحدث الالتقاطات"),
    "common.start": ("Start", "ابدأ"),

    # ---- record page ----
    "record.title": ("Record your screen", "سجّل شاشتك"),
    "record.source": ("Source", "المصدر"),
    "record.source.full": ("Full screen", "شاشة كاملة"),
    "record.source.region": ("Selected region", "منطقة محددة"),
    "record.monitor": ("Monitor", "الشاشة"),
    "record.fps": ("Frame rate", "معدل الإطارات"),
    "record.audio": ("Audio", "الصوت"),
    "audio.none": ("No audio", "بدون صوت"),
    "audio.mic": ("Microphone", "ميكروفون"),
    "audio.system": ("System sound", "صوت النظام"),
    "audio.both": ("Mic + System", "ميكروفون + النظام"),
    "record.quality": ("Quality", "الجودة"),
    "quality.high": ("High", "عالية"),
    "quality.medium": ("Medium", "متوسطة"),
    "quality.low": ("Low", "منخفضة"),
    "record.countdown": ("Countdown", "عد تنازلي"),
    "record.cursor": ("Highlight mouse cursor", "إبراز مؤشر الفأرة"),
    "record.start": ("  ●  Start recording", "  ●  ابدأ التسجيل"),
    "state.ready": ("Ready", "جاهز"),
    "state.recording": ("● Recording  {t}", "● جارٍ التسجيل  {t}"),
    "state.paused": ("⏸ Paused  {t}", "⏸ متوقف مؤقتًا  {t}"),
    "state.processing": ("Processing video…", "جارٍ معالجة الفيديو…"),
    "record.recent": ("Recent recordings", "أحدث التسجيلات"),

    # ---- settings ----
    "settings.title": ("Settings", "الإعدادات"),
    "settings.general": ("General", "عام"),
    "settings.savefolder": ("Save folder", "مجلد الحفظ"),
    "settings.language": ("Language", "اللغة"),
    "settings.restart_hint": ("Restart SnapForge to fully apply the language.",
                              "أعد تشغيل SnapForge لتطبيق اللغة بالكامل."),
    "settings.theme": ("Theme", "المظهر"),
    "theme.dark": ("Dark", "داكن"),
    "theme.light": ("Light", "فاتح"),
    "settings.tray": ("Close button minimizes to tray",
                      "زر الإغلاق يخفي التطبيق إلى شريط النظام"),
    "settings.autocopy": ("Copy every capture to clipboard automatically",
                          "نسخ كل لقطة إلى الحافظة تلقائيًا"),
    "settings.autoeditor": ("Open editor right after each capture",
                            "فتح المحرر مباشرة بعد كل لقطة"),
    "settings.autostart": ("Start SnapForge when Windows starts",
                           "تشغيل SnapForge عند إقلاع ويندوز"),
    "settings.screenshots": ("Screenshots", "اللقطات"),
    "settings.format": ("Format", "الصيغة"),
    "fmt.png": ("PNG (lossless)", "PNG (بدون فقد)"),
    "fmt.jpg": ("JPEG (smaller)", "JPEG (أصغر حجمًا)"),
    "settings.jpgq": ("JPEG quality", "جودة JPEG"),
    "settings.recdefaults": ("Recording defaults", "إعدادات التسجيل الافتراضية"),
    "settings.hotkeys": ("Global hotkeys (work system-wide on Windows)",
                         "الاختصارات العامة (تعمل في كل النظام على ويندوز)"),
    "hotkey.snip": ("Region snip", "قص منطقة"),
    "hotkey.fullscreen": ("Full screen", "شاشة كاملة"),
    "hotkey.window": ("Window capture", "التقاط نافذة"),
    "hotkey.record": ("Record", "تسجيل"),
    "hotkey.stop": ("Stop recording", "إيقاف التسجيل"),
    "settings.about": ("About", "حول"),
    "about.text": ("{app} {v} — Capture. Record. Edit. All in one.\n"
                   "Built with PySide6, OpenCV, mss and ffmpeg.",
                   "{app} {v} — لقطة، تسجيل، تحرير — كل ذلك في تطبيق واحد.\n"
                   "مبني بـ PySide6 و OpenCV و mss و ffmpeg."),

    # ---- gallery ----
    "gallery.title": ("Gallery", "المعرض"),
    "filter.all": ("All", "الكل"),
    "filter.screenshots": ("Screenshots", "اللقطات"),
    "filter.recordings": ("Recordings", "التسجيلات"),
    "filter.exports": ("Exports", "الصادرات"),
    "gallery.search": ("Search…", "بحث…"),
    "gallery.refresh": ("Refresh", "تحديث"),
    "gallery.open_folder": ("Open folder", "فتح المجلد"),
    "gallery.files": ("{n} files", "{n} ملفًا"),
    "gallery.open": ("Open", "فتح"),
    "gallery.edit_editor": ("Edit in editor", "تحرير في المحرر"),
    "gallery.open_veditor": ("Open in video editor", "فتح في محرر الفيديو"),
    "gallery.copy_image": ("Copy image", "نسخ الصورة"),
    "gallery.reveal": ("Reveal in folder", "إظهار في المجلد"),
    "gallery.rename": ("Rename", "إعادة تسمية"),
    "gallery.copy_path": ("Copy path", "نسخ المسار"),
    "gallery.delete": ("Delete", "حذف"),
    "gallery.new_name": ("New name:", "الاسم الجديد:"),
    "gallery.delete_q": ("Delete {name}?", "حذف {name}؟"),
    "gallery.rename_failed": ("Rename failed:\n{err}", "فشلت إعادة التسمية:\n{err}"),
    "gallery.delete_failed": ("Delete failed:\n{err}", "فشل الحذف:\n{err}"),

    # ---- editor ----
    "editor.title": ("Editor", "المحرر"),
    "tool.pen": ("Pen", "قلم"),
    "tool.pen.hint": ("Pen — drag to draw", "قلم — اسحب للرسم"),
    "tool.marker": ("Marker", "فوسفوري"),
    "tool.marker.hint": ("Highlighter — translucent strokes",
                         "فوسفوري — خطوط شبه شفافة"),
    "tool.line": ("Line", "خط"),
    "tool.line.hint": ("Line", "خط"),
    "tool.arrow": ("Arrow", "سهم"),
    "tool.arrow.hint": ("Arrow", "سهم"),
    "tool.rect": ("Rectangle", "مستطيل"),
    "tool.rect.hint": ("Rectangle", "مستطيل"),
    "tool.ellipse": ("Ellipse", "دائرة"),
    "tool.ellipse.hint": ("Ellipse", "دائرة"),
    "tool.text": ("Text", "نص"),
    "tool.text.hint": ("Text — click to type, Esc to finish",
                       "نص — انقر للكتابة و Esc للإنهاء"),
    "tool.num": ("Numbers", "أرقام"),
    "tool.num.hint": ("Step numbers — click to place",
                      "أرقام خطوات — انقر للوضع"),
    "tool.blur": ("Blur", "تمويه"),
    "tool.blur.hint": ("Blur region — drag a rectangle",
                       "تمويه منطقة — اسحب مستطيلًا"),
    "tool.pixel": ("Pixelate", "بكسلة"),
    "tool.pixel.hint": ("Pixelate region — drag a rectangle",
                        "بكسلة منطقة — اسحب مستطيلًا"),
    "tool.crop": ("Crop", "قص"),
    "tool.crop.hint": ("Crop — drag a rectangle, then Apply",
                       "قص — اسحب مستطيلًا ثم طبّق"),
    "editor.undo": ("Undo (Ctrl+Z)", "تراجع (Ctrl+Z)"),
    "editor.redo": ("Redo (Ctrl+Y)", "إعادة (Ctrl+Y)"),
    "editor.rotate_l": ("Rotate left", "تدوير يسارًا"),
    "editor.rotate_r": ("Rotate right", "تدوير يمينًا"),
    "editor.flip_h": ("Flip horizontal", "قلب أفقي"),
    "editor.flip_v": ("Flip vertical", "قلب رأسي"),
    "editor.resize": ("Resize…", "تغيير الحجم…"),
    "editor.zoom_out": ("Zoom out", "تصغير"),
    "editor.zoom_in": ("Zoom in", "تكبير"),
    "editor.fit": ("Fit to window", "ملاءمة النافذة"),
    "editor.copy": ("Copy image (Ctrl+Shift+C)", "نسخ الصورة (Ctrl+Shift+C)"),
    "editor.save": ("Save (Ctrl+S)", "حفظ (Ctrl+S)"),
    "editor.save_as": ("Save as…", "حفظ باسم…"),
    "editor.pin": ("Pin to screen", "تثبيت على الشاشة"),
    "editor.paste": ("Paste image from clipboard (Ctrl+V)",
                     "لصق صورة من الحافظة (Ctrl+V)"),
    "editor.fill": ("Fill", "تعبئة"),
    "editor.fill_tip": ("Fill shapes", "تعبئة الأشكال"),
    "editor.size_tip": ("Stroke size", "سماكة الخط"),
    "editor.custom_color": ("Custom color…", "لون مخصص…"),
    "editor.copied": ("Copied to clipboard", "نُسخ إلى الحافظة"),
    "editor.saved": ("Saved: {name}", "تم الحفظ: {name}"),
    "editor.save_fail": ("Could not save the image.", "تعذر حفظ الصورة."),
    "editor.resize_q": ("Scale % (current {w}×{h})",
                        "النسبة % (الحالي {w}×{h})"),
    "editor.resize_title": ("Resize", "تغيير الحجم"),
    "editor.close_q": ("Save changes before closing?",
                       "حفظ التغييرات قبل الإغلاق؟"),
    "editor.no_image": ("No image", "لا توجد صورة"),
    "editor.crop_apply": ("Apply crop ✓", "تطبيق القص ✓"),
    "editor.ocr": ("Extract text (OCR)", "استخراج النص (OCR)"),
    "editor.ocr_title": ("Extracted text", "النص المستخرج"),
    "editor.ocr_unavailable": ("OCR is not available in this build.",
                               "OCR غير متوفر في هذه النسخة."),
    "editor.ocr_running": ("Running OCR…", "جارٍ استخراج النص…"),
    "editor.ocr_empty": ("No text found in this image.",
                         "لم يُعثر على نص في هذه الصورة."),
    "editor.ocr_failed": ("OCR failed:\n{err}", "فشل استخراج النص:\n{err}"),
    "editor.print": ("Print…", "طباعة…"),
    "editor.print_fail": ("Could not open the print dialog.",
                          "تعذر فتح نافذة الطباعة."),
    "ocr.language": ("OCR language", "لغة OCR"),
    "ocr.eng": ("English", "الإنجليزية"),
    "ocr.ara": ("العربية", "العربية"),
    "ocr.both": ("English + العربية", "English + العربية"),
    "updates.check_now": ("Check for updates now", "فحص التحديثات الآن"),
    "updates.checking": ("Checking…", "جارٍ الفحص…"),
    "updates.up_to_date": ("SnapForge is up to date (v{v}).",
                           "SnapForge محدَّث لآخر إصدار (v{v})."),
    "updates.new_avail": ("New version {v} available!\n{url}",
                          "إصدار جديد {v} متوفر!\n{url}"),
    "updates.check_failed": ("Could not check for updates (offline?).",
                             "تعذر فحص التحديثات (غير متصل؟)."),

    # ---- video editor ----
    "vedit.title": ("Video Editor", "محرر الفيديو"),
    "vedit.no_file": ("(no file)", "(لا يوجد ملف)"),
    "vedit.no_video": ("No video loaded", "لا يوجد فيديو"),
    "vedit.trim": ("Trim", "قص زمني"),
    "vedit.set_in": ("Set In", "ضبط البداية"),
    "vedit.set_out": ("Set Out", "ضبط النهاية"),
    "vedit.apply_trim": ("Apply trim", "تطبيق القص"),
    "vedit.speed": ("Speed", "السرعة"),
    "vedit.apply_speed": ("Apply speed", "تطبيق السرعة"),
    "vedit.export": ("Export", "تصدير"),
    "vedit.gif_fps": ("GIF fps", "إطارات GIF"),
    "vedit.width": ("width", "العرض"),
    "vedit.export_gif": ("Export GIF", "تصدير GIF"),
    "vedit.mute": ("Remove audio (mute copy)", "إزالة الصوت"),
    "vedit.convert": ("Convert", "تحويل"),
    "vedit.quality": ("Quality", "الجودة"),
    "vedit.compress": ("Compress", "ضغط"),
    "vedit.rotate": ("Rotate", "تدوير"),
    "vedit.apply_rotate": ("Apply rotation", "تطبيق التدوير"),
    "vedit.frames": ("Frames", "إطارات"),
    "vedit.extract_frame": ("Extract frame", "استخراج إطار"),
    "vedit.copy_frame": ("Copy frame", "نسخ الإطار"),
    "vedit.open_exports": ("Open exports folder", "فتح مجلد الصادرات"),
    "vedit.select_crop": ("Select crop area", "تحديد منطقة الاقتصاص"),
    "vedit.apply_crop": ("Apply crop  ({w}×{h})", "تطبيق الاقتصاص  ({w}×{h})"),
    "vedit.drag_hint": ("Drag on preview…", "اسحب على المعاينة…"),
    "vedit.select_first": ("Select a crop area first — click \"Select crop "
                           "area\", then drag on the preview.",
                           "حدد منطقة الاقتصاص أولًا — انقر \"تحديد منطقة "
                           "الاقتصاص\" ثم اسحب على المعاينة."),
    "vedit.trim_short": ("Trim range is too short.", "مدى القص قصير جدًا."),
    "vedit.op_failed": ("Operation failed:\n{err}", "فشلت العملية:\n{err}"),
    "vedit.done": ("Done: {path}", "تم: {path}"),
    "vedit.frame_saved": ("Frame saved: {name}", "حُفظ الإطار: {name}"),
    "vedit.frame_copied": ("Frame copied", "نُسخ الإطار"),
    "vedit.busy": ("{app} — {op}…", "{app} — {op}…"),
    "op.trimming": ("Trimming", "جارٍ القص"),
    "op.speed": ("Changing speed", "جارٍ تغيير السرعة"),
    "op.crop": ("Cropping", "جارٍ الاقتصاص"),
    "op.rotate": ("Rotating", "جارٍ التدوير"),
    "op.gif": ("Exporting GIF", "جارٍ تصدير GIF"),
    "op.convert": ("Converting to {fmt}", "جارٍ التحويل إلى {fmt}"),
    "op.compress": ("Compressing", "جارٍ الضغط"),
    "op.mute": ("Removing audio", "جارٍ إزالة الصوت"),

    # ---- tray / main ----
    "tray.snip": ("New region snip", "قص منطقة جديدة"),
    "tray.fullscreen": ("Full screen shot", "لقطة شاشة كاملة"),
    "tray.window": ("Capture window", "التقاط نافذة"),
    "tray.pin": ("Pin region to screen", "تثبيت منطقة على الشاشة"),
    "tray.record": ("Record screen", "تسجيل الشاشة"),
    "tray.stop": ("Stop recording", "إيقاف التسجيل"),
    "tray.open": ("Open SnapForge", "فتح SnapForge"),
    "tray.quit": ("Quit", "خروج"),
    "toast.rec_saved": ("Recording saved — {path}", "حُفظ التسجيل — {path}"),
    "toast.rec_failed": ("Recording failed: {err}", "فشل التسجيل: {err}"),
    "toast.capture_failed": ("Capture failed — no screen grab available.",
                             "فشل الالتقاط — لا يمكن الوصول إلى الشاشة."),
    "toast.save_failed": ("Could not save the screenshot.",
                          "تعذر حفظ اللقطة."),
    "toast.shot_saved": ("Screenshot saved — {name}", "حُفظت اللقطة — {name}"),
    "toast.already_rec": ("A recording is already in progress.",
                          "يوجد تسجيل قيد التنفيذ بالفعل."),
    "toast.stop_first": ("Stop the recording first.", "أوقف التسجيل أولًا."),
    "toast.no_monitor": ("No monitor found.", "لا توجد شاشة."),
    "toast.cant_start": ("Could not start the recording.",
                         "تعذر بدء التسجيل."),
    "toast.tray_hint": ("{app} keeps running in the tray — right-click the "
                        "tray icon to quit.",
                        "{app} يظل يعمل في شريط النظام — انقر بزر الفأرة "
                        "الأيمن على الأيقونة للخروج."),
    "toast.quit_q": ("A recording is in progress. Quit anyway?",
                     "يوجد تسجيل قيد التنفيذ. الخروج على أي حال؟"),
    "toast.new_version": ("New version {v} available!\n{url}",
                          "إصدار جديد {v} متوفر!\n{url}"),
    "state.fps": ("{t}  ·  {fps} fps", "{t}  ·  {fps} إطار/ث"),
    "status.hotkeys_on": ("Hotkeys active", "الاختصارات العامة مفعّلة"),
    "status.hotkeys_off": ("Global hotkeys unavailable on this system",
                           "الاختصارات العامة غير متاحة على هذا النظام"),
    "single_instance": ("{app} is already running — check the system tray.",
                        "{app} يعمل بالفعل — تحقق من شريط النظام."),

    # ---- misc widgets ----
    "overlay.capture": ("✓  Capture", "✓  التقط"),
    "overlay.window": ("Window", "نافذة"),
    "countdown.hint": ("Recording starts — Esc to cancel",
                       "يبدأ التسجيل — Esc للإلغاء"),
    "update.check_failed": ("", ""),
}


def current_lang() -> str:
    try:
        from app.utils.settings import get_settings
        return get_settings().get("language", "en")
    except Exception:
        return "en"


def tr(key: str) -> str:
    entry = _STRINGS.get(key)
    if entry is None:
        return key
    en, ar = entry
    return ar if current_lang() == "ar" else en


def trf(key: str, **kw) -> str:
    return tr(key).format(**kw)


def apply_language(app):
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QFont
    if current_lang() == "ar":
        app.setLayoutDirection(Qt.RightToLeft)
        # Arabic reads better slightly larger
        f = QFont("Segoe UI")
        f.setPointSize(10)
        app.setFont(f)
    else:
        app.setLayoutDirection(Qt.LeftToRight)
