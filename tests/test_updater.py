"""Tests für Versionsabgleich, SHA-256-Prüfung, Auto-Updater und App-Icon."""

from __future__ import annotations

import hashlib
import http.server
import json
import re
import threading
from pathlib import Path

import pytest

from shop_grafiken import __version__
from shop_grafiken.paths import get_assets_dir
from shop_grafiken.updater import (
    UpdateVerificationError,
    check_for_update,
    download_and_verify_installer,
    is_newer_version,
    parse_sha256_sums,
    parse_version,
)


def test_version_sync() -> None:
    pyproject = (Path(__file__).resolve().parents[1] / "pyproject.toml").read_text(
        encoding="utf-8"
    )
    match = re.search(r'^version\s*=\s*"([^"]+)"', pyproject, flags=re.MULTILINE)
    assert match is not None
    assert match.group(1) == __version__


def test_app_icon_exists() -> None:
    assets = get_assets_dir()
    assert (assets / "app_icon.png").is_file()
    assert (assets / "app_icon.ico").is_file()


def test_version_comparison() -> None:
    assert parse_version("v0.2.1") == (0, 2, 1)
    assert parse_version("0.10.0-rc1") == (0, 10, 0)
    assert is_newer_version("v0.2.1", "0.2.0") is True
    assert is_newer_version("v0.10.0", "0.2.9") is True
    assert is_newer_version("0.2.0", "0.2.0") is False
    assert is_newer_version("0.1.9", "0.2.0") is False


def test_parse_sha256_sums() -> None:
    digest = "a" * 64
    sums = f"{digest}  ShopGrafiken-Setup-0.3.0.exe\n{'b'*64} *other.exe\n"
    assert parse_sha256_sums(sums, "ShopGrafiken-Setup-0.3.0.exe") == digest
    assert parse_sha256_sums(sums, "other.exe") == "b" * 64
    assert parse_sha256_sums(sums, "missing.exe") is None


def test_check_and_download_with_local_http_server(tmp_path: Path) -> None:
    installer_bytes = b"MZ-FAKE-INNO-SETUP-PAYLOAD-" * 200
    good_sha = hashlib.sha256(installer_bytes).hexdigest()
    bad_sha = "0" * 64

    state = {"sha": good_sha, "tag": "v0.9.0"}

    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, format, *args) -> None:  # noqa: A002
            return

        def do_GET(self) -> None:  # noqa: N802
            base = f"http://127.0.0.1:{self.server.server_port}"
            if self.path == "/release":
                payload = {
                    "tag_name": state["tag"],
                    "draft": False,
                    "prerelease": False,
                    "body": "Neue Funktionen",
                    "html_url": f"{base}/html",
                    "assets": [
                        {
                            "name": "ShopGrafiken-Setup-0.9.0.exe",
                            "browser_download_url": f"{base}/setup.exe",
                            "size": len(installer_bytes),
                        },
                        {
                            "name": "SHA256SUMS.txt",
                            "browser_download_url": f"{base}/SHA256SUMS.txt",
                            "size": 100,
                        },
                    ],
                }
                raw = json.dumps(payload).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)
            elif self.path == "/setup.exe":
                self.send_response(200)
                self.send_header("Content-Type", "application/octet-stream")
                self.send_header("Content-Length", str(len(installer_bytes)))
                self.end_headers()
                self.wfile.write(installer_bytes)
            elif self.path == "/SHA256SUMS.txt":
                raw = f"{state['sha']}  ShopGrafiken-Setup-0.9.0.exe\n".encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/plain")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)
            else:
                self.send_response(404)
                self.end_headers()

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        api_url = f"http://127.0.0.1:{server.server_port}/release"
        info = check_for_update("0.2.0", api_url=api_url)
        assert info is not None
        assert info.version == "0.9.0"

        progress_calls: list[tuple[int, int]] = []
        downloaded_path = download_and_verify_installer(
            info,
            dest_dir=tmp_path / "dl_ok",
            progress_cb=lambda d, t: progress_calls.append((d, t)),
        )
        assert downloaded_path.read_bytes() == installer_bytes
        assert progress_calls[-1] == (len(installer_bytes), len(installer_bytes))

        # Korrupter SHA-256 muss abgewiesen werden
        state["sha"] = bad_sha
        bad_dir = tmp_path / "dl_bad"
        with pytest.raises(UpdateVerificationError):
            download_and_verify_installer(info, dest_dir=bad_dir)
        assert not (bad_dir / "ShopGrafiken-Setup-0.9.0.exe").exists()
        assert not (bad_dir / "ShopGrafiken-Setup-0.9.0.exe.part").exists()

        # Gleiche Version meldet kein Update
        state["tag"] = "v0.2.0"
        assert check_for_update("0.2.0", api_url=api_url) is None
    finally:
        server.shutdown()
        server.server_close()
