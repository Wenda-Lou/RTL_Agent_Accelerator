"""Structured, sanitized diagnostic prompts for the repair loop.

The formatter is deliberately allow-listed: patch-application errors, compile
summaries, simulation mismatch messages and Sby assertion summaries only.
It never accepts raw holdout data or arbitrary verifier logs.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import os
import re
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
ALLOWED_STAGES = frozenset({"patch_apply", "compile", "simulation", "formal"})
SECRET_ENV_MARKERS = ("API_KEY", "TOKEN", "SECRET", "PASSWORD", "CREDENTIAL")
_WIN_PATH = re.compile(r"(?i)\b[A-Za-z]:[\\/][^\s'\"<>|]+")
_POSIX_HOME = re.compile(r"(?<![\w.])(?:/(?:home|Users|root))/[^\s'\"<>|]+")
_HOLDOUT_PATH = re.compile(r"(?i)(?:[A-Za-z]:)?[^\s'\"<>|]*holdout[/\\][^\s'\"<>|]*")
_SECRET_VALUE = re.compile(r"(?i)(?:sk-[A-Za-z0-9_-]{12,}|bearer\s+[A-Za-z0-9_.-]{8,})")


@dataclass(frozen=True)
class Diagnostic:
    stage: str
    category: str
    summary: str
    scenario: str | None = None
    failed_assertions: tuple[str, ...] = ()
    cex_step: int | None = None

    def validate(self) -> None:
        if self.stage not in ALLOWED_STAGES:
            raise ValueError(f"feedback stage is not allow-listed: {self.stage!r}")
        if not isinstance(self.category, str) or not self.category:
            raise ValueError("feedback category is empty")
        if not isinstance(self.summary, str) or not self.summary.strip():
            raise ValueError("feedback summary is empty")
        if any(not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*", name) for name in self.failed_assertions):
            raise ValueError("feedback assertion id is malformed")
        if self.cex_step is not None and (
            not isinstance(self.cex_step, int) or isinstance(self.cex_step, bool) or self.cex_step < 0
        ):
            raise ValueError("feedback CEX step must be a nonnegative integer")


def _known_secrets() -> list[str]:
    values = []
    for key, value in os.environ.items():
        upper = key.upper()
        if any(marker in upper for marker in SECRET_ENV_MARKERS) and len(value) >= 8:
            values.append(value)
    return sorted(set(values), key=len, reverse=True)


def sanitize(text: str, *, root: Path | str = ROOT, max_chars: int = 2400) -> str:
    """Remove host/protected paths, secret-like material and control chars."""
    if not isinstance(text, str):
        text = str(text)
    for secret in _known_secrets():
        text = text.replace(secret, "<redacted-secret>")
    root_patterns = {str(root), Path(root).as_posix(), Path(root).as_posix().replace("/", "\\")}
    for value in sorted(root_patterns, key=len, reverse=True):
        if value:
            text = re.sub(re.escape(value), "<repo-root>", text, flags=re.IGNORECASE)
    text = _HOLDOUT_PATH.sub("<redacted-protected-path>", text)
    text = _WIN_PATH.sub("<redacted-host-path>", text)
    text = _POSIX_HOME.sub("<redacted-host-path>", text)
    text = _SECRET_VALUE.sub("<redacted-secret>", text)
    text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", text)
    text = re.sub(r"[ \t\r\n]+", " ", text).strip()
    return text[:max_chars]


def format_feedback(diagnostic: Diagnostic, *, root: Path | str = ROOT) -> str:
    """Return a compact, deterministic, allow-listed diagnostic prompt block."""
    diagnostic.validate()
    lines = ["[VERIFIER_FEEDBACK]", f"stage: {diagnostic.stage}", f"category: {sanitize(diagnostic.category, root=root)}"]
    if diagnostic.scenario:
        lines.append(f"scenario: {sanitize(diagnostic.scenario, root=root)}")
    lines.append(f"summary: {sanitize(diagnostic.summary, root=root)}")
    if diagnostic.failed_assertions:
        lines.append("failed_assertions: " + ", ".join(diagnostic.failed_assertions))
        lines.append(f"cex_step: {diagnostic.cex_step}")
    lines.append("[/VERIFIER_FEEDBACK]")
    return "\n".join(lines)


def from_phase3b_record(record: dict[str, Any]) -> Diagnostic | None:
    """Extract a public, allow-listed diagnostic from one Phase 3B mutant record."""
    if record.get("classification") not in {"eligible", "equivalent"}:
        return None
    compile_result = record.get("compile") or {}
    if compile_result.get("status") == "FAIL":
        return Diagnostic("compile", "compile_failed", "RTL compile/elaboration failed")
    simulation = record.get("simulation") or {}
    if simulation.get("status") == "FAIL":
        first = simulation.get("first_failure") or {}
        return Diagnostic(
            "simulation",
            str(simulation.get("failure_category") or first.get("error_category") or "simulation_failed"),
            str(first.get("message") or "simulation failed"),
            scenario=first.get("scenario"),
        )
    formal = record.get("formal") or {}
    if formal.get("status") in {"FAIL_WITH_CEX", "TIMEOUT", "ERROR", "UNKNOWN"}:
        return Diagnostic(
            "formal",
            str(formal.get("status")),
            "; ".join(str(x) for x in formal.get("failed_summary_lines", [])[:3]) or str(formal.get("status")),
            failed_assertions=tuple(formal.get("failed_assertions") or ()),
            cex_step=formal.get("cex_step"),
        )
    return None


def prompt_hash(prompt: str) -> str:
    return hashlib.sha256(prompt.encode("utf-8")).hexdigest()
