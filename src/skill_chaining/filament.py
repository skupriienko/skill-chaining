"""SYN-TEX filament telemetry thread with CWE-117 delimiter sanitization."""

from __future__ import annotations

import re
from typing import Any

_FORBIDDEN_GLYPHS_RE = re.compile(r"[\r\n\t\[\]⑂●◈∷∅\x00-\x1f]")


def sanitize_token(token: str) -> str:
    """Strip control characters and SYN-TEX structural glyphs (CWE-117)."""
    cleaned = _FORBIDDEN_GLYPHS_RE.sub("_", str(token)).strip()
    return cleaned[:96] or "unknown"


class SkillFilamentThread:
    """Ordered trace thread recording skill phases, branches, and SYN-TEX signals."""

    def __init__(self, thread_id: str) -> None:
        self.thread_id = sanitize_token(thread_id)
        self.signals: list[str] = []
        self.node_count = 0
        self.branch_count = 0

    def record_step(self, skill_id: str, phase: str, status: str) -> str:
        safe_id = sanitize_token(skill_id)
        safe_phase = sanitize_token(phase)
        safe_status = sanitize_token(status)
        glyph = "●" if safe_status == "OK" else "∅"
        signal = f"[{safe_phase}]{glyph}{safe_id}∷{safe_status}"
        self.signals.append(signal)
        self.node_count += 1
        if safe_phase in {"CRITIQUE", "VERIFY", "MUTATION_GATE"}:
            self.branch_count += 1
        return signal

    def summary(self) -> dict[str, Any]:
        return {
            "thread_id": self.thread_id,
            "node_count": self.node_count,
            "branch_count": self.branch_count,
            "signal_count": len(self.signals),
            "tail_signal": self.signals[-1] if self.signals else "",
        }
