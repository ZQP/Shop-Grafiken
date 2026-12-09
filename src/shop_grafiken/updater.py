"""Auto-Update-Prüfung, SHA-256-Verifizierung und Installer-Start über GitHub Releases."""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
import tempfile
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from shop_grafiken import __version__

GITHUB_OWNER = "ZQP"
GITHUB_REPO = "Shop-Grafiken"
RELEASES_API_URL = f"https://api.github.com/repos/{GITHUB_OWNER}/{GITHUB_REPO}/releases/latest"

_VERSION_RE = re.compile(r"^[vV]?(\d+(?:\.\d+)*)")
_SHA_LINE_RE = re.compile(r"^([0-9a-fA-F]{64})\s+\*?(.+)$")


class UpdateError(RuntimeError):
    """Basisklasse für Update-Fehler."""


class UpdateCheckError(UpdateError):
    """Fehler bei der Abfrage verfügbarer Releases."""


class UpdateVerificationError(UpdateError):
    """Fehler bei der SHA-256-Prüfung eines heruntergeladenen Installers."""


@dataclass(frozen=True)
class UpdateInfo:
    """Metadaten zu einer neueren verfügbaren Version."""

    version: str
    tag_name: str
    release_notes: str
    html_url: str
    installer_name: str
    installer_url: str
    installer_size: int
    sha256_url: str | None


def parse_version(version_str: str) -> tuple[int, ...]:
    """Parst Versionsstrings wie 'v0.2.1' oder '0.2.0-beta' zu einem Integer-Tupel."""
    match = _VERSION_RE.match(version_str.strip())
    if not match:
        raise ValueError(f"Ungültige Versionsnummer: {version_str!r}")
    return tuple(int(part) for part in match.group(1).split("."))


def is_newer_version(remote: str, current: str) -> bool:
    """Gibt True zurück, falls `remote` echt neuer als `current` ist."""
    r_parts = parse_version(remote)
    c_parts = parse_version(current)
    max_len = max(len(r_parts), len(c_parts))
    r_pad = r_parts + (0,) * (max_len - len(r_parts))
    c_pad = c_parts + (0,) * (max_len - len(c_parts))
    return r_pad > c_pad


def parse_sha256_sums(text: str, filename: str) -> str | None:
    """Liest den erwarteten SHA-256-Hash für `filename` aus einer SHA256SUMS-Datei."""
    target = Path(filename).name.lower()
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        match = _SHA_LINE_RE.match(line)
        if not match:
            continue
        digest, listed_name = match.groups()
        if Path(listed_name.strip()).name.lower() == target:
            return digest.lower()
    return None


def _build_request(url: str, accept: str = "application/vnd.github+json") -> urllib.request.Request:
    return urllib.request.Request(
        url,
        headers={
            "Accept": accept,
            "User-Agent": f"ZQP-Shop-Grafiken/{__version__}",
        },
    )


def check_for_update(
    current_version: str = __version__,
    api_url: str = RELEASES_API_URL,
    timeout: float = 6.0,
) -> UpdateInfo | None:
    """Prüft das neueste GitHub Release und gibt bei neuerer Version `UpdateInfo` zurück."""
    try:
        req = _build_request(api_url)
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return None
        raise UpdateCheckError(f"GitHub-Antwort HTTP {exc.code}: {exc.reason}") from exc
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError) as exc:
        raise UpdateCheckError(f"Update-Prüfung fehlgeschlagen: {exc}") from exc

    if payload.get("draft") or payload.get("prerelease"):
        return None

    tag_name = str(payload.get("tag_name", "")).strip()
    if not tag_name:
        return None
    try:
        if not is_newer_version(tag_name, current_version):
            return None
    except ValueError as exc:
        raise UpdateCheckError(str(exc)) from exc

    assets = payload.get("assets") or []
    installer_asset: dict | None = None
    sha_asset: dict | None = None
    for asset in assets:
        name = str(asset.get("name", ""))
        lower = name.lower()
        if lower.endswith(".exe") and "setup" in lower and installer_asset is None:
            installer_asset = asset
        elif lower in ("sha256sums.txt", "sha256sums") or lower.endswith(".sha256"):
            sha_asset = asset

    if installer_asset is None:
        return None

    clean_version = ".".join(str(p) for p in parse_version(tag_name))
    return UpdateInfo(
        version=clean_version,
        tag_name=tag_name,
        release_notes=str(payload.get("body") or "").strip(),
        html_url=str(payload.get("html_url") or ""),
        installer_name=str(installer_asset["name"]),
        installer_url=str(installer_asset["browser_download_url"]),
        installer_size=int(installer_asset.get("size") or 0),
        sha256_url=str(sha_asset["browser_download_url"]) if sha_asset else None,
    )


def download_and_verify_installer(
    info: UpdateInfo,
    dest_dir: Path | None = None,
    progress_cb: Callable[[int, int], None] | None = None,
    cancel_check: Callable[[], bool] | None = None,
    timeout: float = 60.0,
) -> Path:
    """Lädt den Installer herunter, prüft optional SHA-256 und gibt den Dateipfad zurück."""
    target_dir = dest_dir or (Path(tempfile.gettempdir()) / "ZQP-ShopGrafiken-Updates")
    target_dir.mkdir(parents=True, exist_ok=True)
    final_path = target_dir / Path(info.installer_name).name
    part_path = target_dir / f"{final_path.name}.part"

    hasher = hashlib.sha256()
    downloaded = 0
    total = info.installer_size

    try:
        req = _build_request(info.installer_url, accept="application/octet-stream")
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            if total <= 0:
                total = int(resp.headers.get("Content-Length") or 0)
            with part_path.open("wb") as handle:
                while True:
                    if cancel_check is not None and cancel_check():
                        raise UpdateError("Download abgebrochen.")
                    chunk = resp.read(65536)
                    if not chunk:
                        break
                    handle.write(chunk)
                    hasher.update(chunk)
                    downloaded += len(chunk)
                    if progress_cb is not None:
                        progress_cb(downloaded, total)
    except UpdateError:
        part_path.unlink(missing_ok=True)
        raise
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        part_path.unlink(missing_ok=True)
        raise UpdateError(f"Download fehlgeschlagen: {exc}") from exc

    actual_sha = hasher.hexdigest().lower()
    if info.sha256_url:
        try:
            sha_req = _build_request(info.sha256_url, accept="text/plain")
            with urllib.request.urlopen(sha_req, timeout=timeout) as resp:
                sums_text = resp.read().decode("utf-8", errors="replace")
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            part_path.unlink(missing_ok=True)
            raise UpdateVerificationError(
                f"Prüfsumme konnte nicht geladen werden: {exc}"
            ) from exc

        expected_sha = parse_sha256_sums(sums_text, info.installer_name)
        if expected_sha is None:
            part_path.unlink(missing_ok=True)
            raise UpdateVerificationError(
                f"Keine SHA-256-Prüfsumme für '{info.installer_name}' gefunden."
            )
        if actual_sha != expected_sha:
            part_path.unlink(missing_ok=True)
            raise UpdateVerificationError(
                "SHA-256-Prüfsumme stimmt nicht überein — Update wurde aus Sicherheitsgründen verworfen."
            )

    part_path.replace(final_path)
    return final_path


def launch_installer_and_update(installer_path: Path) -> subprocess.Popen:
    """Startet den Inno-Setup-Installer im Silent-Update-Modus."""
    cmd = [
        str(installer_path),
        "/SILENT",
        "/CLOSEAPPLICATIONS",
        "/SP-",
        "/AUTOUPDATE=1",
    ]
    return subprocess.Popen(cmd, close_fds=True)
