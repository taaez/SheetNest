"""배치 순서 3. 유전 알고리즘 (세대 교체 + 엘리트 보존).

1. 처음 집단 P = 20개: 정렬 규칙 6개로 만든 순서 + 면적 큰 순에 무작위 맞바꾸기를 max(1, n // 5)번 한 나머지.
   면적 큰 순이 들어 있으므로 결과가 기준선보다 나빠지지 않는다.
2. 한 세대
   a. 선택: 무작위로 3개를 뽑아 가장 짧은 것을 부모로 고른다(토너먼트). 두 번 해서 부모 둘을 얻는다.
   b. 교차: 확률 0.9로 순서 교차(OX). 부모 1의 구간 하나를 그대로 두고, 나머지 자리는 부모 2에
      나오는 순서대로 채운다. 같은 부품의 사본은 k번째 사본끼리 같은 유전자로 보며, 회전은 유전자를 따라간다.
      확률 0.1로는 부모 1을 그대로 복사한다.
   c. 변이: 확률 0.3으로 국소 탐색과 같은 이웃 이동 하나(맞바꾸기, 끼워 넣기, 회전 바꾸기)를 한다.
      자식이 이미 평가한 순서와 같으면 새 순서가 될 때까지 이웃 이동을 더 한다(최대 5번).
   d. 평가 후, 이전 세대의 가장 짧은 2개와 자식 18개로 다음 세대를 만든다.
3. 제한 시간 T(초기해 포함)까지 반복하고 가장 짧은 개체를 돌려준다.
   같은 순서는 캐시로 다시 배치하지 않는다(국소 탐색과 같은 평가기).

근거: Jakobs(1996) 순서를 유전자로 두고 Bottom-Left로 배치하는 유전 알고리즘,
Hopper와 Turton(2001) 유전 알고리즘 + Bottom-Left-Fill.
"""

from __future__ import annotations

import random
import time
from typing import Any

from nesting.model import Instance
from nesting.runner import Placer

from .common import Evaluator, Order, SearchResult, feasible_rotations, finish, initial_order, neighbor, swap
from .rules import RULES, rule_order


def _keys(order: Order) -> list[tuple[int, int]]:
    """유전자마다 (부품, 그 부품의 몇 번째 사본) 꼬리표. 사본이 여러 개여도 꼬리표는 모두 다르다."""
    seen: dict[int, int] = {}
    out = []
    for it, _ in order:
        k = seen.get(it, 0)
        seen[it] = k + 1
        out.append((it, k))
    return out


def order_crossover(p1: Order, p2: Order, rng: random.Random) -> Order:
    """OX. 부모 1의 [a, b) 구간을 그대로 두고, 나머지 자리를 부모 2의 순서대로 채운다."""
    n = len(p1)
    a, b = sorted(rng.sample(range(n + 1), 2))
    k1, k2 = _keys(p1), _keys(p2)
    kept = set(k1[a:b])
    rot2 = {k: gene[1] for k, gene in zip(k2, p2)}
    fill = [(k[0], rot2[k]) for k in k2 if k not in kept]
    child = fill[:a] + list(p1[a:b]) + fill[a:]
    return tuple(child)


def _tournament(pop: list[tuple[float, Order]], rng: random.Random, size: int) -> Order:
    return min(rng.sample(pop, min(size, len(pop))), key=lambda x: x[0])[1]


def genetic(
    inst: Instance,
    placer_cls: type[Placer],
    time_limit_s: float,
    *,
    seed: int = 0,
    pop_size: int = 20,
    elite: int = 2,
    tournament: int = 3,
    p_cross: float = 0.9,
    p_mut: float = 0.3,
    **params: Any,
) -> SearchResult:
    t0 = time.perf_counter()
    rng = random.Random(seed)
    ev = Evaluator(inst, placer_cls, params, t0 + time_limit_s, t0)
    rots = feasible_rotations(inst)
    base = initial_order(inst)
    n = len(base)

    seeds = [base] + [rule_order(inst, r) for r in RULES if r != "area_desc"]
    while len(seeds) < pop_size:
        s = base
        for _ in range(max(1, n // 5)):
            s = swap(s, rng) or s
        seeds.append(s)

    pop: list[tuple[float, Order]] = []
    stopped = False
    for s in seeds[:pop_size]:
        length = ev(s)
        if length is None:
            stopped = True
            break
        pop.append((length, s))

    generations = children = remutated = 0
    while not stopped and pop and not ev.expired():
        nxt = sorted(pop, key=lambda x: x[0])[:elite]
        while len(nxt) < pop_size:
            p1 = _tournament(pop, rng, tournament)
            p2 = _tournament(pop, rng, tournament)
            c = order_crossover(p1, p2, rng) if rng.random() < p_cross else p1
            if rng.random() < p_mut:
                nb = neighbor(c, rng, rots)
                if nb is not None:
                    c = nb[1]
            for _ in range(5):  # 이미 평가한 순서면 변이를 더 해서 새 순서를 만든다 (집단이 같아지는 것을 막음)
                if c not in ev.cache:
                    break
                nb = neighbor(c, rng, rots)
                if nb is None:
                    break
                c = nb[1]
                remutated += 1
            length = ev(c)
            if length is None:
                stopped = True
                break
            nxt.append((length, c))
            children += 1
        if stopped:
            break
        pop = nxt
        generations += 1

    extra = {"generations": generations, "children": children, "remutated": remutated, "pop_size": pop_size}
    return finish(ev, "ga", time_limit_s, seed, extra)
