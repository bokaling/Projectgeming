"""One place for internet calls (CC0 model downloads from GitHub): retries with backoff.

If a server is busy (HTTP 429) or broken (5xx), we wait a little and retry.
"""

from __future__ import annotations

import time

USER_AGENT = "StoryForge/1.0 (free story video maker)"
RETRY_STATUS = {408, 425, 429, 500, 502, 503, 504, 520, 522, 524}


class ServiceError(Exception):
    def __init__(self, message: str, status: int | None = None, retryable: bool = False):
        super().__init__(message)
        self.status = status
        self.retryable = retryable


def _sleep(seconds: float) -> None:
    time.sleep(seconds)


def request(
    method: str,
    url: str,
    *,
    retries: int = 2,
    backoff: float = 2.0,
    timeout: float = 60,
    max_wait: float = 30,
    **kwargs,
):
    """requests.request with retries. Raises ServiceError on failure."""
    import requests  # noqa: PLC0415

    headers = {"User-Agent": USER_AGENT, **(kwargs.pop("headers", None) or {})}
    last: Exception | None = None
    for attempt in range(retries + 1):
        try:
            resp = requests.request(method, url, headers=headers, timeout=timeout, **kwargs)
        except (requests.ConnectionError, requests.Timeout) as exc:
            last = ServiceError(f"network problem ({type(exc).__name__})", None, True)
        else:
            if resp.status_code < 400:
                return resp
            body = (resp.text or "")[:200].replace("\n", " ")
            retryable = resp.status_code in RETRY_STATUS
            last = ServiceError(f"HTTP {resp.status_code} {body}", resp.status_code, retryable)
            if not retryable:
                raise last
            wait_hdr = resp.headers.get("Retry-After")
            if wait_hdr and wait_hdr.replace(".", "", 1).isdigit():
                wait = float(wait_hdr)
                if wait > max_wait:  # a long ban: give up now
                    raise last
                if attempt < retries:
                    _sleep(wait)
                    continue
        if attempt < retries:
            _sleep(min(max_wait, backoff * (2**attempt)))
    assert last is not None
    raise last


def download(url: str, dest, *, timeout: float = 120, retries: int = 2, **kwargs) -> None:
    from pathlib import Path  # noqa: PLC0415

    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    resp = request("GET", url, timeout=timeout, retries=retries, stream=True, **kwargs)
    tmp = dest.with_name(dest.name + ".part")
    with open(tmp, "wb") as f:
        for chunk in resp.iter_content(chunk_size=1 << 16):
            if chunk:
                f.write(chunk)
    tmp.replace(dest)
