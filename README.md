# SheetNest

모양이 제각각인 부품을 폭이 정해진 원판(원단, 판재) 위에 겹치지 않게 놓아, **제한 시간 안에 사용 길이를 가장 짧게 만드는** 프로젝트입니다.
배치 순서 3가지와 가능 위치 계산 3가지를 직접 구현하고, 둘을 결합한 **9개 조합**을 비교했습니다.

동국대학교 알고리즘 4조

### [웹에서 바로 실행하기](https://taaez.github.io/SheetNest/v3/)

설치 없이 브라우저에서 실행됩니다. 도면(JSON, DXF, SVG)을 올리면 알맞은 조합을 추천하고, 결과를 절단용 SVG와 DXF로 저장합니다.

![9개 조합을 1분 동안 비교한 웹 화면](docs/images/web.png)

## 비교한 방법

| 단계 | 방법 | 방식 |
|---|---|---|
| **배치 순서** | 정렬 규칙 | 면적, 둘레 등 6가지 기준으로 정렬해 가장 짧은 것을 고릅니다 |
| | 국소 탐색 | 순서를 조금씩 바꿔 길이가 같거나 짧으면 채택하고, 오래 나아지지 않으면 순서를 섞어 다시 시작합니다 |
| | 유전 알고리즘 | 순서 20개를 교차하고 변이시키며 개선합니다 |
| **가능 위치 계산** | 삼각법 | 일정한 간격의 열마다, 겹치지 않는 가장 낮은 위치를 직접 계산합니다 |
| | NFP | 두 부품이 겹치게 되는 영역(No-Fit Polygon)을 구해 정확한 위치를 찾습니다 |
| | 래스터 | 원판과 부품을 격자로 바꿔 비트 연산으로 겹침을 판정합니다 |

놓을 수 있는 위치 중에서는 항상 가장 왼쪽, 그중 가장 아래를 고릅니다(Bottom-Left).

## 결과

도면 7개에서 10분 동안 탐색한 결과입니다(실험 4). 값은 도면마다 가장 짧은 조합보다 평균 몇 % 긴지이며, 작을수록 좋습니다.

| | 삼각법 | NFP | 래스터 |
|---|---|---|---|
| **정렬 규칙** | 7.97% | 8.27%¹ | 11.45% |
| **국소 탐색** | 2.11% | 0.56%¹ | 2.35% |
| **유전 알고리즘** | 1.77% | **0.24%**¹ | 1.71% |

¹ 꼭짓점이 매우 많은 gardeyn1에서는 10분 안에 첫 배치를 끝내지 못해, 나머지 6개 도면의 평균입니다.

- 면적 큰 순으로 한 번 배치할 때보다 국소 탐색은 평균 9.8%, 유전 알고리즘은 10.2% 짧았습니다.
- 가장 좋은 조합은 도면에 따라 달랐습니다. 그래서 웹은 부품 수와 꼭짓점 수를 보고 조합을 추천합니다.

| 도면 (위에서부터 확인) | 추천 조합 |
|---|---|
| 부품 300개 이상 | 국소 탐색 + 래스터 |
| 평균 꼭짓점 10개 이상 | 유전 알고리즘 + 래스터 |
| 그 밖 | 유전 알고리즘 + NFP |

기준의 근거와 한계는 [web_v3/README.md](web_v3/README.md), 실험 방법과 결과 데이터는 [experiments/README.md](experiments/README.md)에 있습니다.

![shirts 도면을 유전 알고리즘과 NFP로 배치한 결과](docs/images/layout_shirts.png)

## 내 컴퓨터에서 실행하기

Python 3.11이 필요합니다.

```bash
git clone https://github.com/taaez/SheetNest.git
cd SheetNest
python3.11 -m venv .venv && source .venv/bin/activate   # Windows: py -3.11 -m venv .venv 후 .venv\Scripts\activate
pip install -r requirements.txt

# shirts 도면을 유전 알고리즘 + NFP로 60초 동안 배치
python tools/search.py ga nfp data/instances/sparrow/shirts.json --time 60

# 웹 화면을 내 컴퓨터에서 열기: http://localhost:8000/v3/
python tools/build_web.py --serve
```

배치 순서는 `rules`, `ls`, `ga`, 가능 위치 계산은 `trig`, `nfp`, `raster` 중에서 고릅니다.
테스트는 `python examples/make_examples.py`를 한 번 실행한 뒤 `pytest`로 돌립니다.

## 폴더 구조

| 폴더 | 내용 |
|---|---|
| `algorithms/` | 배치 순서(`search/`)와 가능 위치 계산(`trig/`, `nfp/`, `raster/`) |
| `nesting/` | 공통 모듈: 입출력 형식, 기하 연산, 실행 틀, 검증기, 도면 변환 |
| `web_v3/` | 웹 화면. 위 Python 코드를 브라우저에서 그대로 실행합니다(Pyodide) |
| `experiments/` | 실험 방법, 결과 데이터, 실험에 쓴 도면 |
| `tools/` | 실행, 실험, 도면 변환, 웹 빌드 스크립트 |
| `data/instances/` | 공개 벤치마크 도면 |
| `docs/SPEC.md` | 입출력 형식, 검증 규칙, 비교 규칙 |
| `tests/` | 자동 테스트 |

개발에 참여하는 방법은 [CONTRIBUTING.md](CONTRIBUTING.md)에 있습니다.

## 데이터 출처

- [ESICUP datasets](https://github.com/ESICUP/datasets)
- [sparrow](https://github.com/JeroenGar/sparrow) (Gardeyn 외, 2025): 실제 산업 도면 `gardeyn0~9` 포함
