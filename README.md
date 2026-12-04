# SheetNest

판재 절단 배치(2D irregular nesting / strip packing) 알고리즘 비교 프로젝트 — 동국대 알고리즘 4조

모양이 제각각인 다각형 부품을 폭이 고정된 원판 위에 겹치지 않게 배치한다. 목표는 **정해진 제한 시간 T 안에서 사용 길이를 최소로 하는 것**이다.

배치는 배치 순서, 위치 선택, 가능 위치 계산의 세 단계로 이루어진다. 사용 길이를 가장 크게 바꾸는 것은 배치 순서이고,
배치 시간의 대부분을 쓰는 것은 가능 위치 계산이다. 가능 위치 계산이 빠를수록 T 안에 더 많은 순서를 시험할 수 있으므로,
두 단계를 각각 세 가지 방법으로 구현하고 결합한 **9개 조합**을 같은 제한 시간에서 비교한다.

| 단계 | 역할 | 방법 |
|---|---|---|
| 배치 순서 (길이에 대한 알고리즘) | 어떤 순서와 회전으로 놓을지 | 정렬 규칙, 국소 탐색, 유전 알고리즘 (`algorithms/search/`) |
| 위치 선택 (고정) | 놓을 수 있는 위치 중 어디를 고를지 | Bottom-Left: x 최소, 같으면 y 최소 |
| 가능 위치 계산 (시간에 대한 알고리즘) | 어디에 놓을 수 있는지 | 삼각법, NFP, 래스터 (`algorithms/trig`, `nfp`, `raster`) |

| 배치 순서 방법 | 순서를 정하는 방식 |
|---|---|
| 정렬 규칙 | 면적, 바운딩 박스 길이, 높이, 넓이, 둘레가 큰 순과 면적이 작은 순의 6개 순서로 한 번씩 배치해 가장 짧은 것을 고른다 |
| 국소 탐색 | 맞바꾸기, 끼워 넣기, 회전 바꾸기로 이웃 순서를 만들어 길이가 같거나 짧으면 받아들인다. 정체하면 최선 순서를 흔들어 다시 시작한다 |
| 유전 알고리즘 | 순서 20개 집단을 토너먼트 선택, 순서 교차, 변이로 개선하고 가장 짧은 2개는 그대로 남긴다 |

| 가능 위치 계산 방법 | 가능 위치를 찾는 방식 | Bottom-Left 정밀도 |
|---|---|---|
| 삼각법 | x를 간격 Δ = 폭 ÷ rows로 훑고, 각 열에서 꼭짓점과 변이 닿는 높이로 겹침이 풀리는 가장 낮은 y를 구한다 (Bottom-Left-Fill) | Δ 간격의 열 위에서 정확, y는 연속 |
| NFP | 이미 놓인 부품마다 No-Fit Polygon을 만들어, 겹치지 않는 영역의 꼭짓점과 교점 중 가장 왼쪽 아래를 고른다 | 연속 공간에서 정확 |
| 래스터 | 원판과 부품을 Δ 격자 비트맵으로 바꿔 비트 연산으로 겹침을 판정한다 | Δ 격자 위에서 정확 |

- 제한 시간 T는 첫 배치를 포함한 전체 계산 시간이다. 배치 도중 T를 넘기면 그 평가는 버린다.
- 삼각법과 래스터는 rows 200을 쓴다(실험 1). 비교 구조와 제한 시간 규칙은 [docs/SPEC.md](docs/SPEC.md) 5절.

## 웹

설치 없이 브라우저에서 바로 실행된다. 브라우저 안의 Python(Pyodide)이 이 저장소의 `nesting/`, `algorithms/` 코드를 그대로 돌리므로
두 화면 모두 PC와 결과가 같다.

| 주소 | 폴더 | 용도 |
|---|---|---|
| https://taaez.github.io/SheetNest/v3/ | `web_v3/` | **제한 시간 안 최소 길이.** 10초, 1분, 5분, 10분 동안 배치 순서를 바꿔 가며 가장 짧은 배치를 찾는다. 9개 조합 중 추천 조합을 계산 전에 보여 주고, 다른 조합과 비교할 수 있다 |
| https://taaez.github.io/SheetNest/v2/ | `web_v2/` | **실무용.** 계산 전에 예상 시간과 추천 방법을 보여 주고, 결과는 가장 짧은 원판 길이와 그 방법을 먼저 보여 준다 |
| https://taaez.github.io/SheetNest/ | `web/` | 알고리즘 비교용. 세 방법의 길이, 시간, 계산량을 나란히 본다 |

- 실무용 화면은 제한 시간(없음, 1초, 10초, 1분, 10분)을 고르면 그 안에 끝날 방법 중 길이가 가장 짧을 방법을 추천한다.
  추천과 실제 결과가 다르면 그대로 알려 준다. 자세한 내용은 [web_v2/README.md](web_v2/README.md).
- v3는 실험 4와 같은 탐색 코드(`algorithms/search/`)를 브라우저에서 돌린다. 추천은 조각이 300개 이상이면 국소 탐색 + 래스터,
  아니고 평균 꼭짓점이 10개 이상이면 유전 알고리즘 + 래스터, 그 밖에는 유전 알고리즘 + NFP다. 자세한 내용은 [web_v3/README.md](web_v3/README.md).
- v2와 비교용 화면은 면적 큰 순으로 한 번 배치하며 가능 위치 계산 방법만 고른다.
- main에 합쳐질 때마다 GitHub Actions가 자동으로 다시 배포한다.
- 로컬에서 확인하려면 `python tools/build_web.py --serve`를 실행하고 http://localhost:8000/v3/, http://localhost:8000/v2/, http://localhost:8000/ 을 연다.

## 진행 상황

| 항목 | 상태 |
|---|---|
| 공통 형식, 검증기, 공통 실행 틀 | 완료 |
| 가능 위치 계산 3종 (삼각법, NFP, 래스터) | 완료 (선정 7개 모두 제약 만족) |
| 배치 순서 3종 (정렬 규칙, 국소 탐색, 유전 알고리즘) | 완료 |
| 실험 0~3 (면적 큰 순 한 번 배치), 무작위 순서 실험 | 측정 완료 |
| 실험 4 (9개 조합), 실험 2 확장 (복제 입력에서 9개 조합) | 서버에서 측정 중 |
| 웹 비교용 화면, 실무용 화면(v2) | 배포 중 |
| 웹 v3 (제한 시간 안 순서 탐색) | 추가 |
| 설계 보고서, 발표 자료 | 진행 중 |

## 실험

실험 규칙과 추천 기준은 [experiments/README.md](experiments/README.md)에 있다.

| 실험 | 확인할 것 | 실행 |
|---|---|---|
| 0. 병목 확인 | 입력, 순서(A), 위치 계산(B), 결과 생성(C), 검증의 단계별 시간 | 실험 2와 함께 기록 |
| 1. 격자 간격 | rows 100, 200, 400에 따른 삼각법과 래스터의 품질, 시간, Bottom-Left 차이 | `python tools/exp1_rows.py` |
| 2. 복제 | 수량을 1~16배로 늘릴 때 배치 한 번의 시간 증가율 k와 순위 역전 | `python tools/exp2_scaling.py` |
| 3. 실제 인스턴스 전체 | 23개 인스턴스, 10분 제한, 제한 시간 T별 추천 표, 모양 특징과 시간의 관계 | `python tools/exp3_instances.py` |
| 무작위 순서 | 순서 300개와 같은 순서 21개로 배치 순서와 가능 위치 계산이 사용 길이에 주는 영향 비교 | 스크립트는 저장소에 추가 예정 |
| 4. 9개 조합 | 순서 3종 × 가능 위치 3종의 제한 시간 T(1분, 5분, 10분) 안 최소 길이 | `python tools/exp4_search.py --jobs 2` |
| 2 확장. 복제 입력 | shirts ×4, ×16에서 9개 조합의 제한 시간 안 길이 (×1은 실험 4의 shirts) | `python tools/exp4_search.py --instances shirts --mult 4 16 --jobs 2 -o results/exp4_mult_search.csv` |

실험 4와 복제 입력의 결과는 `python tools/exp4_analyze.py results/exp4_search.csv`(또는 `results/exp4_mult_search.csv`)로
시점별 표, 요인별 효과, 순위, 수렴 그래프를 만든다.

결과는 `results/`에 CSV로 저장된다. `results/`는 git에 올리지 않으므로 결과 파일은 단톡방으로 공유한다.
시간은 컴퓨터마다 다르니 비교할 때는 측정한 컴퓨터를 함께 적는다.

## 폴더 구조

```
nesting/
  geometry.py        기본 기하 연산: 면적, 회전, 선분 교차, 점-다각형 판정, 정규화
  collision.py       다각형 겹침 판정 (삼각법과 검증기가 사용) + 계산량 집계
  sequence.py        고정 배치 순서: 면적 큰 순 + 들어가는 첫 회전
  runner.py          공통 실행 틀: Placer(place()만 구현) + run(순서 고정, 시간 측정, 결과 생성)
  constraints.py     제약 검사: 세 방법이 지켜야 하는 공통 규칙
  validate.py        해 검증기
  model.py           Instance / Solution 형식, 저장·불러오기, 형식 검사
  io/                변환기: sparrow JSON, ESICUP XML, DXF, SVG
algorithms/
  baseline/          바운딩 박스 줄 쌓기 (검증·화면 개발용, 비교 대상 아님)
  search/            배치 순서 탐색: 정렬 규칙, 국소 탐색, 유전 알고리즘 (실험 4)
  trig/              1. 삼각법 (Bottom-Left-Fill)
  nfp/               2. NFP
  raster/            3. 래스터
experiments/         실험 규칙(README.md), selected.txt(실험 인스턴스 7개), 부품 그림
web/                 웹 비교용 화면 (브라우저 단독, Pyodide)
web_v2/              웹 실무용 화면, timing.js(실험 3으로 만든 예상 시간표)
tools/
  run.py             알고리즘 실행 + 검증 + 저장
  report.py          선정 7개 실행 → 제약 검사, 수치표, 배치 그림 HTML + CSV (results/)
  exp1_rows.py       실험 1 격자 간격
  exp2_scaling.py    실험 2 복제 (실험 0 단계별 시간 포함)
  exp3_instances.py  실험 3 실제 인스턴스 전체
  exp4_search.py     실험 4 배치 순서 탐색 9개 조합
  exp4_analyze.py    실험 4 결과 표, 요인별 분석, 수렴 그래프
  search.py          배치 순서 탐색 실행 + 검증
  raster_experiment.py  래스터 격자 해상도 비교 (래스터 담당의 초기 실험)
  validate.py        solution 검증
  convert.py         파일 1개 → 공통 instance JSON
  build_datasets.py  sparrow·ESICUP 저장소 일괄 변환 + 교차 검증
  preview.py         instance/solution을 SVG로 그려 확인
  build_web.py       웹 배포용 site/ 생성 (--serve로 로컬 확인)
data/instances/      변환된 벤치마크 59개 + index.csv(요약표)
docs/SPEC.md         공통 입출력 형식·겹침 판정·검증 규칙·방법별 정밀도 (반드시 읽기)
docs/IMPLEMENT_GUIDE.md  알고리즘 구현 안내
CONTRIBUTING.md      환경 설정, 브랜치·커밋 규칙
```

## 시작하기

Python 3.11 기준. 자세한 내용은 [CONTRIBUTING.md](CONTRIBUTING.md).

```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python examples/make_examples.py
pytest
python tools/run.py raster experiments/selected.txt
```

## 자주 쓰는 명령

```bash
# 세 방법 실행과 검증 (선정 7개. gardeyn1에서 삼각법은 약 30초, NFP는 약 8분 걸린다)
python tools/run.py trig experiments/selected.txt
python tools/report.py raster         # 7개 인스턴스 수치표와 배치 그림

# 배치 순서 탐색 (방법 rules, ls, ga / 가능 위치 trig, nfp, raster / 제한 시간은 초기해 포함)
python tools/search.py ls raster experiments/selected.txt --time 60
python tools/search.py ga nfp data/instances/sparrow/jakobs1.json --time 60 --seed 1

# 도면 변환
python tools/convert.py examples/sample_parts.dxf --sheet-layer SHEET -o out.json
python tools/convert.py examples/sample_parts.svg --unit mm -o out.json
python tools/convert.py my_parts.dxf --width 1220 --rotations 0,180 -o my_parts.json

# 변환 결과 눈으로 확인
python tools/preview.py data/instances/esicup/shirts.json -o shirts.svg

# 벤치마크 다시 만들기 (원본 저장소가 필요할 때만)
git clone --depth 1 https://github.com/JeroenGar/sparrow ../sparrow
git clone --depth 1 https://github.com/ESICUP/datasets ../esicup-datasets
python tools/build_datasets.py --sparrow ../sparrow --esicup ../esicup-datasets
```

## 알고리즘 작성 규칙

**가능 위치 계산 방법**은 `nesting.runner.Placer`를 상속한 클래스의 `place(item, rotation) -> (x, y)`를 구현한다.
사본 번호, 시간 측정, Solution 생성은 공통 실행 틀이 세 방법에 똑같이 처리한다.
처음 보는 사람은 [docs/IMPLEMENT_GUIDE.md](docs/IMPLEMENT_GUIDE.md)부터 읽는다.

1. 가능 위치 계산 부분은 `with self.feasible_timer():`로 감싼다 (stats의 `time_feasible_ms`가 됨)
2. 위치 선택은 Bottom-Left (x 최소, 같으면 y 최소)
3. `counters()`로 방법별 계산량(`REQUIRED_COUNTERS`)을 돌려준다
4. 결과를 바꾸지 않는 가속은 세 방법에 똑같이 적용하고, 배치가 그대로인지 테스트로 확인한다 (SPEC 5.2절)
5. `pytest` 통과, `python tools/report.py <방법>`으로 7개 인스턴스 모두 제약 만족 확인

**배치 순서 방법**은 `algorithms/search/`에 `method(inst, placer_cls, time_limit_s, *, seed=0, **params) -> SearchResult`
함수로 구현하고 `algorithms/search/__init__.py`의 `METHODS`에 등록한다.

1. 순서는 공통 평가기 `Evaluator`로 평가한다. 마감 확인, 같은 순서의 결과 저장, 최선 길이 기록을 평가기가 맡는다
2. 정렬 규칙 6개 중 가장 짧은 순서를 출발점으로 쓴다 (세 방법의 출발점이 같아야 비교가 공정하다)
3. 파라미터는 조합마다 바꾸지 않는다
4. `tests/test_search.py`처럼 정렬 규칙보다 나빠지지 않는지, 제한 시간을 지키는지, 같은 시드에서 결과가 같은지 확인한다 (SPEC 5.7절)

## 데이터

`data/instances/index.csv`에 인스턴스별 부품 종류 수, 총 부품 수, 오목 부품 종류 수, 폭, 면적 합,
길이 하한(면적 합 ÷ 폭)이 정리되어 있다. 실험용 7개는 `experiments/selected.txt`와 `experiments/README.md` 참고.

출처
- ESICUP datasets: https://github.com/ESICUP/datasets
- sparrow (Gardeyn et al., 2025): https://github.com/JeroenGar/sparrow — 실제 산업 인스턴스 `gardeyn0~9`
