"""Individuals / moving-range statistics for the SPC panel."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass
class SpcStats:
    values: list[float]
    mean: float
    ucl: float
    lcl: float
    usl: float | None
    lsl: float | None
    cpk: float | None


def individuals(values: list[float], nominal: float | None = None,
                tol_low: float | None = None, tol_high: float | None = None) -> SpcStats | None:
    if not values:
        return None
    mean = sum(values) / len(values)
    mrs = [abs(b - a) for a, b in zip(values, values[1:])]
    mr = sum(mrs) / len(mrs) if mrs else 0.0
    ucl, lcl = mean + 2.66 * mr, mean - 2.66 * mr
    usl = lsl = cpk = None
    import math
    if (nominal is not None and tol_low is not None and tol_high is not None
            and math.isfinite(tol_low) and math.isfinite(tol_high)):
        usl, lsl = nominal + tol_high, nominal + tol_low
        sigma = mr / 1.128 if mr else 0.0
        if sigma > 0:
            cpk = min(usl - mean, mean - lsl) / (3 * sigma)
    return SpcStats(values, mean, ucl, lcl, usl, lsl, cpk)
