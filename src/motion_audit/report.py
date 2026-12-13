"""Results: one :class:`Check` per item, collected in a :class:`Report`."""
from __future__ import annotations

import json
import math
from collections.abc import Iterator
from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class Check:
    """One audited item.

    ``passed`` is True / False for a gate, None for an informational value or a skipped check
    (then ``skipped`` holds the reason)."""

    name: str
    value: float | None
    unit: str = ""
    limit: str = ""
    passed: bool | None = None
    skipped: str = ""
    detail: dict[str, Any] = field(default_factory=dict)
    description: str = ""

    @property
    def status(self) -> str:
        if self.skipped:
            return "skipped"
        if self.passed is None:
            return "info"
        return "PASS" if self.passed else "FAIL"


def _fmt(v: Any) -> str:
    if v is None:
        return "-"
    if isinstance(v, float):
        if math.isnan(v):
            return "nan"
        if math.isinf(v):
            return "inf"
        if abs(v) < 1e-9:
            return "0"
        if v != 0 and (abs(v) >= 1e4 or abs(v) < 1e-3):
            return f"{v:.3g}"
        return f"{v:.3f}".rstrip("0").rstrip(".") if abs(v) < 100 else f"{v:.1f}"
    return str(v)


@dataclass
class Report:
    clip: str
    checks: list[Check] = field(default_factory=list)

    def __iter__(self) -> Iterator[Check]:
        return iter(self.checks)

    def __getitem__(self, name: str) -> Check:
        for c in self.checks:
            if c.name == name:
                return c
        raise KeyError(name)

    def __contains__(self, name: object) -> bool:
        return any(c.name == name for c in self.checks)

    @property
    def passed(self) -> bool:
        """True when no gate failed (informational and skipped items do not count)."""
        return not self.failures

    @property
    def failures(self) -> list[Check]:
        return [c for c in self.checks if c.passed is False]

    def to_dict(self) -> dict[str, Any]:
        return {"clip": self.clip, "passed": self.passed, "checks": [asdict(c) for c in self.checks]}

    def to_json(self, **kw: Any) -> str:
        return json.dumps(self.to_dict(), default=float, **kw)

    def to_markdown(self, details: bool = False) -> str:
        lines = [f"### {self.clip}: {'PASS' if self.passed else 'FAIL'}", "",
                 "| check | value | limit | result |", "|---|---:|---|---|"]
        for c in self.checks:
            val = c.skipped if c.skipped else f"{_fmt(c.value)} {c.unit}".strip()
            lines.append(f"| {c.name} | {val} | {c.limit} | {c.status} |")
        if details:
            for c in self.checks:
                if c.detail:
                    lines += ["", f"**{c.name}**: " + ", ".join(f"{k} = {_fmt(v)}" for k, v in c.detail.items())]
        return "\n".join(lines) + "\n"
