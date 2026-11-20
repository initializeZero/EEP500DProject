"""Bootstrap confidence intervals over tasks (the unit that was sampled), shared by the reports.

Runs of the same task are averaged first, so repeated runs do not shrink the interval artificially.
"""
from __future__ import annotations

import random
from collections import defaultdict


def per_task(rows: list[dict], value, key: str = "id") -> dict[str, float]:
    acc = defaultdict(list)
    for r in rows:
        acc[r[key]].append(float(value(r)))
    return {k: sum(v) / len(v) for k, v in acc.items()}


def bootstrap_ci(values: list[float], n: int = 4000, seed: int = 0, alpha: float = 0.05) -> tuple[float, float, float]:
    """Mean and percentile CI of the mean."""
    if not values:
        return float("nan"), float("nan"), float("nan")
    rng = random.Random(seed)
    m = len(values)
    means = sorted(sum(values[rng.randrange(m)] for _ in range(m)) / m for _ in range(n))
    return sum(values) / m, means[int(alpha / 2 * n)], means[int((1 - alpha / 2) * n) - 1]


def paired_diff_ci(a: dict[str, float], b: dict[str, float], **kw) -> tuple[float, float, float]:
    """Mean of a − b over the tasks both have, with a bootstrap CI (paired by task)."""
    common = sorted(set(a) & set(b))
    return bootstrap_ci([a[t] - b[t] for t in common], **kw)
