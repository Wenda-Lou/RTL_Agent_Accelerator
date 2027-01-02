#!/usr/bin/env python3
"""Fetch a pinned, self-contained cp314 Python wheelhouse for H-03 GLS.

The pinned LibreLane 3.1.0 image contains Python 3.14.10 but intentionally no
pip.  This helper runs on the GitHub-hosted prepare runner and downloads the
small, exactly pinned wheel set needed to bootstrap pip and install cocotb
2.1.0 inside that container without modifying the image.

Only Python's standard library is used.  Every wheel is checked against the
SHA-256 digest published by PyPI before it is accepted.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys
import time
import urllib.error
import urllib.request
from typing import Any

PACKAGES = (
    ("pip", "26.1.1", "pip-26.1.1-py3-none-any.whl"),
    (
        "cocotb",
        "2.1.0",
        "cocotb-2.1.0-cp314-cp314-manylinux2014_x86_64.manylinux_2_17_x86_64.whl",
    ),
    ("find-libpython", "0.5.1", "find_libpython-0.5.1-py3-none-any.whl"),
    ("pytest", "9.2.0", "pytest-9.2.0-py3-none-any.whl"),
    ("iniconfig", "2.3.1", "iniconfig-2.3.1-py3-none-any.whl"),
    ("packaging", "26.4", "packaging-26.4-py3-none-any.whl"),
    ("pluggy", "1.7.0", "pluggy-1.7.0-py3-none-any.whl"),
    ("Pygments", "2.21.1", "pygments-2.21.1-py3-none-any.whl"),
)


def _fetch(url: str, *, timeout: int = 120, attempts: int = 3) -> bytes:
    last_error: BaseException | None = None
    for attempt in range(attempts):
        try:
            request = urllib.request.Request(
                url,
                headers={
                    "User-Agent": "SiliconPilot-H03-GLS-wheel-fetch",
                    "Accept": "application/octet-stream, application/json",
                },
            )
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return response.read()
        except (OSError, urllib.error.URLError) as error:
            last_error = error
            if attempt + 1 == attempts:
                break
            time.sleep(2 * (attempt + 1))
    assert last_error is not None
    raise RuntimeError(f"could not fetch {url}: {last_error}") from last_error


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--out-dir",
        type=Path,
        required=True,
        help="directory for the downloaded wheels and wheel-manifest.json",
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=120,
        help="per-request timeout in seconds",
    )
    args = parser.parse_args()
    out_dir = args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    manifest: list[dict[str, Any]] = []
    for package, version, wheel_name in PACKAGES:
        metadata = json.loads(
            _fetch(
                f"https://pypi.org/pypi/{package}/{version}/json",
                timeout=args.timeout,
            )
        )
        matches = [
            item for item in metadata.get("urls", []) if item["filename"] == wheel_name
        ]
        if len(matches) != 1:
            raise SystemExit(
                f"expected exactly one {package}=={version} wheel {wheel_name!r}, "
                f"found {[item['filename'] for item in metadata.get('urls', [])]}"
            )
        item = matches[0]
        expected_sha256 = item["digests"]["sha256"]
        payload = _fetch(item["url"], timeout=args.timeout)
        actual_sha256 = hashlib.sha256(payload).hexdigest()
        if actual_sha256 != expected_sha256:
            raise SystemExit(
                f"SHA-256 mismatch for {wheel_name}: "
                f"actual={actual_sha256}, expected={expected_sha256}"
            )
        path = out_dir / wheel_name
        path.write_bytes(payload)
        manifest.append(
            {
                "package": package,
                "version": version,
                "filename": wheel_name,
                "url": item["url"],
                "sha256": actual_sha256,
                "bytes": len(payload),
            }
        )
        print(f"{wheel_name}  {len(payload)} bytes  sha256={actual_sha256}")

    (out_dir / "wheel-manifest.json").write_text(
        json.dumps(
            {
                "schema": 1,
                "purpose": "H-03 GLS cp314 cocotb bootstrap inside the pinned LibreLane container",
                "wheels": manifest,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    print(f"wrote {len(manifest)} verified wheels and wheel-manifest.json to {out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
