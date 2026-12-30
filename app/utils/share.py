"""Quick share: upload a file to a temporary file host and get a link.

Uses tmpfiles.org (no account, files auto-expire). Network failures return
(None, error) so callers can degrade gracefully. The upload runs in a
background thread when called through share_file_async()."""
import mimetypes
import threading
import urllib.error
import urllib.request
import uuid
from pathlib import Path

HOST = "https://tmpfiles.org/api/v1/upload"
MAX_BYTES = 90 * 1024 * 1024


def build_multipart(path: str) -> tuple[bytes, str]:
    """multipart/form-data body for the upload request (testable offline)."""
    data = Path(path).read_bytes()
    boundary = uuid.uuid4().hex
    name = Path(path).name
    ctype = mimetypes.guess_type(name)[0] or "application/octet-stream"
    body = []
    body.append(f"--{boundary}\r\n".encode())
    body.append(
        f'Content-Disposition: form-data; name="file"; filename="{name}"\r\n'
        .encode())
    body.append(f"Content-Type: {ctype}\r\n\r\n".encode())
    body.append(data)
    body.append(f"\r\n--{boundary}--\r\n".encode())
    payload = b"".join(body)
    return payload, f"multipart/form-data; boundary={boundary}"


def extract_url(json_text: str) -> str | None:
    """Pull the direct download URL from the host's JSON reply."""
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


def upload_file(path, timeout: float = 60.0):
    """Upload a local file. Returns (url, "") or (None, error)."""
    p = Path(path)
    if not p.exists() or p.stat().st_size == 0:
        return None, "file missing or empty"
    if p.stat().st_size > MAX_BYTES:
        return None, "file too large to share"
    try:
        payload, content_type = build_multipart(str(p))
        req = urllib.request.Request(
            HOST, data=payload, method="POST",
            headers={"Content-Type": content_type,
                     "User-Agent": "SnapForge"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            url = extract_url(resp.read().decode("utf-8", "replace"))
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
