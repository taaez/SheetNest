"""웹 화면 v3의 탐색 연결부(web_v3/search_bridge.py)와 사이트 빌드 검사.

브라우저에서는 같은 코드가 Pyodide로 돌기 때문에, 여기서 통과하면 웹에서도 같은 값을 낸다.
"""

import json
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "web_v3"))
sys.path.insert(0, str(ROOT / "web"))
sys.path.insert(0, str(ROOT / "tools"))

import bridge  # noqa: E402
import build_web  # noqa: E402
import search_bridge  # noqa: E402

from algorithms.search import common  # noqa: E402

FU = ROOT / "data/instances/sparrow/fu.json"


def test_combos_lists_three_by_three():
    c = json.loads(search_bridge.combos())
    assert [o["name"] for o in c["orders"]] == ["rules", "ls", "ga"]
    assert [p["name"] for p in c["placers"]] == ["trig", "nfp", "raster"]


def test_search_ok_valid_and_progress():
    bridge.load_path(str(FU))
    msgs = []
    r = json.loads(search_bridge.run_search("ls", "nfp", 1.0, 0, lambda s: msgs.append(json.loads(s))))
    assert r["status"] == "ok" and r["valid"]
    assert r["key"] == "ls+nfp"
    assert len(r["placements"]) == 12
    assert r["length"] <= r["baseline_length"]  # 기준선(면적 큰 순 한 번)보다 길어지지 않는다
    assert r["baseline_length"] == r["trace"][0][1]
    assert msgs and msgs[0]["evals"] == 1
    assert [m["best"] for m in msgs] == sorted([m["best"] for m in msgs], reverse=True)  # 최선 길이는 줄기만 한다
    assert common.Evaluator.__call__.__name__ == "__call__"  # 실행이 끝나면 감싼 것을 되돌린다


def test_search_sends_best_so_far_snapshot():
    """멈추거나 작업자를 끝내도 쓸 수 있도록, 계산 중에 최선 배치(snap)를 보낸다. 형식은 끝난 결과와 같다."""
    bridge.load_path(str(FU))
    msgs = []
    r = json.loads(search_bridge.run_search("ls", "raster", 1.0, 0, lambda s: msgs.append(json.loads(s))))
    snaps = [m["snap"] for m in msgs if "snap" in m]
    assert snaps, "첫 배치가 끝나면 최선 배치를 보내야 한다"
    first = snaps[0]
    assert first["status"] == "ok" and first["valid"] and len(first["placements"]) == 12
    assert first["key"] == "ls+raster" and first["baseline_length"] == first["trace"][0][1]
    assert all(set(r) <= set(s) | {"extra"} for s in snaps)  # 끝난 결과의 키를 모두 가진다
    assert snaps[-1]["length"] >= r["length"]  # 마지막으로 보낸 것보다 끝난 결과가 길지 않다


def test_search_matches_exp4_rules():
    """정렬 규칙은 무작위가 없어 실험 4(tools/exp4_search.py)와 같은 길이를 낸다."""
    bridge.load_path(str(FU))
    r = json.loads(search_bridge.run_search("rules", "nfp", 10.0, 0))
    assert abs(r["length"] - 36.458333) < 1e-5


def test_search_timeout_and_errors():
    bridge.load_path(str(FU))
    r = json.loads(search_bridge.run_search("ga", "raster", 0.0, 0))
    assert r["status"] == "timeout" and r["evals"] == 0
    r = json.loads(search_bridge.run_search("nope", "nfp", 1.0, 0))
    assert r["status"] == "error"


def test_build_site_v3(tmp_path):
    """v3는 site/v3/에 따로 들어가고, py.zip에만 search_bridge.py를 더한다. 기존 화면과 v2는 그대로다."""
    site = tmp_path / "site"
    build_web.build(site)
    v3 = site / build_web.V3
    for name in build_web.V3_STATIC:
        assert (v3 / name).read_bytes() == (ROOT / "web_v3" / name).read_bytes(), name
    v3_names = set(zipfile.ZipFile(v3 / "py.zip").namelist())
    base_names = set(zipfile.ZipFile(site / "py.zip").namelist())
    assert v3_names - base_names == {"search_bridge.py"}
    assert "algorithms/search/genetic.py" in v3_names
    assert "search_bridge.py" not in set(zipfile.ZipFile(site / build_web.V2 / "py.zip").namelist())
    idx = json.loads((v3 / "data/index.json").read_text(encoding="utf-8"))
    assert all((v3 / e["file"]).exists() for e in idx)
