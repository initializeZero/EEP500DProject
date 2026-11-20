"""Small text helpers shared by the policy, the learner model and the evaluation."""
from __future__ import annotations

import re

_CJK = re.compile(r"[\u4e00-\u9fff]+")
_STOP = set("the a an of to in and or for is are be by on with as at that this it its from which what not only "
            "than then when does do can has have was were will their there each one two all any into".split())


def terms(text: str) -> set[str]:
    """Comparable terms: English words (crude stem) plus Chinese character bigrams."""
    out = {w.rstrip("s") for w in re.findall(r"[a-z0-9+]+", text.lower()) if len(w) > 2 and w not in _STOP}
    for run in _CJK.findall(text):
        out |= {run[i:i + 2] for i in range(len(run) - 1)}
    return out


def same_concept(a: str, b: str) -> bool:
    """Two short concept names refer to the same thing (enough shared terms)."""
    ta, tb = terms(a), terms(b)
    return bool(ta and tb) and len(ta & tb) / min(len(ta), len(tb)) >= 0.5
