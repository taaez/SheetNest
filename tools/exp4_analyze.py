"""실험 4 결과 분석. tools/exp4_search.py가 만든 CSV와 수렴 기록을 읽어 표와 요약을 만든다.

python tools/exp4_analyze.py                                  # results/exp4_search.csv
python tools/exp4_analyze.py results/exp4_search.csv -o results/exp4
python tools/exp4_analyze.py results/exp4_mult_search.csv          # 복제 실험 → results/exp4_mult_*

출력 (-o 접두어, 기본 results/exp4)
  _summary.md   보고서용 요약: 시점별 9개 조합 표, 요인별 분석, 순위, 상위 2개와 하위 2개, 시간 초과
  _table.csv    인스턴스 × 조합 × 시점마다 평균, 표준편차, 최소 길이, 이용률, 기준선 대비, 최선 대비 차이
  _curves.csv   수렴 곡선 (시점 격자마다 시드 평균 최선 대비 차이)
  _curve_<인스턴스>.svg  수렴 그래프 (가로축 로그 시간)

용어
  기준선      같은 가능 위치 계산으로 면적 큰 순을 한 번 배치한 길이 (baseline_len)
  최선 대비   그 인스턴스, 그 시점에서 9개 조합의 평균 길이 중 가장 짧은 값에 비해 몇 % 긴가.
              인스턴스마다 길이 단위가 달라서 여러 인스턴스를 평균할 때 이 값을 쓴다.
  순서 효과   가능 위치 계산을 고정하고 순서 방법 3종의 최선 대비 차이가 얼마나 벌어지는가(최대 - 최소)
  위치 효과   순서 방법을 고정하고 가능 위치 계산 3종 사이가 얼마나 벌어지는가
  시간 초과   그 시점까지 초기해도 못 끝낸 실행. 평균에서 빼고 따로 센다. 순위에서는 꼴찌로 둔다.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import statistics as st
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
METHODS = ["rules", "ls", "ga"]
PLACERS = ["trig", "nfp", "raster"]
M_NAME = {"rules": "정렬 규칙", "ls": "국소 탐색", "ga": "유전 알고리즘"}
P_NAME = {"trig": "삼각법", "nfp": "NFP", "raster": "래스터"}
COLORS = {"rules": "#888888", "ls": "#2a6fdb", "ga": "#d9534f"}
DASH = {"trig": "", "nfp": "6,3", "raster": "2,2"}


def combo(m: str, p: str) -> str:
    return f"{M_NAME[m]}+{P_NAME[p]}"


def fmt_t(t: float) -> str:
    return f"{t / 60:g}분" if t >= 60 else f"{t:g}초"


def load(path: Path):
    rows = list(csv.DictReader(path.open(encoding="utf-8")))
    cps = sorted({float(k[4:-1]) for k in rows[0] if k.startswith("len_") and k.endswith("s")})
    return rows, cps


def aggregate(rows, cps):
    """(인스턴스, 방법, 위치, 시점) → 통계."""
    by = defaultdict(list)
    meta = {}
    for r in rows:
        key = (r["instance"], r["method"], r["placer"])
        by[key].append(r)
        meta[r["instance"]] = int(r["pieces"])
    agg = {}
    for (inst, m, p), rs in by.items():
        base = next((float(r["baseline_len"]) for r in rs if r["baseline_len"]), None)
        for t in cps:
            vals = [float(r[f"len_{t:g}s"]) for r in rs if r[f"len_{t:g}s"] != ""]
            utils = [float(r[f"util_{t:g}s"]) for r in rs if r[f"util_{t:g}s"] != ""]
            agg[(inst, m, p, t)] = {
                "n": len(rs),
                "ok": len(vals),
                "mean": st.mean(vals) if vals else None,
                "sd": st.stdev(vals) if len(vals) > 1 else 0.0 if vals else None,
                "min": min(vals) if vals else None,
                "util": st.mean(utils) if utils else None,
                "base": base,
                "evals": st.mean(int(r["evals"]) for r in rs),
                "valid": all(r["valid"] in ("True", "") for r in rs),
            }
    insts = sorted(meta, key=lambda n: (meta[n], n))
    for inst in insts:
        for t in cps:
            means = [a["mean"] for (i, _, _, tt), a in agg.items() if i == inst and tt == t and a["mean"] is not None]
            best = min(means) if means else None
            for m in METHODS:
                for p in PLACERS:
                    a = agg.get((inst, m, p, t))
                    if a is None:
                        continue
                    a["gap"] = None if a["mean"] is None or best is None else (a["mean"] / best - 1) * 100
                    a["vs_base"] = None if a["mean"] is None or not a["base"] else (a["mean"] / a["base"] - 1) * 100
    return agg, insts


def f(x, nd=2, sign=False):
    if x is None:
        return "시간 초과"
    return f"{x:+.{nd}f}" if sign else f"{x:.{nd}f}"


def mean_or_none(xs):
    xs = [x for x in xs if x is not None]
    return st.mean(xs) if xs else None


def write_table(agg, insts, cps, path: Path):
    cols = ["instance", "method", "placer", "T_s", "runs", "finished", "mean_len", "sd_len", "min_len", "util_pct"]
    cols += ["vs_baseline_pct", "gap_to_best_pct", "evals_mean", "valid"]
    with path.open("w", newline="", encoding="utf-8") as fo:
        w = csv.writer(fo)
        w.writerow(cols)
        for inst in insts:
            for t in cps:
                for m in METHODS:
                    for p in PLACERS:
                        a = agg.get((inst, m, p, t))
                        if a is None:
                            continue
                        r6 = lambda x: "" if x is None else round(x, 6)  # noqa: E731
                        w.writerow(
                            [inst, m, p, t, a["n"], a["ok"], r6(a["mean"]), r6(a["sd"]), r6(a["min"]), r6(a["util"])]
                            + [r6(a["vs_base"]), r6(a["gap"]), round(a["evals"], 1), a["valid"]]
                        )


def ranks(agg, insts, t):
    """인스턴스마다 9개 조합의 평균 길이 순위(1이 가장 짧음). 시간 초과는 꼴찌 공동."""
    out = defaultdict(list)
    for inst in insts:
        items = [(m, p, agg[(inst, m, p, t)]["mean"]) for m in METHODS for p in PLACERS if (inst, m, p, t) in agg]
        done = sorted([x for x in items if x[2] is not None], key=lambda x: x[2])
        for k, (m, p, _) in enumerate(done, 1):
            out[(m, p)].append(k)
        for m, p, v in items:
            if v is None:
                out[(m, p)].append(len(items))
    return out


def summary(agg, insts, cps, rows, path: Path):
    L = []
    seeds = sorted({int(r["seed"]) for r in rows})
    L.append("# 실험 4 결과 요약\n")
    L.append(f"- 인스턴스 {len(insts)}개: {', '.join(insts)}")
    L.append(f"- 기록 시점: {', '.join(fmt_t(t) for t in cps)}. 시드 {seeds} (정렬 규칙은 무작위가 없어 시드 0만)")
    L.append(f"- 실행 {len(rows)}개, 검증 실패 {sum(r['valid'] == 'False' for r in rows)}개")
    L.append("- 길이는 시드 평균. 최선 대비는 그 인스턴스, 그 시점의 9개 조합 중 가장 짧은 평균에 비해 몇 % 긴가\n")

    for t in cps:
        L.append(f"## 제한 시간 {fmt_t(t)}\n")
        L.append("### 인스턴스별 평균 길이 (괄호는 기준선 대비 %)\n")
        L.append("| 인스턴스 | " + " | ".join(combo(m, p) for m in METHODS for p in PLACERS) + " |")
        L.append("|---" * 10 + "|")
        for inst in insts:
            cells = []
            for m in METHODS:
                for p in PLACERS:
                    a = agg.get((inst, m, p, t))
                    if a is None:
                        cells.append("")
                    elif a["mean"] is None:
                        cells.append("시간 초과")
                    else:
                        sd = f" ±{a['sd']:.2f}" if a["sd"] else ""
                        vb = f" ({a['vs_base']:+.1f}%)" if a["vs_base"] is not None else ""
                        part = f"{a['ok']}/{a['n']} 완료 " if a["ok"] < a["n"] else ""
                        cells.append(f"{part}{a['mean']:.2f}{sd}{vb}")
            L.append(f"| {inst} | " + " | ".join(cells) + " |")
        L.append("")

        L.append("### 조합별 요약 (인스턴스 평균)\n")
        common = [
            i
            for i in insts
            if all((i, m, p, t) in agg and agg[(i, m, p, t)]["mean"] is not None for m in METHODS for p in PLACERS)
        ]
        L.append(f"9개 조합이 모두 끝난 인스턴스(공통): {', '.join(common) or '없음'}\n")
        L.append(
            "| 조합 | 최선 대비 평균 % (공통) | 최선 대비 평균 % (끝난 것 전체) | 기준선 대비 평균 % | 평균 순위 | 1위 횟수 | 시간 초과 인스턴스 | 평균 평가 횟수 |"
        )
        L.append("|---|---|---|---|---|---|---|---|")
        rk = ranks(agg, insts, t)
        order = []
        for m in METHODS:
            for p in PLACERS:
                gaps = [agg[(i, m, p, t)].get("gap") for i in insts if (i, m, p, t) in agg]
                vbs = [agg[(i, m, p, t)].get("vs_base") for i in insts if (i, m, p, t) in agg]
                to = [i for i in insts if (i, m, p, t) in agg and agg[(i, m, p, t)]["mean"] is None]
                ev = mean_or_none([agg[(i, m, p, t)]["evals"] for i in insts if (i, m, p, t) in agg])
                r = rk.get((m, p), [])
                g = mean_or_none(gaps)
                gc = mean_or_none([agg[(i, m, p, t)].get("gap") for i in common])
                order.append((st.mean(r) if r else math.inf, m, p, g))
                L.append(
                    f"| {combo(m, p)} | {f(gc)} | {f(g)} | {f(mean_or_none(vbs), sign=True)} | "
                    f"{st.mean(r):.1f} | {r.count(1)} | {', '.join(to) or '-'} | {f(ev, 0)} |"
                    if r
                    else f"| {combo(m, p)} | - | - | - | - | - | - | - |"
                )
        L.append("")

        L.append("### 요인별 효과 (최선 대비 %의 벌어짐, 인스턴스 평균)\n")
        o_eff, p_eff = [], []
        for inst in insts:
            for p in PLACERS:
                g = [agg[(inst, m, p, t)].get("gap") for m in METHODS if (inst, m, p, t) in agg]
                g = [x for x in g if x is not None]
                if len(g) >= 2:
                    o_eff.append(max(g) - min(g))
            for m in METHODS:
                g = [agg[(inst, m, p, t)].get("gap") for p in PLACERS if (inst, m, p, t) in agg]
                g = [x for x in g if x is not None]
                if len(g) >= 2:
                    p_eff.append(max(g) - min(g))
        L.append(
            f"- 순서 효과 (가능 위치 고정, 순서 3종 사이): 평균 {f(mean_or_none(o_eff))}%p, 최대 {f(max(o_eff) if o_eff else None)}%p"
        )
        L.append(
            f"- 위치 효과 (순서 고정, 가능 위치 3종 사이): 평균 {f(mean_or_none(p_eff))}%p, 최대 {f(max(p_eff) if p_eff else None)}%p"
        )
        L.append(
            "- 시간 초과인 칸은 빼고 계산했다. 시간 초과 자체도 위치 효과의 일부이므로 위 표의 시간 초과 열과 함께 본다."
        )
        L.append(
            "- 아래 표는 공통 인스턴스만으로 계산한 최선 대비 평균 %다(인스턴스 구성이 달라 생기는 치우침을 없앰).\n"
        )
        L.append("| | " + " | ".join(P_NAME[p] for p in PLACERS) + " | 평균 |")
        L.append("|---" * 5 + "|")
        for m in METHODS:
            vals = [mean_or_none([agg[(i, m, p, t)].get("gap") for i in common]) for p in PLACERS]
            L.append(f"| {M_NAME[m]} | " + " | ".join(f(v) for v in vals) + f" | {f(mean_or_none(vals))} |")
        cols = [mean_or_none([agg[(i, m, p, t)].get("gap") for m in METHODS for i in common]) for p in PLACERS]
        L.append("| 평균 | " + " | ".join(f(v) for v in cols) + " | |")
        L.append("")

        order.sort(key=lambda x: (x[0], x[3] if x[3] is not None else math.inf))
        L.append("### 평균 순위 상위 2개, 하위 2개\n")
        for tag, items in (("상위", order[:2]), ("하위", order[-2:])):
            for r, m, p, g in items:
                L.append(f"- {tag}: {combo(m, p)} (평균 순위 {r:.1f}, 최선 대비 {f(g)}%)")
        L.append("")

    L.append("## 시점에 따른 순위 변화 (평균 순위)\n")
    L.append("| 조합 | " + " | ".join(fmt_t(t) for t in cps) + " |")
    L.append("|---" * (len(cps) + 1) + "|")
    rks = {t: ranks(agg, insts, t) for t in cps}
    for m in METHODS:
        for p in PLACERS:
            vals = [rks[t].get((m, p)) for t in cps]
            L.append(f"| {combo(m, p)} | " + " | ".join(f"{st.mean(v):.1f}" if v else "-" for v in vals) + " |")
    L.append("")
    path.write_text("\n".join(L), encoding="utf-8")


def curves(trace_path: Path, rows, agg, insts, cps, out_csv: Path, svg_prefix: Path):
    """수렴 곡선. 시점 격자(로그 간격)마다 시드 평균 최선 길이를 그 인스턴스 마지막 시점의 최선 평균에 대한 %로."""
    if not trace_path.exists():
        return []
    tmax = max(cps)
    grid = sorted({round(x, 3) for x in [tmax * 10 ** (k / 20 - 3) for k in range(61)] if x >= 0.1} | set(cps))
    traces = defaultdict(list)
    for ln in trace_path.open(encoding="utf-8"):
        d = json.loads(ln)
        traces[(d["instance"], d["method"], d["placer"])].append(d["trace"])
    best_final = {}
    for inst in insts:
        v = [agg[(inst, m, p, tmax)]["mean"] for m in METHODS for p in PLACERS if (inst, m, p, tmax) in agg]
        v = [x for x in v if x is not None]
        best_final[inst] = min(v) if v else None
    written = []
    with out_csv.open("w", newline="", encoding="utf-8") as fo:
        w = csv.writer(fo)
        w.writerow(["instance", "method", "placer", "t_s", "mean_gap_to_final_best_pct", "runs_with_solution"])
        for inst in insts:
            series = {}
            for m in METHODS:
                for p in PLACERS:
                    trs = traces.get((inst, m, p))
                    if not trs or not best_final[inst]:
                        continue
                    pts = []
                    for t in grid:
                        vals = []
                        for tr in trs:
                            b = None
                            for tt, length, _ in tr:
                                if tt <= t:
                                    b = length
                            if b is not None:
                                vals.append(b)
                        if len(vals) == len(trs):  # 모든 시드가 해를 가진 시점부터 그린다
                            g = (st.mean(vals) / best_final[inst] - 1) * 100
                            pts.append((t, g))
                            w.writerow([inst, m, p, t, round(g, 4), len(vals)])
                    series[(m, p)] = pts
            if series:
                path = svg_prefix.with_name(f"{svg_prefix.name}_curve_{inst}.svg")
                path.write_text(svg(inst, series, grid[0], tmax), encoding="utf-8")
                written.append(path)
    return written


def svg(inst, series, t0, t1) -> str:
    W, H, left, r, top, b = 760, 420, 60, 170, 30, 50
    ys = [g for pts in series.values() for _, g in pts]
    ymax = max(1.0, min(max(ys), 30.0)) if ys else 1.0
    X = lambda t: left + (math.log10(t) - math.log10(t0)) / (math.log10(t1) - math.log10(t0)) * (W - left - r)  # noqa: E731
    Y = lambda g: top + (1 - min(g, ymax) / ymax) * (H - top - b)  # noqa: E731
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" font-family="sans-serif" font-size="12">']
    out.append(f'<rect width="{W}" height="{H}" fill="white"/>')
    out.append(f'<text x="{left}" y="18" font-size="14">{inst}: 시간에 따른 최선 길이 (마지막 시점 최선 대비 %)</text>')
    for k in range(6):
        g = ymax * k / 5
        out.append(f'<line x1="{left}" x2="{W - r}" y1="{Y(g):.1f}" y2="{Y(g):.1f}" stroke="#eee"/>')
        out.append(f'<text x="{left - 6}" y="{Y(g) + 4:.1f}" text-anchor="end">{g:.1f}</text>')
    t = 10 ** math.ceil(math.log10(t0))
    while t <= t1 * 1.0001:
        out.append(f'<line x1="{X(t):.1f}" x2="{X(t):.1f}" y1="{top}" y2="{H - b}" stroke="#eee"/>')
        out.append(f'<text x="{X(t):.1f}" y="{H - b + 16}" text-anchor="middle">{fmt_t(t)}</text>')
        t *= 10
    out.append(f'<text x="{(left + W - r) / 2}" y="{H - 12}" text-anchor="middle">경과 시간 (로그)</text>')
    for k, ((m, p), pts) in enumerate(sorted(series.items(), key=lambda x: (METHODS.index(x[0][0]), x[0][1]))):
        if pts:
            d = " ".join(f"{X(t):.1f},{Y(g):.1f}" for t, g in pts)
            dash = f' stroke-dasharray="{DASH[p]}"' if DASH[p] else ""
            out.append(f'<polyline points="{d}" fill="none" stroke="{COLORS[m]}" stroke-width="2"{dash}/>')
        yy = top + 14 + k * 18
        dash = f' stroke-dasharray="{DASH[p]}"' if DASH[p] else ""
        out.append(
            f'<line x1="{W - r + 10}" x2="{W - r + 40}" y1="{yy}" y2="{yy}" stroke="{COLORS[m]}" stroke-width="2"{dash}/>'
        )
        out.append(f'<text x="{W - r + 46}" y="{yy + 4}">{combo(m, p)}</text>')
    out.append("</svg>")
    return "\n".join(out)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("csv", nargs="?", type=Path, default=ROOT / "results/exp4_search.csv")
    ap.add_argument("--trace", type=Path, help="수렴 기록 (기본: CSV와 같은 폴더의 exp4_trace.jsonl)")
    ap.add_argument("-o", "--out", type=Path, help="출력 접두어 (기본: CSV 폴더/exp4)")
    args = ap.parse_args()
    rows, cps = load(args.csv)
    agg, insts = aggregate(rows, cps)
    stem = args.csv.stem.replace("_search", "")  # exp4_search.csv → exp4, exp4_mult_search.csv → exp4_mult
    prefix = args.out or args.csv.with_name(stem)
    prefix.parent.mkdir(parents=True, exist_ok=True)
    write_table(agg, insts, cps, prefix.with_name(prefix.name + "_table.csv"))
    summary(agg, insts, cps, rows, prefix.with_name(prefix.name + "_summary.md"))
    trace = args.trace or args.csv.with_name(stem + "_trace.jsonl")
    svgs = curves(trace, rows, agg, insts, cps, prefix.with_name(prefix.name + "_curves.csv"), prefix)
    print(f"{prefix.name}_summary.md, _table.csv, _curves.csv, 그래프 {len(svgs)}개 → {prefix.parent}")


if __name__ == "__main__":
    main()
