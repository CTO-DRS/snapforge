"""OCR text translation (no API keys, two free fallback endpoints).

translate_text() -> (translated, "") or (None, error). Network calls run
off the UI thread by callers (the OCR dialog already runs OCR in a thread).
"""
import json
import re
import urllib.parse
import urllib.request

UA = "SnapForge"
TIMEOUT = 12.0


def _strip_tags(s: str) -> str:
    return re.sub(r"<[^>]+>", "", s or "").replace("&#39;", "'")


def parse_gtx(body: str) -> str:
    """Parse the unofficial Google 'gtx' JSON-ish response ([[[tr, src]..]])."""
    try:
        d = json.loads(body)
        parts = []
        for chunk in d[0]:
            if chunk and isinstance(chunk[0], str):
                parts.append(chunk[0])
        return "".join(parts).strip()
    except Exception:
        return ""


def _via_gtx(text: str, target: str, source: str) -> str:
    q = urllib.parse.quote(text)
    url = (f"https://translate.googleapis.com/translate_a/single"
           f"?client=gtx&sl={source or 'auto'}&tl={target}&dt=t&q={q}")
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
        return parse_gtx(resp.read().decode("utf-8", "replace"))


def _via_mymemory(text: str, target: str, source: str) -> str:
    if not source:
        source = "en"
    q = urllib.parse.quote(text[:500])
    url = (f"https://api.mymemory.translated.net/get"
           f"?q={q}&langpair={source}|{target}")
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
        d = json.loads(resp.read().decode("utf-8", "replace"))
    return (d.get("responseData", {}) or {}).get("translatedText", "").strip()


def translate_text(text: str, target: str = "ar", source: str = "auto"):
    """Translate text. source 'auto' relies on endpoint detection.
    Returns (translated, "") or (None, error)."""
    text = (text or "").strip()
    if not text:
        return None, "empty text"
    errors = []
    endpoints = [
        ("gtx", _via_gtx),
        ("mymemory", _via_mymemory),
    ]
    for _name, fn in endpoints:
        try:
            out = fn(text, target, source)
            if out:
                return out, ""
            errors.append(f"{_name}: empty")
        except Exception as e:
            errors.append(f"{_name}: {str(e)[:120]}")
    return None, "; ".join(errors)[:300]
