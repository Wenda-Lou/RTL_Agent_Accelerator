#!/usr/bin/env python3
"""Build the subprocess environment for the pinned SiliconPilot-V tools."""

from __future__ import annotations

import os
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOLS_ROOT = ROOT / ".tools"
OSS_SUITE_ROOT = TOOLS_ROOT / "oss-cad-suite"
W64DEVKIT_ROOT = TOOLS_ROOT / "w64devkit"


def tool_environment(base: dict[str, str] | None = None) -> dict[str, str]:
    """Return an environment with the local toolchain ahead of the current PATH."""
    environment = dict(os.environ if base is None else base)
    tool_paths: list[str] = []

    if os.name == "nt":
        suite_bin = OSS_SUITE_ROOT / "bin"
        suite_lib = OSS_SUITE_ROOT / "lib"
        if suite_bin.is_dir():
            tool_paths.append(str(suite_bin))
        if suite_lib.is_dir():
            tool_paths.append(str(suite_lib))
        if (W64DEVKIT_ROOT / "bin").is_dir():
            tool_paths.append(str(W64DEVKIT_ROOT / "bin"))
    elif (OSS_SUITE_ROOT / "bin").is_dir():
        tool_paths.append(str(OSS_SUITE_ROOT / "bin"))

    if tool_paths:
        existing = environment.get("PATH", "")
        environment["PATH"] = os.pathsep.join(tool_paths + [existing])

    if OSS_SUITE_ROOT.is_dir():
        environment["YOSYSHQ_ROOT"] = str(OSS_SUITE_ROOT)
        if (OSS_SUITE_ROOT / "lib" / "python3.exe").is_file():
            environment["PYTHON_EXECUTABLE"] = str(
                OSS_SUITE_ROOT / "lib" / "python3.exe"
            )
        if (OSS_SUITE_ROOT / "etc" / "cacert.pem").is_file():
            environment["SSL_CERT_FILE"] = str(
                OSS_SUITE_ROOT / "etc" / "cacert.pem"
            )
        verilator_root = OSS_SUITE_ROOT / "share" / "verilator"
        if verilator_root.is_dir():
            environment["VERILATOR_ROOT"] = str(verilator_root)

    return environment


def find_tool(name: str, environment: dict[str, str] | None = None) -> str | None:
    """Find a tool in the pinned environment, falling back to the caller's PATH."""
    environment = tool_environment() if environment is None else environment
    search_path = environment.get("PATH")
    if name == "verilator" and os.name == "nt":
        return shutil.which("verilator_bin", path=search_path) or shutil.which(
            "verilator", path=search_path
        )
    return shutil.which(name, path=search_path)
