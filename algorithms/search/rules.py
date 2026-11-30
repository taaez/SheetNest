"""배치 순서 1. 정렬 규칙. 기준 하나로 정렬해 한 번 배치한다.

규칙 6개(면적 큰 순, 상자 길이 큰 순, 상자 높이 큰 순, 상자 면적 큰 순, 둘레 큰 순, 면적 작은 순)를
차례로 배치해 가장 짧은 것을 고른다. rules=("area_desc",)로 주면 면적 큰 순 하나만 쓴다.
회전은 모두 들어가는 첫 회전, 같은 부품의 사본은 연속해서 놓고, 같은 값이면 id 순이다.
상자 길이와 높이는 그 회전에서 바운딩 박스의 x, y 크기다.
"""

from __future__ import annotations

import time
from collections.abc import Callable, Sequence
from typing import Any

from nesting import geometry as g
from nesting.model import Instance, Item
from nesting.runner import Placer
from nesting.sequence import first_feasible_rotation

from .common import Evaluator, Order, SearchResult, finish


def _box(it: Item, W: float) -> tuple[float, float]:
    x0, y0, x1, y1 = g.bbox(g.rotate(it.polygon, first_feasible_rotation(it.polygon, it.rotations, W)))
    return x1 - x0, y1 - y0


def _perimeter(poly) -> float:
    return sum(
        ((poly[i][0] - poly[i - 1][0]) ** 2 + (poly[i][1] - poly[i - 1][1]) ** 2) ** 0.5 for i in range(len(poly))
    )


RULES: dict[str, Callable[[Item, float], float]] = {
    "area_desc": lambda it, W: -it.area,
    "bbox_len_desc": lambda it, W: -_box(it, W)[0],
    "bbox_height_desc": lambda it, W: -_box(it, W)[1],
    "bbox_area_desc": lambda it, W: -_box(it, W)[0] * _box(it, W)[1],
    "perimeter_desc": lambda it, W: -_perimeter(it.polygon),
    "area_asc": lambda it, W: it.area,
}


def rule_order(inst: Instance, rule: str) -> Order:
    key = RULES[rule]
    W = inst.sheet_width
    seq = []
    for it in sorted(inst.items, key=lambda it: (key(it, W), it.id)):
        r = first_feasible_rotation(it.polygon, it.rotations, W)
        seq.extend([(it.id, r)] * it.quantity)
    return tuple(seq)


def rule_search(
    inst: Instance,
    placer_cls: type[Placer],
    time_limit_s: float,
    *,
    seed: int = 0,
    rules: Sequence[str] = tuple(RULES),
    **params: Any,
) -> SearchResult:
    t0 = time.perf_counter()
    ev = Evaluator(inst, placer_cls, params, t0 + time_limit_s, t0)
    lengths: dict[str, float] = {}
    for name in rules:
        length = ev(rule_order(inst, name))
        if length is None:
            break
        lengths[name] = length
    best_rule = min(lengths, key=lengths.get) if lengths else None
    return finish(ev, "rules", time_limit_s, seed, {"rule_lengths": lengths, "best_rule": best_rule})
