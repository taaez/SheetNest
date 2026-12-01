"""웹 화면 v3의 계산 연결부. 제한 시간 안에서 배치 순서를 탐색한다(실험 4와 같은 코드).

도면 읽기와 현재 도면은 web/bridge.py를 그대로 쓰고, 이 파일은 탐색 실행과 결과 정리만 맡는다.
배치 순서 3종(algorithms/search: 정렬 규칙, 국소 탐색, 유전 알고리즘)과 가능 위치 계산 3종을 조합해
tools/exp4_search.py와 같은 함수(METHODS)를 같은 설정(rows 200)으로 부른다.

진행 상황은 progress(문자열 JSON) 콜백으로 보낸다. 탐색 코드는 고치지 않고, 실행하는 동안만
평가기(Evaluator)의 호출을 감싸 최선 길이가 바뀌었을 때와 0.3초마다 알린다.

최선 길이가 바뀌면 그때까지의 최선 배치(snap)도 몇 초에 한 번 함께 보낸다. 멈추기를 누르거나 조각 하나를 놓는 데
너무 오래 걸려 화면이 작업자를 끝내도, 화면은 마지막으로 받은 최선 배치를 결과로 쓸 수 있다.
"""

from __future__ import annotations

import json
import math
import time
import traceback

import bridge

import algorithms
from algorithms.search import METHODS, common
from nesting import geometry as g
from nesting.model import make_solution
from nesting.validate import validate

ORDERS = [
    ("rules", "정렬 규칙", "정렬 기준 6가지(면적, 둘레, 상자 길이 등)로 한 번씩 배치해 가장 짧은 것을 고릅니다."),
    ("ls", "국소 탐색", "두 조각을 맞바꾸거나 옮기거나 돌려 보고, 길이가 줄면 받아들이기를 되풀이합니다."),
    ("ga", "유전 알고리즘", "순서 20개를 섞고 바꾸며 짧은 순서를 남깁니다."),
]
PLACERS = [
    ("trig", "삼각법", "세로줄마다 겹치지 않는 가장 낮은 자리를 직접 계산합니다."),
    ("nfp", "NFP", "두 조각이 맞닿는 경계를 미리 만들어 두고 점 하나로 판정합니다."),
    ("raster", "래스터", "원판을 칸으로 나눠 비교합니다. 빠르지만 칸 단위라 조금 길게 나올 수 있습니다."),
]
ROWS = 200  # 실험 4와 같은 값 (삼각법과 래스터)
PROGRESS_EVERY_S = 0.3
SNAP_EVERY_S = 3.0  # 최선 배치를 보내는 최소 간격. 검사 시간이 길면 그 5배까지 늘린다


def combos() -> str:
    """화면에 보여 줄 배치 순서와 가능 위치 계산 목록."""
    placers = set(algorithms.COMPARED)
    return json.dumps(
        {
            "orders": [{"name": n, "label": lb, "desc": d} for n, lb, d in ORDERS if n in METHODS],
            "placers": [{"name": n, "label": lb, "desc": d} for n, lb, d in PLACERS if n in placers],
        },
        ensure_ascii=False,
    )


def _params(placer: str) -> dict:
    return {} if placer == "nfp" else {"rows": ROWS}


def run_search(method: str, placer: str, time_limit_s: float, seed: int = 0, progress=None) -> str:
    """현재 도면에 (배치 순서, 가능 위치 계산) 조합 하나를 제한 시간 동안 실행한다."""
    inst = bridge._require()
    base = {"method": method, "placer": placer, "key": f"{method}+{placer}", "time_limit_s": time_limit_s, "seed": seed}
    try:
        placer_cls = algorithms.get_placer(placer)
        search = METHODS[method]
    except KeyError as e:
        return json.dumps({**base, "status": "error", "message": f"알 수 없는 방법: {e}"}, ensure_ascii=False)

    orig = common.Evaluator.__call__
    last = [0.0]
    snap = {"at": -1e9, "pending": False, "every": SNAP_EVERY_S}

    def watched(self, order):
        n = len(self.trace)
        out = orig(self, order)
        if progress is not None:
            now = time.perf_counter()
            improved = len(self.trace) != n
            snap["pending"] = snap["pending"] or improved
            msg = None
            if improved or now - last[0] >= PROGRESS_EVERY_S:
                last[0] = now
                best = self.best_length if math.isfinite(self.best_length) else None
                msg = {"t": now - self.t0, "best": best, "evals": self.evals}
            if snap["pending"] and self.best_placements is not None and now - snap["at"] >= snap["every"]:
                t0 = time.perf_counter()
                sol = make_solution(inst, base["key"], self.best_placements, (now - self.t0) * 1000, {})
                info = {
                    **base,
                    "evals": self.evals,
                    "cache_hits": self.cache_hits,
                    "elapsed_s": now - self.t0,
                    "trace": _trace(self.trace),
                    "extra": {},
                }
                msg = msg or {"t": now - self.t0, "best": self.best_length, "evals": self.evals}
                msg["snap"] = _pack(inst, sol, info, self.trace)
                spent = time.perf_counter() - t0
                snap.update(at=time.perf_counter(), pending=False, every=max(SNAP_EVERY_S, 5 * spent))
            if msg is not None:
                progress(json.dumps(msg, ensure_ascii=False, default=_json_default))
        return out

    common.Evaluator.__call__ = watched
    try:
        res = search(inst, placer_cls, float(time_limit_s), seed=int(seed), **_params(placer))
    except Exception as e:
        tb = traceback.format_exc(limit=4)
        return json.dumps(
            {**base, "status": "error", "message": f"{type(e).__name__}: {e}", "trace": tb}, ensure_ascii=False
        )
    finally:
        common.Evaluator.__call__ = orig

    info = {
        **base,
        "evals": res.evals,
        "cache_hits": res.cache_hits,
        "elapsed_s": res.elapsed_s,
        "trace": _trace(res.trace),
        "extra": res.extra,
    }
    if res.solution is None:
        return json.dumps({**info, "status": "timeout"}, ensure_ascii=False, default=_json_default)
    return json.dumps(_pack(inst, res.solution, info, res.trace), ensure_ascii=False, default=_json_default)


def _trace(trace) -> list:
    return [[round(t, 3), length, n] for t, length, n in trace]


def _pack(inst, sol, info: dict, trace) -> dict:
    """화면에 보낼 결과(검사, 배치 좌표 포함). 끝난 결과와 중간의 최선 배치(snap)가 같은 형식을 쓴다."""
    rep = validate(inst, sol)
    by_id = {it.id: it for it in inst.items}
    placed = [
        {
            "item": p.item,
            "copy": p.copy,
            "rotation": p.rotation,
            "x": p.x,
            "y": p.y,
            "pts": [[round(x, 6), round(y, 6)] for x, y in g.transform(by_id[p.item].polygon, p.rotation, p.x, p.y)],
        }
        for p in sol.placements
    ]
    lb = inst.length_lower_bound
    # 기준선: 탐색이 처음 평가한 순서(면적 큰 순)의 길이. 지금까지의 웹(v2)이 한 번 배치한 결과와 같다
    baseline = trace[0][1] if trace else None
    return {
        **info,
        "status": "ok",
        "length": sol.length,
        "utilization": sol.utilization,
        "lower_bound": lb,
        "over_lower_bound": (sol.length / lb - 1) if lb > 0 else None,
        "baseline_length": baseline,
        "valid": rep.ok,
        "valid_errors": rep.errors[:5],
        "placements": placed,
        "solution": sol.to_dict(),
    }


def _json_default(o):
    if isinstance(o, float) and not math.isfinite(o):
        return None
    if isinstance(o, (set, tuple)):
        return list(o)
    return str(o)
