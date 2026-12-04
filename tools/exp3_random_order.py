"""실험 3. 무작위 순서로 배치 순서와 가능 위치 계산이 사용 길이에 주는 영향을 비교한다.

python tools/exp3_random_order.py                                    # 선정 7개, 순서 300개와 21개
python tools/exp3_random_order.py --only fu jakobs1                  # 일부만
python tools/exp3_random_order.py --summary experiments/results      # 이미 만든 CSV로 표만 다시 만든다

출력
  exp3_random.csv   래스터(rows 200)로 배치한 무작위 순서 300개의 길이.
                    length는 순서만 섞은 길이, length_random_rotation은 회전도 무작위로 고른 길이
  exp3_methods.csv  면적 큰 순과 무작위 순서 20개를 세 방법으로 배치한 길이 (gardeyn1은 NFP가 오래 걸려 제외)
order 열의 area_desc는 면적 큰 순이다. 사용 길이만 비교하므로 어느 컴퓨터에서 돌려도 결과가 같다.
"""

from __future__ import annotations

import argparse
import csv
import random
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import algorithms
from nesting import geometry as g
from nesting.collision import tolerance_for
from nesting.model import Instance
from nesting.runner import run
from nesting.sequence import fixed_sequence
from nesting.validate import validate

NAMES = ["fu", "jakobs1", "shapes0", "shirts", "trousers", "swim", "gardeyn1"]
METHODS = ["trig", "nfp", "raster"]
ROWS = 200


def length(inst: Instance, method: str, seq, check: bool = False) -> float:
    params = {} if method == "nfp" else {"rows": ROWS}
    sol = run(inst, algorithms.get_placer(method), sequence=seq, **params)
    if check:
        rep = validate(inst, sol)
        if not rep.ok:
            raise SystemExit(str(rep))
    return sol.length


def feasible_rotations(inst: Instance) -> dict[int, list[float]]:
    """부품마다 원판 폭에 들어가는 회전."""
    eps = tolerance_for(inst.sheet_width)
    out = {}
    for it in inst.items:
        boxes = {r: g.bbox(g.rotate(it.polygon, r)) for r in it.rotations}
        out[it.id] = [r for r, (_, y0, _, y1) in boxes.items() if y1 - y0 <= inst.sheet_width + eps]
    return out


def random_orders(inst: Instance, n: int) -> list[list]:
    base, rots, rng = fixed_sequence(inst), feasible_rotations(inst), random.Random(2026)
    rows = [["area_desc", length(inst, "raster", base, check=True), ""]]
    for i in range(n):
        seq = list(base)
        rng.shuffle(seq)
        seq_rot = [(item, rng.choice(rots[item])) for item, _ in seq]
        rows.append([f"r{i}", length(inst, "raster", seq, i < 3), length(inst, "raster", seq_rot, i < 3)])
    return rows


def same_orders(inst: Instance, k: int) -> list[list]:
    base, rng = fixed_sequence(inst), random.Random(7)
    seqs = [("area_desc", base)]
    for i in range(k):
        seq = list(base)
        rng.shuffle(seq)
        seqs.append((f"r{i}", seq))
    return [[tag] + [length(inst, m, seq, tag in ("area_desc", "r0")) for m in METHODS] for tag, seq in seqs]


def read(path: Path) -> dict[str, list[dict]]:
    by: dict[str, list[dict]] = {}
    with path.open(encoding="utf-8") as f:
        for r in csv.DictReader(f):
            by.setdefault(r["instance"], []).append(r)
    return by


def summary(folder: Path) -> None:
    print("\n무작위 순서의 사용 길이 (래스터, 면적 큰 순 대비)\n")
    print(
        "| 도면 | 면적 큰 순 | 가장 짧은 순서 | 중간값 | 가장 긴 순서 | 최장과 최단의 차 | 면적 큰 순보다 짧은 비율 |"
    )
    print("|---|---|---|---|---|---|---|")
    for name, rows in read(folder / "exp3_random.csv").items():
        base = float(rows[0]["length"])
        v = [float(r["length"]) for r in rows[1:]]
        lo, mid, hi = (100 * (x / base - 1) for x in (min(v), statistics.median(v), max(v)))
        better = 100 * sum(x < base - 1e-9 for x in v) / len(v)
        print(f"| {name} | {base:.2f} | {lo:+.1f}% | {mid:+.1f}% | {hi:+.1f}% | {hi - lo:.1f}% | {better:.1f}% |")

    print("\n같은 순서에서 방법에 따른 차이와 순서에 따른 차이\n")
    print("| 도면 | 방법 차이 평균 | 방법 차이 최대 | 순서 차이 삼각법 | 순서 차이 NFP | 순서 차이 래스터 |")
    print("|---|---|---|---|---|---|")
    for name, rows in read(folder / "exp3_methods.csv").items():
        v = {m: [float(r[m]) for r in rows] for m in METHODS}
        gaps = [100 * (max(t) / min(t) - 1) for t in zip(*v.values())]
        spread = " | ".join(f"{100 * (max(v[m]) - min(v[m])) / v[m][0]:.1f}%" for m in METHODS)
        print(f"| {name} | {statistics.mean(gaps):.1f}% | {max(gaps):.1f}% | {spread} |")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--only", nargs="+", default=NAMES, help="도면 이름")
    ap.add_argument("-n", type=int, default=300, help="래스터로 배치할 무작위 순서 수")
    ap.add_argument("-k", type=int, default=20, help="세 방법으로 배치할 무작위 순서 수")
    ap.add_argument("-o", "--output", type=Path, default=ROOT / "results", help="결과 폴더")
    ap.add_argument("--summary", type=Path, metavar="폴더", help="이 폴더의 CSV로 표만 만든다")
    args = ap.parse_args()
    if args.summary:
        return summary(args.summary)

    args.output.mkdir(parents=True, exist_ok=True)
    with (
        (args.output / "exp3_random.csv").open("w", newline="", encoding="utf-8") as fr,
        (args.output / "exp3_methods.csv").open("w", newline="", encoding="utf-8") as fm,
    ):
        wr, wm = csv.writer(fr, lineterminator="\n"), csv.writer(fm, lineterminator="\n")
        wr.writerow(["instance", "order", "length", "length_random_rotation"])
        wm.writerow(["instance", "order", *METHODS])
        for name in args.only:
            inst = Instance.load(ROOT / f"data/instances/sparrow/{name}.json")
            wr.writerows([name, *row] for row in random_orders(inst, args.n))
            if name != "gardeyn1":
                wm.writerows([name, *row] for row in same_orders(inst, args.k))
            print(f"{name} 완료", flush=True)
    summary(args.output)


if __name__ == "__main__":
    main()
