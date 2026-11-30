"""배치 순서 탐색 실행 + 검증.

python tools/search.py ls raster data/instances/sparrow/jakobs1.json --time 10
python tools/search.py ga trig experiments/selected.txt --time 60 --seed 1 -o out/

방법: rules(정렬 규칙 6개 중 최선), ls(국소 탐색), ga(유전 알고리즘). 가능 위치 계산: trig, nfp, raster (trig, raster는 rows 200).
제한 시간은 초기해 계산을 포함한다. 결과 길이, 기준선(면적 큰 순) 대비 변화, 평가 횟수를 출력한다.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import algorithms
from algorithms.search import METHODS
from algorithms.search.common import decode, initial_order
from nesting.model import Instance
from nesting.validate import validate


def paths(arg: str) -> list[Path]:
    p = Path(arg)
    if p.suffix == ".txt":
        lines = [ln.split("#")[0].strip() for ln in p.read_text(encoding="utf-8").splitlines()]
        return [ROOT / ln for ln in lines if ln]
    return [p]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("method", choices=list(METHODS))
    ap.add_argument("placer", choices=algorithms.COMPARED)
    ap.add_argument("target", help="instance JSON 또는 목록 .txt")
    ap.add_argument("--time", type=float, default=10.0, help="제한 시간(초), 초기해 포함")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--rows", type=int, default=200)
    ap.add_argument("-o", "--out", type=Path, help="최선 해 solution JSON을 저장할 폴더")
    args = ap.parse_args()
    placer = algorithms.get_placer(args.placer)
    params = {} if args.placer == "nfp" else {"rows": args.rows}
    for path in paths(args.target):
        inst = Instance.load(path)
        res = METHODS[args.method](inst, placer, args.time, seed=args.seed, **params)
        if res.timed_out:
            print(f"{inst.name:10s} 시간 초과 (초기해도 {args.time:g}초 안에 끝나지 않음)")
            continue
        base = decode(inst, placer, initial_order(inst), params).length
        ok = validate(inst, res.solution).ok
        info = {k: v for k, v in res.extra.items() if k in ("restarts", "generations", "best_rule")}
        print(
            f"{inst.name:10s} 길이 {res.length:.4f}  기준선 {base:.4f} ({(res.length / base - 1) * 100:+.2f}%)  "
            f"이용률 {res.solution.utilization * 100:.2f}%  평가 {res.evals}  캐시 {res.cache_hits}  "
            f"{info}  {res.elapsed_s:.1f}초  검증 {'통과' if ok else '실패'}"
        )
        if args.out:
            args.out.mkdir(parents=True, exist_ok=True)
            res.solution.save(args.out / f"{inst.name}.{args.method}_{args.placer}.json")


if __name__ == "__main__":
    main()
