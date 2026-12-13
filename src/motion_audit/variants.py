"""Checks across a set of clips: a variant of a character must keep the base's clip names,
lengths and loop flags, because game rules (attack timing, hit frames) are written against them."""
from __future__ import annotations

from collections.abc import Mapping

from .clip import Clip
from .report import Check, Report
from .thresholds import DEFAULT, Thresholds


def check_variant(base: Mapping[str, Clip], variant: Mapping[str, Clip],
                  thresholds: Thresholds = DEFAULT, name: str = "variant") -> Report:
    """Compare a variant's clips with its base's: same names, durations within
    ``duration_tol_s``, same loop flags."""
    rep = Report(name)
    missing = sorted(set(base) - set(variant))
    extra = sorted(set(variant) - set(base))
    rep.checks.append(Check("clip_names", float(len(missing) + len(extra)), "differences", "0",
                            not missing and not extra, detail={"missing": missing, "extra": extra},
                            description="Clip names present in one set and not the other."))
    tol = thresholds.duration_tol_s
    for k in sorted(set(base) & set(variant)):
        a, b = base[k], variant[k]
        d = abs(a.duration - b.duration)
        rep.checks.append(Check(f"duration:{k}", d, "s", f"<= {tol:g}", d <= tol,
                                detail={"base_s": a.duration, "variant_s": b.duration}))
        rep.checks.append(Check(f"loop:{k}", float(a.loop != b.loop), "", "same", a.loop == b.loop,
                                detail={"base": a.loop, "variant": b.loop}))
    return rep
