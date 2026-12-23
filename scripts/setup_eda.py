#!/usr/bin/env python3
"""Install the pinned Windows EDA tools into the ignored .tools directory."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
MANIFEST_PATH = ROOT / "toolchain.json"
TOOLS_ROOT = ROOT / ".tools"
DOWNLOADS = TOOLS_ROOT / "downloads"
STAGING = TOOLS_ROOT / ".staging"


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _download(url: str, destination: Path, size_bytes: int) -> None:
    partial = destination.with_suffix(destination.suffix + ".part")
    if partial.exists():
        partial.unlink()
    print(f"Downloading {destination.name} ({size_bytes / 1_000_000:.1f} MB)")
    request = urllib.request.Request(url, headers={"User-Agent": "SiliconPilot-setup"})
    downloaded = 0
    next_report = 64 * 1024 * 1024
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            with partial.open("wb") as output:
                while True:
                    chunk = response.read(1024 * 1024)
                    if not chunk:
                        break
                    output.write(chunk)
                    downloaded += len(chunk)
                    if downloaded >= next_report:
                        print(f"  {downloaded / 1_000_000:.0f} MB downloaded")
                        next_report += 64 * 1024 * 1024
        if downloaded != size_bytes:
            raise RuntimeError(
                f"Downloaded {downloaded} bytes; expected {size_bytes} for {url}"
            )
        partial.replace(destination)
    finally:
        if partial.exists():
            partial.unlink()


def _verified_archive(component: dict[str, Any], name: str) -> Path:
    destination = DOWNLOADS / component["filename"]
    expected_hash = component["sha256"].lower()
    if destination.is_file():
        actual_hash = _sha256(destination)
        if actual_hash == expected_hash:
            print(f"Using verified cached archive: {destination.relative_to(ROOT)}")
            return destination
        print(f"Cached archive checksum mismatch; downloading again: {destination.name}")
        destination.unlink()

    _download(component["url"], destination, int(component["size_bytes"]))
    actual_hash = _sha256(destination)
    if actual_hash != expected_hash:
        destination.unlink()
        raise RuntimeError(
            f"SHA-256 mismatch for {name}: got {actual_hash}, expected {expected_hash}"
        )
    print(f"SHA-256 verified: {actual_hash}")
    return destination


def _extract(component: dict[str, Any], archive: Path, staging: Path) -> Path:
    kind = component["extract"]
    if kind == "tar-gzip":
        tar = shutil.which("tar")
        if tar is None:
            raise RuntimeError("A tar executable is required to extract OSS CAD Suite")
        subprocess.run(
            [tar, "-xzf", str(archive), "-C", str(staging)],
            check=True,
        )
    elif kind == "w64devkit-sfx":
        subprocess.run(
            [str(archive), f"-o{staging}", "-y"],
            check=True,
        )
    else:
        raise RuntimeError(f"Unsupported extraction method: {kind}")

    extracted = staging / component["top_level"]
    if not extracted.is_dir():
        raise RuntimeError(f"Expected extracted directory is missing: {extracted}")
    return extracted


def _is_installed(target: Path, component: dict[str, Any]) -> bool:
    return target.is_dir() and all(
        (target / relative).is_file() for relative in component["required_paths"]
    )


def install_component(name: str, component: dict[str, Any], *, keep_archives: bool) -> None:
    target = TOOLS_ROOT / name
    if _is_installed(target, component):
        print(f"Already installed: {name} {component['version']} at {target.relative_to(ROOT)}")
        return

    archive = _verified_archive(component, name)
    if STAGING.exists():
        shutil.rmtree(STAGING)
    STAGING.mkdir(parents=True)
    print(f"Extracting {name} {component['version']}")
    extracted = _extract(component, archive, STAGING)
    if target.exists():
        shutil.rmtree(target)
    extracted.replace(target)
    shutil.rmtree(STAGING, ignore_errors=True)
    if not keep_archives:
        archive.unlink()

    if not _is_installed(target, component):
        raise RuntimeError(f"Installation verification failed for {name}")
    print(f"Installed and verified: {name} {component['version']} at {target.relative_to(ROOT)}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--keep-archives",
        action="store_true",
        help="keep downloaded archives in .tools/downloads after extraction",
    )
    args = parser.parse_args()

    if os.name != "nt":
        print(
            "This pinned setup is for Windows x64. On Linux/WSL use the official "
            "OSS CAD Suite release and the tools already on PATH.",
            file=sys.stderr,
        )
        return 2

    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    if manifest.get("platform") != "windows-x64":
        raise RuntimeError("Unexpected toolchain manifest platform")

    DOWNLOADS.mkdir(parents=True, exist_ok=True)
    for name, component in manifest["components"].items():
        install_component(name, component, keep_archives=args.keep_archives)

    print("Pinned local EDA environment is ready in .tools/")
    print("Use: python scripts/run_phase1_tests.py")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
