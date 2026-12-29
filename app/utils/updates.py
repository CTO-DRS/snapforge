"""Non-blocking update check against GitHub Releases."""
import json
import threading
import urllib.request

from app import APP_NAME, APP_VERSION

RELEASES_URL = "https://api.github.com/repos/CTO-DRS/snapforge/releases/latest"


def _version_tuple(v: str):
    parts = []
    for chunk in v.lstrip("v").split("."):
        digits = ""
        for ch in chunk:
            if ch.isdigit():
                digits += ch
            else:
                break
        parts.append(int(digits) if digits else 0)
    while len(parts) < 3:
        parts.append(0)
    return tuple(parts)


def latest_release(timeout: float = 6.0):
    """Returns (tag, html_url) or raises. tag like 'v1.2.0'."""
    req = urllib.request.Request(
        RELEASES_URL, headers={"Accept": "application/vnd.github+json",
                               "User-Agent": APP_NAME})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return data.get("tag_name", ""), data.get("html_url", "")


def is_newer(tag: str) -> bool:
    return bool(tag) and _version_tuple(tag) > _version_tuple(APP_VERSION)


def check_async(on_newer):
    """Run the check in a background thread; call on_newer(tag, url) on the
    caller-provided callback only when a newer version exists. Silent on
    any failure (offline etc.)."""
    def work():
        try:
            tag, url = latest_release()
            if is_newer(tag):
                on_newer(tag, url)
        except Exception:
            pass
    t = threading.Thread(target=work, name="snapforge-update-check", daemon=True)
    t.start()
    return t
