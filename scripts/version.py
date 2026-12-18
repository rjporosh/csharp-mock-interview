"""Latest C#/.NET version check: release index, 24 h cache, local SDK fallback."""
import http.client
import json
import os
import re
import subprocess
import tempfile
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable

from history import DEFAULT_DIR

RELEASE_INDEX_URL = "https://dotnetcli.blob.core.windows.net/dotnet/release-metadata/releases-index.json"
LEARN_URL_TEMPLATE = "https://learn.microsoft.com/en-us/dotnet/csharp/whats-new/csharp-{n}"
DEFAULT_CACHE = DEFAULT_DIR / "version-cache.json"
CACHE_TTL = timedelta(hours=24)

_TIMEOUT = 5
_PROBE_TIMEOUT = 2
_NET_ERRORS = (OSError, http.client.HTTPException)
_USER_AGENT = "csharp-mock-interview"
_SUPPORTED = {"active", "maintenance"}


def _fetch_json(url: str) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": _USER_AGENT})
    with urllib.request.urlopen(req, timeout=_TIMEOUT) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _url_exists(n: int) -> bool:
    """True for 2xx, False for 404. Any other failure (network, timeout, 5xx) raises."""
    req = urllib.request.Request(
        LEARN_URL_TEMPLATE.format(n=n), method="HEAD", headers={"User-Agent": _USER_AGENT}
    )
    try:
        with urllib.request.urlopen(req, timeout=_PROBE_TIMEOUT) as resp:
            return 200 <= resp.status < 300
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return False
        raise


def _run_dotnet(args: list[str]) -> str:
    return subprocess.run(
        ["dotnet", *args], capture_output=True, text=True, timeout=_TIMEOUT, check=True
    ).stdout


def parse_release_index(data: dict) -> tuple[str, str | None]:
    """Return (latest, lts) channel versions among supported releases."""
    entries = [
        e for e in data.get("releases-index", [])
        if e.get("support-phase") in _SUPPORTED and e.get("channel-version")
    ]
    if not entries:
        raise ValueError("no supported .NET release in index")
    latest = entries[0]["channel-version"]
    lts = next((e["channel-version"] for e in entries if e.get("release-type") == "lts"), None)
    return latest, lts


def csharp_for_dotnet(channel: str) -> int:
    return int(channel.split(".")[0]) + 4


def confirm_csharp(n: int, exists: Callable[[int], bool]) -> tuple[int, bool]:
    """First of n, n-1, n-2 that exists. `exists` returns False for a definite
    "not found"; a network failure must be raised (OSError/HTTPException) and
    propagates, so the caller can stop probing and treat the result as unconfirmed."""
    for candidate in (n, n - 1, n - 2):
        if exists(candidate):
            return candidate, True
    return n, False


def local_sdk_max(run: Callable[[list[str]], str] = _run_dotnet) -> str | None:
    try:
        out = run(["--list-sdks"])
    except (OSError, subprocess.SubprocessError):
        return None
    best = None
    for line in out.splitlines():
        m = re.match(r"\s*(\d+)\.(\d+)\.(\d+)", line)
        if m:
            key = tuple(int(g) for g in m.groups())
            if best is None or key > best[0]:
                best = (key, line.split()[0])
    return best[1] if best else None


def _read_cache(path: Path, now: datetime) -> dict | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if data.get("source") != "web":
            return None
        age = now - datetime.fromisoformat(data["checked_at"])
        if timedelta(0) <= age < CACHE_TTL:
            return data
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        pass
    return None


def _write_cache(path: Path, info: dict) -> None:
    tmp = None
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(info, f, ensure_ascii=False)
        os.replace(tmp, path)
    except OSError:
        if tmp:
            try:
                os.unlink(tmp)
            except OSError:
                pass


def get_version_info(*, cache_path: Path = DEFAULT_CACHE, refresh: bool = False,
                     now: datetime | None = None, fetch_json=_fetch_json,
                     url_exists=_url_exists, run=_run_dotnet) -> dict:
    now = now or datetime.now(timezone.utc)
    if not refresh:
        cached = _read_cache(cache_path, now)
        if cached:
            return cached
    sdk = local_sdk_max(run)
    checked_at = now.isoformat()
    try:
        latest, lts = parse_release_index(fetch_json(RELEASE_INDEX_URL))
        csharp = csharp_for_dotnet(latest)  # a non-numeric channel is a malformed index
    except (*_NET_ERRORS, ValueError, AttributeError, TypeError):
        # URLError/TimeoutError are OSError; malformed index surfaces as ValueError etc.
        latest = f"{sdk.split('.')[0]}.0" if sdk else None
        return {
            "dotnet_latest": latest,
            "dotnet_lts": None,
            "csharp_latest": csharp_for_dotnet(latest) if latest else None,
            "csharp_confirmed": False,
            "local_sdk_max": sdk,
            "source": "local" if sdk else "none",
            "checked_at": checked_at,
        }
    cacheable = True
    try:
        cs, confirmed = confirm_csharp(csharp, url_exists)
    except _NET_ERRORS:
        # Learn unreachable: stop probing, report unconfirmed, don't cache the outage.
        cs, confirmed, cacheable = csharp, False, False
    info = {
        "dotnet_latest": latest,
        "dotnet_lts": lts,
        "csharp_latest": cs,
        "csharp_confirmed": confirmed,
        "local_sdk_max": sdk,
        "source": "web",
        "checked_at": checked_at,
    }
    if cacheable:
        _write_cache(cache_path, info)
    return info


if __name__ == "__main__":
    print(json.dumps(get_version_info(refresh=True), ensure_ascii=False))
