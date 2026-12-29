<div align="center">

# 📸 SnapForge

**لقطة. سجّل. عدّل — كل ذلك في تطبيق واحد.**
**Capture. Record. Edit. All in one.**

تطبيق ويندوز مفتوح المصدر للقطات الشاشة وتسجيل الشاشة مع محرر متكامل.

</div>

---

## 🖼️ لقطات من التطبيق | Screenshots

| الصفحة الرئيسية | محرر الصور |
|:---:|:---:|
| ![Capture home](docs/screenshots/01_capture_home.png) | ![Image editor](docs/screenshots/05_image_editor.png) |
| **محرر الفيديو** | **أداة القص بعدسة مكبّرة** |
| ![Video editor](docs/screenshots/06_video_editor.png) | ![Region snip](docs/screenshots/07_region_select.png) |

---

## ✨ المميزات | Features

### 📷 لقطات الشاشة | Screenshots
- **منطقة محددة** — أداة قص احترافية: تجميد الشاشة، عدسة مكبّرة مع إحداثيات ولون البكسل، سحب وتعديل الحواف قبل التأكيد، متعددة الشاشات
- **شاشة كاملة** — شاشة واحدة أو سطح المكتب بأكمله (متعدد الشاشات)
- **نافذة** — التقاط النافذة تحت مؤشر الفأرة تلقائيًا (عبر DWM على ويندوز)
- نسخ تلقائي للحافظة، حفظ PNG/JPEG، فتح المحرر فورًا

### 🎬 تسجيل الشاشة | Screen Recording
- تسجيل منطقة أو شاشة كاملة (اختيار الشاشة)
- **صوت**: ميكروفون / صوت النظام (WASAPI loopback) / كلاهما
- معدل إطارات 15–60، جودة High/Medium/Low (H.264 + AAC)
- عد تنازلي، **إيقاف مؤقت/استئناف**، شريط تحكم عائم، إبراز مؤشر الفأرة
- معالجة نهائية بـ ffmpeg: دمج المقاطع وتحويلها إلى MP4 متوافق مع كل المشغلات

### ✏️ محرر الصور | Image Editor
- أدوات: قلم، فوسفوري، خط، **سهم**، مستطيل، دائرة، نص، **أرقام خطوات**، **تمويه**، **بكسلة** (إخفاء الخصوصية)، قص
- ألوان متعددة + سماكة، Undo/Redo، تدوير/قلب/تحجيم، تكبير
- تصدير: نسخ للحافظة، حفظ PNG/JPEG/WebP

### 🎞️ محرر الفيديو | Video Editor
- **قص (Trim)** بتحديد البداية والنهاية، **اقتصاص (Crop)** بالسحب على المعاينة ثم تطبيق
- تغيير السرعة 0.5x–2x، **تصدير GIF**، تحويل MP4/MKV/WebM، **ضغط** بمستوى جودة، **إزالة الصوت**، استخراج إطار كصورة
- صوت الميكروفون + النظام معًا يُ**مزج** فعليًا في مسار واحد متزامن

### 🗂️ أخرى | Extras
- معرض بكل الالتقاطات مع مصغّرات، بحث وفرز وقائمة يمين كاملة
- **اختصارات عامة** تعمل من أي مكان (قابلة للتخصيص من الإعدادات)
- يعمل من **أيقونة النظام (Tray)** — خيار التشغيل التلقائي مع ويندوز
- ثيم داكن/فاتح، إعدادات محفوظة بصيغة JSON

## ⌨️ الاختصارات | Default Hotkeys

| Action | Windows |
|---|---|
| قص منطقة / Region snip | `Ctrl+Alt+S` |
| شاشة كاملة / Full screen | `Ctrl+Alt+F` |
| نافذة / Window | `Ctrl+Alt+W` |
| تسجيل / Record | `Ctrl+Alt+R` |
| إيقاف التسجيل / Stop | `Ctrl+Alt+X` |

## 📥 التثبيت | Install

**الطريقة الأسهل:** نزّل آخر إصدار جاهز (exe واحد لا يحتاج تثبيت):
**[GitHub Releases](../../releases)** ← `SnapForge-x.y.z-windows-x64.exe`

**من المصدر (ويندوز):**
```bat
git clone https://github.com/CTO-DRS/snapforge.git
cd snapforge
build_windows.bat
:: الناتج: dist\SnapForge.exe
```

**تشغيل مباشر (أي نظام):**
```bash
pip install -r requirements.txt
python main.py
```

## 🧱 التقنيات | Tech Stack
PySide6 (Qt 6) · OpenCV · mss · numpy · Pillow · qtawesome · imageio-ffmpeg (ffmpeg مدمج) · keyboard · PyAudioWPatch (WASAPI loopback، ويندوز فقط)

## 🏗️ البناء عبر CI
أي `git tag vX.Y.Z` + `git push --tags` يشغّل GitHub Actions ويبني exe ويرفقه بإصدار جديد تلقائيًا (انظر `.github/workflows/build.yml`).

## 🗺️ خطة الطريق | Roadmap
- لقطة تمريرية (Scrolling capture) لصفحات الويب الطويلة
- التعليق على الفيديو (نص/سهم على التسجيل)
- كاميرا ويب overlay أثناء التسجيل
- OCR لاستخراج نص من اللقطات
- رفع سحابي سريع مع رابط مشاركة

## 📄 الرخصة | License
MIT — انظر [LICENSE](LICENSE)
