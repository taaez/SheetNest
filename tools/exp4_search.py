"""실험 4. 배치 순서 3종 × 가능 위치 계산 3종 = 9개 조합, 제한 시간 T 안의 최소 길이.

python tools/exp4_search.py                                   # 선정 7개, 9개 조합, 시드 0 1 2, 최대 600초
python tools/exp4_search.py --jobs 2                          # 작업 2개 동시 (서버 2코어)
python tools/exp4_search.py --time-max 300 --checkpoints 60 300
python tools/exp4_search.py --instances fu jakobs1 --methods ls ga --placers raster --time-max 20 --checkpoints 10 20
python tools/exp4_search.py --instances shirts --mult 1 4 16 -o results/exp4_mult_search.csv   # 복제 실험

한 번 실행(최대 시간 --time-max)하면서 --checkpoints 시점마다 그때까지의 최선 길이를 읽는다.
탐색은 제한 시간에 따라 동작이 바뀌지 않으므로, t초 시점 값은 제한 시간 t로 따로 돌린 결과와 같다
(t를 넘겨 끝난 평가는 그 시점 값에 들어가지 않는다).

출력
  results/exp4_search.csv       한 줄에 (인스턴스, 방법, 가능 위치, 시드) 하나. 끝난 줄은 다시 돌리지 않는다(이어 돌리기)
  results/exp4_trace.jsonl      최선 길이가 바뀐 시점 기록 (수렴 그래프용)
  results/exp4_search.meta.txt  컴퓨터, Python 버전, 실행 조건
열
  len_<t>s, util_<t>s : t초 시점의 최선 길이와 이용률. 초기해도 못 끝냈으면 빈칸(시간 초과)
  baseline_len        : 면적 큰 순 한 번 배치한 길이 (정렬 규칙 기준선, 시간 제한 없음)
  evals, cache_hits   : 실제 배치 횟수, 캐시로 건너뛴 횟수
  extra               : 방법별 정보 (재시작, 세대 수, 고른 규칙 등)
정렬 규칙은 무작위가 없으므로 시드 0 하나만 돌린다.
--mult로 부품 수량을 배수만큼 늘린 입력도 돌릴 수 있다(실험 2와 같은 복제 방식). 배수가 1보다 크면
instance 열은 "shirts_x4"처럼 적고, pieces 열이 늘어난 부품 수다.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import platform
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import algorithms
from algorithms.search import METHODS
from algorithms.search.common import decode, initial_order
from nesting.model import Instance
from nesting.validate import validate

KEY = ("instance", "method", "placer", "seed")


def selected() -> dict[str, Path]:
    text = (ROOT / "experiments/selected.txt").read_text(encoding="utf-8")
    paths = [ROOT / ln.split("#")[0].strip() for ln in text.splitlines() if ln.split("#")[0].strip()]
    return {p.stem: p for p in paths}


def cpu_name() -> str:
    """CPU 이름. Linux에서는 platform.processor()가 비어 있는 경우가 많아 /proc/cpuinfo를 읽는다."""
    try:
        for ln in Path("/proc/cpuinfo").read_text().splitlines():
            if ln.startswith("model name"):
                return ln.split(":", 1)[1].strip()
    except OSError:
        pass
    return platform.processor() or platform.machine()


def load_instance(path: str | Path, mult: int = 1) -> Instance:
    """도면을 읽고 부품마다 수량을 mult배로 늘린다 (tools/exp2_scaling.py와 같은 방식)."""
    if mult == 1:
        return Instance.load(path)
    d = json.loads(Path(path).read_text(encoding="utf-8"))
    for it in d["items"]:
        it["quantity"] *= mult
    d["name"] = f"{d.get('name', Path(path).stem)}_x{mult}"
    return Instance.from_dict(d)


def label(name: str, mult: int) -> str:
    return name if mult == 1 else f"{name}_x{mult}"


def params_for(placer: str, rows: int) -> dict:
    return {} if placer == "nfp" else {"rows": rows}


def run_one(task: dict) -> tuple[dict, dict]:
    """작업 하나. 별도 프로세스에서 돈다."""
    inst = load_instance(task["path"], task.get("mult", 1))
    placer = algorithms.get_placer(task["placer"])
    params = params_for(task["placer"], task["rows"])
    res = METHODS[task["method"]](inst, placer, task["time_max"], seed=task["seed"], **params)
    W, area = inst.sheet_width, inst.total_area
    row = {k: task[k] for k in KEY}
    row |= {"pieces": inst.total_quantity, "time_max_s": task["time_max"], "rows": params.get("rows", "")}
    for t in task["checkpoints"]:
        b = res.best_at(t)
        row[f"len_{t:g}s"] = "" if b is None else round(b, 6)
        row[f"util_{t:g}s"] = "" if b is None else round(area / (W * b) * 100, 3)
    row["final_len"] = "" if res.length is None else round(res.length, 6)
    row["timed_out"] = res.timed_out
    row["evals"] = res.evals
    row["cache_hits"] = res.cache_hits
    row["elapsed_s"] = round(res.elapsed_s, 2)
    row["valid"] = "" if res.solution is None else validate(inst, res.solution).ok
    row["baseline_len"] = task.get("baseline_len", "")
    row["extra"] = json.dumps(res.extra, ensure_ascii=False)
    trace = {k: task[k] for k in KEY} | {"trace": [[round(a, 3), b, c] for a, b, c in res.trace]}
    return row, trace


def baseline_lengths(
    names: list[str], mults: list[int], paths: dict[str, Path], placers: list[str], rows: int, skip: set
) -> dict:
    """면적 큰 순 한 번 배치한 길이. 오래 걸리는 조합(skip)은 빈칸. 키는 (표시 이름, 방법)."""
    out = {}
    for n in names:
        for m in mults:
            inst = load_instance(paths[n], m)
            lab = label(n, m)
            for p in placers:
                if (lab, p) in skip or (n, p) in skip:
                    out[(lab, p)] = ""
                    continue
                d = decode(inst, algorithms.get_placer(p), initial_order(inst), params_for(p, rows))
                out[(lab, p)] = round(d.length, 6)
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--instances", nargs="*", help="인스턴스 이름 (기본: experiments/selected.txt 7개)")
    ap.add_argument("--methods", nargs="*", default=list(METHODS), choices=list(METHODS))
    ap.add_argument("--placers", nargs="*", default=list(algorithms.COMPARED), choices=algorithms.COMPARED)
    ap.add_argument("--seeds", nargs="*", type=int, default=[0, 1, 2])
    ap.add_argument("--mult", nargs="*", type=int, default=[1], help="부품 수량 배수 (복제 실험, 예: 1 4 16)")
    ap.add_argument("--time-max", type=float, default=600.0, help="한 실행의 제한 시간(초), 초기해 포함")
    ap.add_argument("--checkpoints", nargs="*", type=float, default=[60, 300, 600], help="기록할 제한 시간 T(초)")
    ap.add_argument("--rows", type=int, default=200)
    ap.add_argument("--jobs", type=int, default=1, help="동시에 돌릴 작업 수 (코어 수 이하)")
    ap.add_argument(
        "--skip-baseline", nargs="*", default=["gardeyn1:nfp"], help="기준선 계산을 건너뛸 인스턴스:방법 (오래 걸림)"
    )
    ap.add_argument("-o", "--output", type=Path, default=ROOT / "results/exp4_search.csv")
    args = ap.parse_args()
    checkpoints = sorted(t for t in args.checkpoints if t <= args.time_max)
    if not checkpoints or checkpoints[-1] != args.time_max:
        checkpoints.append(args.time_max)

    paths = selected()
    names = args.instances or list(paths)
    for n in names:
        if n not in paths:
            paths[n] = ROOT / f"data/instances/sparrow/{n}.json"

    out = args.output
    out.parent.mkdir(parents=True, exist_ok=True)
    trace_path = out.with_name(out.stem.replace("_search", "") + "_trace.jsonl")
    meta_path = out.with_suffix(".meta.txt")

    done = set()
    if out.exists():
        with out.open(encoding="utf-8") as f:
            for r in csv.DictReader(f):
                done.add((r["instance"], r["method"], r["placer"], int(r["seed"])))

    tasks = []
    for n in names:
        for mult in args.mult:
            lab = label(n, mult)
            for m in args.methods:
                for p in args.placers:
                    for s in [0] if m == "rules" else args.seeds:
                        if (lab, m, p, s) not in done:
                            tasks.append(
                                {
                                    "instance": lab,
                                    "method": m,
                                    "placer": p,
                                    "seed": s,
                                    "path": str(paths[n]),
                                    "mult": mult,
                                }
                            )
    tasks.sort(key=lambda t: t["method"] != "rules")  # 금방 끝나는 정렬 규칙을 먼저

    slow = sum(1 for t in tasks if t["method"] != "rules")
    est_h = slow * args.time_max / max(1, args.jobs) / 3600
    info = (
        f"# {platform.platform()} / {cpu_name()} / Python {platform.python_version()}"
        f" / cpu {os.cpu_count()} / jobs {args.jobs}\n"
        f"# time_max {args.time_max:g}s, checkpoints {checkpoints}, seeds {args.seeds}, rows {args.rows}, mult {args.mult}\n"
        f"# 작업 {len(tasks)}개 (이미 끝난 {len(done)}개 제외), 예상 약 {est_h:.1f}시간\n"
    )
    print(info, end="", flush=True)
    with meta_path.open("a", encoding="utf-8") as f:
        f.write(time.strftime("# %Y-%m-%d %H:%M:%S\n") + info)
    if not tasks:
        return

    skip = {tuple(s.split(":")) for s in args.skip_baseline}
    base = baseline_lengths(names, args.mult, paths, args.placers, args.rows, skip)
    for t in tasks:
        t |= {"rows": args.rows, "time_max": args.time_max, "checkpoints": checkpoints}
        t["baseline_len"] = base[(t["instance"], t["placer"])]

    cols = list(KEY) + ["pieces", "time_max_s", "rows"]
    for t in checkpoints:
        cols += [f"len_{t:g}s", f"util_{t:g}s"]
    cols += ["final_len", "timed_out", "evals", "cache_hits", "elapsed_s", "valid", "baseline_len", "extra"]
    new_file = not out.exists()
    t_start = time.time()
    with (
        out.open("a", newline="", encoding="utf-8") as f,
        trace_path.open("a", encoding="utf-8") as ft,
        ProcessPoolExecutor(max_workers=args.jobs) as pool,
    ):
        w = csv.DictWriter(f, fieldnames=cols)
        if new_file:
            w.writeheader()
        futures = {pool.submit(run_one, t): t for t in tasks}
        for i, fut in enumerate(as_completed(futures), 1):
            t = futures[fut]
            try:
                row, trace = fut.result()
            except Exception as e:  # 한 작업이 실패해도 나머지는 계속
                print(f"[{i}/{len(tasks)}] 실패 {t['instance']} {t['method']}+{t['placer']} seed {t['seed']}: {e!r}")
                continue
            w.writerow(row)
            f.flush()
            ft.write(json.dumps(trace, ensure_ascii=False) + "\n")
            ft.flush()
            last = row[f"len_{checkpoints[-1]:g}s"]
            print(
                f"[{i}/{len(tasks)}] {row['instance']:9s} {row['method']:5s}+{row['placer']:6s} seed {row['seed']} "
                f"길이 {last if last != '' else '시간 초과'}  평가 {row['evals']}  검증 {row['valid']}  "
                f"(경과 {(time.time() - t_start) / 60:.0f}분)",
                flush=True,
            )


if __name__ == "__main__":
    main()
