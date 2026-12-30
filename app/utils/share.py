"""Quick share: upload a file to a temporary file host and get a link.

Hosts (configurable via the share_host setting):
- tmpfiles.org (default, no account, files auto-expire)
- 0x0.st        (plain-text response, up to ~512 MB)
- catbox.moe    (permanent files)

Network failures return (None, error) so callers can degrade gracefully.
The upload runs in a background thread when called through
share_file_async()."""
import mimetypes
import threading
import urllib.error
import urllib.request
import uuid
from pathlib import Path

MAX_BYTES = 90 * 1024 * 1024

HOSTS = {
    "tmpfiles": {
        "url": "https://tmpfiles.org/api/v1/upload",
        "field": "file",
        "extra": {},
        "kind": "json",
    },
    "0x0": {
        "url": "https://0x0.st",
        "field": "file",
        "extra": {},
        "kind": "text",
    },
    "catbox": {
        "url": "https://catbox.moe/user/api.php",
        "field": "fileToUpload",
        "extra": {"reqtype": "fileupload"},
        "kind": "text",
    },
}


def build_multipart(path: str, field: str = "file",
                    extra: dict = None) -> tuple[bytes, str]:
    """multipart/form-data body for the upload request (testable offline)."""
    extra = extra or {}
    data = Path(path).read_bytes()
    boundary = uuid.uuid4().hex
    name = Path(path).name
    ctype = mimetypes.guess_type(name)[0] or "application/octet-stream"
    body = []
    for k, v in extra.items():
        body.append(f"--{boundary}\r\n".encode())
        body.append(f'Content-Disposition: form-data; name="{k}"\r\n\r\n'
                    .encode())
        body.append(f"{v}\r\n".encode())
    body.append(f"--{boundary}\r\n".encode())
    body.append(
        f'Content-Disposition: form-data; name="{field}"; filename="{name}"\r\n'
        .encode())
    body.append(f"Content-Type: {ctype}\r\n\r\n".encode())
    body.append(data)
    body.append(f"\r\n--{boundary}--\r\n".encode())
    payload = b"".join(body)
    return payload, f"multipart/form-data; boundary={boundary}"


def extract_url(json_text: str) -> str | None:
    """Pull the direct download URL from tmpfiles' JSON reply."""
    import json
    try:
        d = json.loads(json_text)
        url = d.get("data", {}).get("url", "")
    except Exception:
        return None
    if not url:
        return None
    # tmpfiles returns a viewer page; the /dl/ variant serves the raw file
    return url.replace("tmpfiles.org/", "tmpfiles.org/dl/")


def _host_id() -> str:
    try:
        from app.utils.settings import get_settings
        hid = get_settings().get("share_host", "tmpfiles")
    except Exception:
        hid = "tmpfiles"
    return hid if hid in HOSTS else "tmpfiles"


def upload_file(path, timeout: float = 60.0, host: str = None):
    """Upload a local file. Returns (url, "") or (None, error)."""
    p = Path(path)
    if not p.exists() or p.stat().st_size == 0:
        return None, "file missing or empty"
    if p.stat().st_size > MAX_BYTES:
        return None, "file too large to share"
    host = host or _host_id()
    spec = HOSTS[host]
    try:
        payload, content_type = build_multipart(
            str(p), spec["field"], spec["extra"])
        req = urllib.request.Request(
            spec["url"], data=payload, method="POST",
            headers={"Content-Type": content_type, "User-Agent": "SnapForge"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read().decode("utf-8", "replace").strip()
        if spec["kind"] == "json":
            url = extract_url(body)
        else:
            url = body if body.startswith("http") else None
        if not url:
            return None, "unexpected host response"
        return url, ""
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        return None, str(e)[:200]
    except Exception as e:
        return None, str(e)[:200]


def share_file_async(path, on_done):
    """Upload in a daemon thread; on_done(url, err) runs in that thread —
    callers must marshal to the UI thread themselves."""

    def work():
        url, err = upload_file(path)
        on_done(url, err)

    t = threading.Thread(target=work, name="snapforge-share", daemon=True)
    t.start()
    return t
