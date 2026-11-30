"""배치 순서 탐색 2. 국소 탐색 (같은 길이 허용 언덕 오르기 + 정체 시 흔들어 다시 시작).

1. 정렬 규칙 6개를 배치해 가장 짧은 순서에서 시작한다(유전 알고리즘의 처음 집단, 정렬 규칙 방법과 같은 출발점).
   그래서 결과가 정렬 규칙보다 나빠지지 않는다.
2. 이웃 하나를 무작위로 만든다: 맞바꾸기 0.5, 끼워 넣기 0.3, 회전 바꾸기 0.2.
3. 새 길이가 현재 길이 이하이면 받아들인다. 길이는 가장 오른쪽 부품 하나로 정해져
   같은 값이 자주 나오므로, 같은 길이를 받아들여야 평평한 구간을 지나갈 수 있다.
4. 최선 길이가 stall번 연속으로 줄지 않으면, 최선 해에서 무작위 맞바꾸기 kick번을 한 해로
   다시 시작한다(반복 국소 탐색). 기본값 stall = 2n, kick = max(2, n // 10).
5. 제한 시간 T(초기해 포함)까지 반복하고 최선 해를 돌려준다.

근거: Burke 외(2006) Bottom-Left-Fill 위의 언덕 오르기, Gomes와 Oliveira(2002) 맞바꾸기 이웃.
"""

from __future__ import annotations

import random
import time
from typing import Any

from nesting.model import Instance
from nesting.runner import Placer

from .common import Evaluator, SearchResult, feasible_rotations, finish, neighbor, swap
from .rules import RULES, rule_order


def local_search(
    inst: Instance,
    placer_cls: type[Placer],
    time_limit_s: float,
    *,
    seed: int = 0,
    stall: int | None = None,
    kick: int | None = None,
    **params: Any,
) -> SearchResult:
    t0 = time.perf_counter()
    rng = random.Random(seed)
    ev = Evaluator(inst, placer_cls, params, t0 + time_limit_s, t0)
    rots = feasible_rotations(inst)
    starts = [rule_order(inst, r) for r in RULES]
    n = len(starts[0])
    stall = 2 * n if stall is None else stall
    kick = max(2, n // 10) if kick is None else kick
    moves = {"swap": 0, "insert": 0, "rotate": 0}
    accepted = restarts = 0

    current, cur_len = None, None
    for s in starts:
        length = ev(s)
        if length is None:
            break
        if cur_len is None or length < cur_len:
            current, cur_len = s, length
    if cur_len is not None:
        since_best = 0
        while not ev.expired():
            nb = neighbor(current, rng, rots)
            if nb is None:  # 모든 부품이 같은 (부품, 회전): 바꿀 것이 없다
                break
            name, cand = nb
            prev_best = ev.best_length
            length = ev(cand)
            if length is None:
                break
            moves[name] += 1
            if length <= cur_len:
                current, cur_len = cand, length
                accepted += 1
            since_best = 0 if ev.best_length < prev_best else since_best + 1
            if since_best >= stall:
                current = ev.best_order
                for _ in range(kick):
                    current = swap(current, rng) or current
                cur_len = ev(current)
                if cur_len is None:
                    break
                restarts += 1
                since_best = 0

    extra = {"moves": moves, "accepted": accepted, "restarts": restarts, "stall": stall, "kick": kick}
    return finish(ev, "ls", time_limit_s, seed, extra)
