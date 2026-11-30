"""순서 탐색 공통 도구: 해의 표현, 마감이 있는 디코더, 이웃 이동, 기록.

해의 표현
    사본마다 (부품 id, 회전)을 하나씩 늘어놓은 튜플. 길이는 총 부품 수 n.
    회전은 그 부품의 허용 회전 중 원판 폭에 들어가는 것만 쓴다.

디코더
    순서대로 Placer.place()를 부르고 사용 길이를 계산한다(공통 실행 틀 run()과 같은 배치).
    부품 하나를 놓을 때마다 마감을 확인하고, 넘으면 None을 돌려준다. 그래서 제한 시간을
    넘긴 평가는 결과에 들어가지 않는다. 부품 하나를 놓는 도중에는 멈출 수 없으므로
    실제 종료는 마감보다 부품 하나를 놓는 시간만큼 늦을 수 있다(결과는 버린다).
"""

from __future__ import annotations

import random
import time
from dataclasses import dataclass, field
from typing import Any

from nesting import geometry as g
from nesting.collision import tolerance_for
from nesting.model import Instance, Placement, Solution, make_solution
from nesting.runner import Placer
from nesting.sequence import fixed_sequence

Gene = tuple[int, float]  # (부품 id, 회전)
Order = tuple[Gene, ...]


def feasible_rotations(inst: Instance) -> dict[int, tuple[float, ...]]:
    """부품마다 원판 폭에 들어가는 회전 목록 (허용 회전의 순서 유지)."""
    eps = tolerance_for(inst.sheet_width)
    out: dict[int, tuple[float, ...]] = {}
    for it in inst.items:
        rs = []
        for r in it.rotations:
            _, y0, _, y1 = g.bbox(g.rotate(it.polygon, r))
            if y1 - y0 <= inst.sheet_width + eps:
                rs.append(r)
        if not rs:
            raise ValueError(f"부품 {it.id}: 원판 폭에 들어가는 회전이 없음")
        out[it.id] = tuple(rs)
    return out


def initial_order(inst: Instance) -> Order:
    """정렬 규칙의 기준선과 같은 시작 순서: 면적 큰 순 + 들어가는 첫 회전."""
    return tuple(fixed_sequence(inst))


@dataclass
class Decoded:
    length: float
    placements: list[Placement]
    feasible_s: float


def decode(
    inst: Instance, placer_cls: type[Placer], order: Order, params: dict[str, Any], deadline: float | None = None
) -> Decoded | None:
    """순서 하나를 배치한다. deadline(perf_counter 기준)을 넘기면 None."""
    placer = placer_cls(inst, **params)
    placements: list[Placement] = []
    copies: dict[int, int] = {}
    max_x = 0.0
    for item, rot in order:
        if deadline is not None and time.perf_counter() > deadline:
            return None
        x, y = placer.place(item, rot)
        k = copies.get(item, 0)
        copies[item] = k + 1
        placements.append(Placement(item=item, copy=k, rotation=rot, x=x, y=y))
        right = x + max(q[0] for q in placer.rotated(item, rot))
        if right > max_x:
            max_x = right
    if deadline is not None and time.perf_counter() > deadline:
        return None
    return Decoded(max_x, placements, placer.t_feasible)


# ---------------------------------------------------------------- 이웃 이동
def swap(order: Order, rng: random.Random) -> Order | None:
    """서로 다른 (부품, 회전)인 두 위치를 맞바꾼다. 모두 같으면 None."""
    n = len(order)
    if len(set(order)) < 2:
        return None
    while True:
        i, j = rng.randrange(n), rng.randrange(n)
        if order[i] != order[j]:
            break
    s = list(order)
    s[i], s[j] = s[j], s[i]
    return tuple(s)


def insert(order: Order, rng: random.Random) -> Order | None:
    """위치 i의 부품을 빼서 위치 j에 넣는다. 결과가 같으면 다시 뽑는다(최대 20번)."""
    n = len(order)
    if len(set(order)) < 2:
        return None
    for _ in range(20):
        i, j = rng.randrange(n), rng.randrange(n)
        if i == j:
            continue
        s = list(order)
        gene = s.pop(i)
        s.insert(j, gene)
        t = tuple(s)
        if t != order:
            return t
    return None


def rotate(order: Order, rng: random.Random, rots: dict[int, tuple[float, ...]]) -> Order | None:
    """회전을 고를 수 있는 부품 하나의 회전을 다른 가능한 회전으로 바꾼다. 그런 부품이 없으면 None."""
    idx = [i for i, (it, _) in enumerate(order) if len(rots[it]) > 1]
    if not idx:
        return None
    i = rng.choice(idx)
    it, r = order[i]
    s = list(order)
    s[i] = (it, rng.choice([q for q in rots[it] if q != r]))
    return tuple(s)


MOVES = (("swap", 0.5), ("insert", 0.3), ("rotate", 0.2))


def neighbor(order: Order, rng: random.Random, rots: dict[int, tuple[float, ...]]) -> tuple[str, Order] | None:
    """이웃 하나. 확률 0.5 맞바꾸기, 0.3 끼워 넣기, 0.2 회전 바꾸기. 고른 이동이 불가능하면 맞바꾸기로 대신한다."""
    u = rng.random()
    acc = 0.0
    name = MOVES[-1][0]
    for m, p in MOVES:
        acc += p
        if u < acc:
            name = m
            break
    if name == "rotate":
        t = rotate(order, rng, rots)
    elif name == "insert":
        t = insert(order, rng)
    else:
        t = swap(order, rng)
    if t is None and name != "swap":
        name, t = "swap", swap(order, rng)
    return None if t is None else (name, t)


# ---------------------------------------------------------------- 평가와 기록
@dataclass
class Evaluator:
    """캐시가 있는 평가기. 같은 순서는 다시 배치하지 않는다(세 디코더에 똑같이 적용)."""

    inst: Instance
    placer_cls: type[Placer]
    params: dict[str, Any]
    deadline: float
    t0: float
    cache: dict[Order, float] = field(default_factory=dict)
    evals: int = 0
    cache_hits: int = 0
    feasible_s: float = 0.0
    best_length: float = float("inf")
    best_order: Order | None = None
    best_placements: list[Placement] | None = None
    trace: list[tuple[float, float, int]] = field(default_factory=list)

    def __call__(self, order: Order) -> float | None:
        """길이. 마감을 넘기면 None."""
        if order in self.cache:
            self.cache_hits += 1
            return self.cache[order]
        d = decode(self.inst, self.placer_cls, order, self.params, self.deadline)
        if d is None:
            return None
        self.evals += 1
        self.feasible_s += d.feasible_s
        self.cache[order] = d.length
        if d.length < self.best_length:
            self.best_length, self.best_order, self.best_placements = d.length, order, d.placements
            self.trace.append((time.perf_counter() - self.t0, d.length, self.evals))
        return d.length

    def expired(self) -> bool:
        return time.perf_counter() > self.deadline


@dataclass
class SearchResult:
    """탐색 결과. timed_out이면 초기해도 제한 시간 안에 끝나지 않은 것(solution은 None)."""

    method: str
    placer: str
    time_limit_s: float
    seed: int
    solution: Solution | None
    best_order: Order | None
    trace: list[tuple[float, float, int]]  # (경과 초, 그때까지 최선 길이, 평가 횟수)
    evals: int
    cache_hits: int
    elapsed_s: float
    timed_out: bool
    extra: dict[str, Any] = field(default_factory=dict)

    @property
    def length(self) -> float | None:
        return None if self.solution is None else self.solution.length

    def best_at(self, t: float) -> float | None:
        """t초 시점까지 찾은 최선 길이 (한 번 실행으로 여러 제한 시간을 읽는다)."""
        best = None
        for tt, length, _ in self.trace:
            if tt <= t:
                best = length
        return best


def finish(ev: Evaluator, method: str, time_limit_s: float, seed: int, extra: dict[str, Any]) -> SearchResult:
    elapsed = time.perf_counter() - ev.t0
    sol = None
    if ev.best_placements is not None:
        sol = make_solution(
            ev.inst,
            f"{method}+{ev.placer_cls.name}",
            ev.best_placements,
            elapsed * 1000,
            {
                "method": method,
                "placer": ev.placer_cls.name,
                "time_limit_s": time_limit_s,
                "seed": seed,
                "evals": ev.evals,
                "cache_hits": ev.cache_hits,
                "time_feasible_ms": ev.feasible_s * 1000,
                "params": ev.params,
                **extra,
            },
        )
    return SearchResult(
        method,
        ev.placer_cls.name,
        time_limit_s,
        seed,
        sol,
        ev.best_order,
        ev.trace,
        ev.evals,
        ev.cache_hits,
        elapsed,
        sol is None,
        extra,
    )
