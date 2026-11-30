"""배치 순서 탐색(국소 탐색)의 회귀 테스트: 이웃 이동, 마감, 기준선 보장, 재현성."""

import random
import sys
import time
from collections import Counter
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import algorithms
from algorithms.search import decode, local_search
from algorithms.search.common import feasible_rotations, initial_order, insert, neighbor, rotate, swap
from nesting.model import Instance, Item
from nesting.runner import run
from nesting.validate import validate

JAKOBS1 = ROOT / "data/instances/sparrow/jakobs1.json"


def small():
    tri = [[0, 0], [3, 0], [0, 2]]
    rect = [[0, 0], [2, 0], [2, 1], [0, 1]]
    l_shape = [[0, 0], [2, 0], [2, 1], [1, 1], [1, 2], [0, 2]]
    return Instance(
        "small",
        3,
        [
            Item(0, tri, quantity=3, rotations=[0, 90, 180, 270]),
            Item(1, rect, quantity=4, rotations=[0, 90]),
            Item(2, l_shape, quantity=2, rotations=[0, 180]),
        ],
    )


def test_moves_keep_pieces_and_change_order():
    inst = small()
    rots = feasible_rotations(inst)
    order = initial_order(inst)
    rng = random.Random(0)
    items = Counter(it for it, _ in order)
    for _ in range(200):
        for t in (swap(order, rng), insert(order, rng), rotate(order, rng, rots)):
            assert t is not None and t != order
            assert Counter(it for it, _ in t) == items
            assert all(r in rots[it] for it, r in t)
        name, t = neighbor(order, rng, rots)
        assert name in {"swap", "insert", "rotate"} and t != order


def test_no_neighbor_when_all_identical():
    sq = [[0, 0], [1, 0], [1, 1], [0, 1]]
    inst = Instance("same", 2, [Item(0, sq, quantity=4)])
    order = initial_order(inst)
    rng = random.Random(0)
    assert swap(order, rng) is None and insert(order, rng) is None
    assert neighbor(order, rng, feasible_rotations(inst)) is None
    res = local_search(inst, algorithms.get_placer("raster"), 1.0, rows=2)
    assert res.evals == 1 and res.elapsed_s < 1.0


@pytest.mark.parametrize("name", algorithms.COMPARED)
def test_decode_matches_runner(name):
    inst = small()
    placer = algorithms.get_placer(name)
    params = {} if name == "nfp" else {"rows": 30}
    d = decode(inst, placer, initial_order(inst), params)
    sol = run(inst, placer, **params)
    assert d.length == pytest.approx(sol.length)
    assert [(p.item, p.copy, p.x, p.y) for p in d.placements] == [(p.item, p.copy, p.x, p.y) for p in sol.placements]


@pytest.mark.parametrize("name", algorithms.COMPARED)
def test_local_search_not_worse_than_baseline_and_valid(name):
    inst = small()
    placer = algorithms.get_placer(name)
    params = {} if name == "nfp" else {"rows": 30}
    base = decode(inst, placer, initial_order(inst), params).length
    res = local_search(inst, placer, 1.0, seed=0, **params)
    assert not res.timed_out
    assert res.length <= base + 1e-9
    assert validate(inst, res.solution).ok
    assert res.trace[0][1] == pytest.approx(base)
    assert all(a[1] > b[1] for a, b in zip(res.trace, res.trace[1:]))  # 기록은 개선될 때만


def test_deadline_respected_and_timeout_reported():
    inst = Instance.load(JAKOBS1)
    placer = algorithms.get_placer("trig")
    t0 = time.perf_counter()
    res = local_search(inst, placer, 0.01, rows=200)  # 초기해(약 0.2초)도 못 끝낼 시간
    assert res.timed_out and res.solution is None and res.evals == 0
    assert time.perf_counter() - t0 < 1.0
    res = local_search(inst, algorithms.get_placer("raster"), 1.5, rows=200)
    assert not res.timed_out and res.elapsed_s < 1.5 + 0.2
    assert res.best_at(1.5) == res.length


def test_same_seed_same_order_of_moves():
    inst = small()
    placer = algorithms.get_placer("raster")
    r1 = local_search(inst, placer, 0.3, seed=3, rows=30)
    r2 = local_search(inst, placer, 0.3, seed=3, rows=30)
    k = min(len(r1.trace), len(r2.trace))
    assert [t[1:] for t in r1.trace[:k]] == [t[1:] for t in r2.trace[:k]]


# ---------------------------------------------------------------- 정렬 규칙, 유전 알고리즘
from algorithms.search import genetic, rule_search
from algorithms.search.genetic import _keys, order_crossover
from algorithms.search.rules import RULES, rule_order


def test_rule_orders_are_permutations_and_area_desc_is_baseline():
    inst = small()
    base = initial_order(inst)
    assert rule_order(inst, "area_desc") == base
    for r in RULES:
        assert Counter(rule_order(inst, r)) == Counter(base)
    res = rule_search(inst, algorithms.get_placer("raster"), 5.0, rows=30)
    assert res.evals + res.cache_hits == len(RULES)
    assert res.length == min(res.extra["rule_lengths"].values())
    assert validate(inst, res.solution).ok


def test_order_crossover_keeps_segment_and_pieces():
    inst = small()
    rots = feasible_rotations(inst)
    rng = random.Random(1)
    p1 = initial_order(inst)
    p2 = p1
    for _ in range(10):
        p2 = neighbor(p2, rng, rots)[1]
    items = Counter(it for it, _ in p1)
    for _ in range(300):
        c = order_crossover(p1, p2, rng)
        assert len(c) == len(p1) and Counter(it for it, _ in c) == items
        assert len(set(_keys(c))) == len(c)
        assert all(r in rots[it] for it, r in c)
    assert order_crossover(p1, p1, rng) == p1


@pytest.mark.parametrize("name", algorithms.COMPARED)
def test_genetic_not_worse_than_baseline_and_valid(name):
    inst = small()
    placer = algorithms.get_placer(name)
    params = {} if name == "nfp" else {"rows": 30}
    base = decode(inst, placer, initial_order(inst), params).length
    res = genetic(inst, placer, 1.0, seed=0, **params)
    assert not res.timed_out and res.length <= base + 1e-9
    assert validate(inst, res.solution).ok
    assert res.extra["generations"] >= 1


def test_genetic_and_rules_respect_deadline():
    inst = Instance.load(JAKOBS1)
    for fn in (genetic, rule_search):
        res = fn(inst, algorithms.get_placer("trig"), 0.01, rows=200)
        assert res.timed_out and res.solution is None
    res = genetic(inst, algorithms.get_placer("raster"), 1.0, rows=200)
    assert not res.timed_out and res.elapsed_s < 1.2


def test_local_search_starts_from_best_rule():
    inst = small()
    placer = algorithms.get_placer("raster")
    rules = rule_search(inst, placer, 5.0, rows=30)
    res = local_search(inst, placer, 0.5, seed=0, rows=30)
    assert res.length <= rules.length + 1e-9
