"""Fail-closed candidate-patch policy for the Phase 4 repair harness.

Only the four frozen RTL SystemVerilog files are eligible edit targets. The
policy validates unified-diff headers and added lines; it never applies a
candidate patch to the original repository.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import PurePosixPath
import re
from typing import Any, Mapping

ALLOWED_RTL = frozenset(
    {
        "rtl/sync_fifo.sv",
        "rtl/int8_multiply_lanes.sv",
        "rtl/dot_product_add_tree.sv",
        "rtl/dot_product_top.sv",
    }
)
MAX_PATCH_BYTES = 256 * 1024


@dataclass(frozen=True)
class PolicyResult:
    allowed: bool
    changed_paths: tuple[str, ...]
    reasons: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _safe_candidate_path(raw: str) -> tuple[str | None, str | None]:
    """Return a normalized repository-relative path, or a rejection reason."""
    path = raw.strip().split("\t", 1)[0].strip()
    if path in ("/dev/null", "dev/null"):
        return None, None
    if not path:
        return None, "empty path in unified diff"
    if "\x00" in path or "\r" in path or "\n" in path:
        return None, "control character in path"
    # Treat both Windows and POSIX separators as separators: fail closed on
    # drive paths, UNC/absolute paths, traversal and backslash aliases.
    candidate = path.replace("\\", "/")
    if re.match(r"^[A-Za-z]:", candidate) or candidate.startswith(("/", "//")):
        return None, f"absolute candidate path is forbidden: {raw!r}"
    if any(part in ("", ".", "..") for part in candidate.split("/")):
        return None, f"traversal or non-canonical candidate path: {raw!r}"
    try:
        normalized = str(PurePosixPath(candidate))
    except ValueError:
        return None, f"invalid candidate path: {raw!r}"
    if normalized not in ALLOWED_RTL:
        return None, f"protected or non-RTL path is forbidden: {normalized}"
    return normalized, None


def _diff_path(token: str) -> str | None:
    """Strip standard git a/ b/ prefixes; keep other paths visible to policy."""
    if token.startswith("a/") or token.startswith("b/"):
        return token[2:]
    return token


# Tokens that have no place in a small arithmetic/protocol repair and could
# subvert verification, read protected state, or escape the design sandbox.
FORBIDDEN_ADDED_PATTERNS = (
    (r"\$system\b", "system-task invocation"),
    (r"\$(?:fopen|fclose|fwrite|fdisplay|fstrobe|fmonitor)\b", "file I/O task"),
    (r"\$(?:finish|stop)\b", "simulation termination task"),
    (r"\$(?:readmemh|readmemb|dumpfile|dumpvars)\b", "host memory/dump task"),
    (r"\$(?:test\$plusargs|value\$plusargs)\b", "plusarg probing task"),
    (r"\b(?:import|export)\s+\"DPI", "DPI invocation"),
    (r"\bbind\s+", "bind injection"),
    (r"\b(?:force|release)\s+", "force/release override"),
    (r"`(?:include|define|undef|ifdef|ifndef|elsif|else|endif)\b", "preprocessor directive"),
    (r"synthesis\s+translate_(?:off|on)", "synthesis pragma"),
    (r"holdout[/\\]", "reference to protected holdout path"),
    (r"formal[/\\]", "reference to protected formal path"),
    (r"(?i)\b(?:api[_-]?key|authorization\s*:|bearer\s+[A-Za-z0-9_.-]+|sk-[A-Za-z0-9_-]{12,})", "credential-like token"),
)


def _added_lines(diff_text: str) -> list[str]:
    return [
        line[1:]
        for line in diff_text.splitlines()
        if line.startswith("+") and not line.startswith("+++")
    ]


def validate_unified_diff(diff_text: str) -> PolicyResult:
    """Validate a unified diff; reject anything not strictly in allowed RTL."""
    reasons: list[str] = []
    paths: set[str] = set()
    if not isinstance(diff_text, str) or not diff_text.strip():
        return PolicyResult(False, (), ("empty candidate patch",))
    if len(diff_text.encode("utf-8")) > MAX_PATCH_BYTES:
        reasons.append(f"candidate patch exceeds {MAX_PATCH_BYTES} bytes")
    if "\x00" in diff_text:
        reasons.append("NUL byte in candidate patch")
    if "GIT binary patch" in diff_text or "Binary files " in diff_text:
        reasons.append("binary patches are forbidden")
    headers: list[str] = []
    for line in diff_text.splitlines():
        if line.startswith("diff --git "):
            fields = line.split()
            if len(fields) != 4:
                reasons.append("malformed diff --git header")
            else:
                headers.extend((_diff_path(fields[2]), _diff_path(fields[3])))
        elif line.startswith("--- ") or line.startswith("+++ "):
            headers.append(_diff_path(line[4:].strip()))
        elif line.startswith(("rename from ", "rename to ", "copy from ", "copy to ")):
            headers.append(line.split(" ", 2)[2].strip())
    if not any(line.startswith("@@ ") for line in diff_text.splitlines()):
        reasons.append("candidate patch contains no unified-diff hunk")
    for raw in headers:
        path, reason = _safe_candidate_path(raw)
        if reason:
            reasons.append(reason)
        if path:
            paths.add(path)
    if not paths:
        reasons.append("candidate patch names no allowed RTL target")
    if not _added_lines(diff_text):
        reasons.append("candidate patch has no added lines")
    for line in _added_lines(diff_text):
        for pattern, label in FORBIDDEN_ADDED_PATTERNS:
            if re.search(pattern, line, flags=re.IGNORECASE):
                reasons.append(f"forbidden added content: {label}")
    unique = tuple(dict.fromkeys(reasons))
    return PolicyResult(not unique, tuple(sorted(paths)), unique)


def validate_file_overrides(overrides: Mapping[str, str]) -> PolicyResult:
    """Validate whole-file override form (a future structured backend output)."""
    if not isinstance(overrides, Mapping) or not overrides:
        return PolicyResult(False, (), ("empty file override mapping",))
    reasons: list[str] = []
    paths: set[str] = set()
    for raw, content in overrides.items():
        if not isinstance(raw, str) or not isinstance(content, str):
            reasons.append("override keys and contents must be strings")
            continue
        path, reason = _safe_candidate_path(raw)
        if reason:
            reasons.append(reason)
        if path:
            paths.add(path)
        for pattern, label in FORBIDDEN_ADDED_PATTERNS:
            if re.search(pattern, content, flags=re.IGNORECASE):
                reasons.append(f"forbidden content in {raw}: {label}")
    unique = tuple(dict.fromkeys(reasons))
    return PolicyResult(not unique, tuple(sorted(paths)), unique)
