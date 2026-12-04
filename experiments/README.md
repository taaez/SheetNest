# 실험

실험 번호는 설계 보고서 6.2절과 같습니다.

| 실험 | 확인한 것 | 결과 파일 |
|---|---|---|
| 1. 격자 간격 | rows 100, 200, 400에 따른 삼각법과 래스터의 활용률과 시간 | 보고서 표 13 |
| 2. 단계별 시간 | 배치 한 번의 시간 중 가능 위치 계산이 차지하는 비율 | 보고서 표 14 |
| 3. 무작위 순서 | 배치 순서와 가능 위치 계산이 사용 길이에 주는 영향 | `exp3_random.csv`, `exp3_methods.csv` |
| 4. 9개 조합 | 제한 시간 1분, 5분, 10분 안의 최소 길이 | `exp4_search.csv`, `exp4_trace.jsonl` |
| 5. 부품 수 증가 | 수량을 늘릴 때 배치 시간과 9개 조합의 순위 변화 | 한 번 배치는 보고서 표 20, 9개 조합은 `exp5_search.csv`, `exp5_trace.jsonl` |

결과 파일은 [results/](results/)에 있습니다. 실험 1, 2와 실험 5의 한 번 배치는 원본 파일이 저장소에 없고 보고서에 수치가 있습니다.

## 보고서의 표 다시 만들기

저장된 결과로 표를 만듭니다. 실험을 다시 돌리지 않아 몇 초면 끝납니다.

```bash
python tools/exp3_random_order.py --summary experiments/results                      # 실험 3: 화면에 출력
python tools/exp4_analyze.py experiments/results/exp4_search.csv -o results/exp4     # 실험 4: results/exp4_summary.md
python tools/exp4_analyze.py experiments/results/exp5_search.csv -o results/exp5     # 실험 5: results/exp5_summary.md
```

## 실험 다시 하기

새 결과는 저장소 맨 위의 `results/`에 저장되며 git에 올라가지 않습니다. 실험 4는 2코어 서버에서 약 10시간, 실험 5의 9개 조합은 약 4시간 30분이 걸립니다.

```bash
python tools/exp1_rows.py                                  # 실험 1
python tools/exp2_scaling.py                               # 실험 2, 실험 5의 한 번 배치
python tools/exp3_random_order.py                          # 실험 3
python tools/exp4_search.py --jobs 2                       # 실험 4
python tools/exp4_search.py --instances shirts --mult 1 4 16 --jobs 2 -o results/exp5_search.csv   # 실험 5의 9개 조합
```

## 측정 규칙

- **컴퓨터**: 시간을 비교하는 실험은 같은 종류의 클라우드 서버(Intel Xeon 2코어, CPython 3.13)에서 쟀습니다. 실험 3은 길이만 비교하므로 노트북에서 돌렸습니다.
  컴퓨터가 바뀌면 같은 제한 시간에 배치하는 횟수가 달라져 실험 4, 5의 길이도 바뀝니다. 측정 조건은 `results/*.meta.txt`에 있습니다.
- **한 번 배치(실험 1, 2, 5의 앞부분)**: 면적 큰 순으로 놓습니다. 길이는 항상 같으므로 1회 값이고, 시간은 10초 미만이면 5회 평균, 10초 이상이면 1회 값입니다.
- **무작위 순서(실험 3)**: 도면마다 무작위 순서 300개를 래스터로 배치하고, 면적 큰 순을 포함한 순서 21개를 세 방법으로 배치합니다(gardeyn1은 21개 비교에서 제외).
- **9개 조합(실험 4, 5)**: 국소 탐색과 유전 알고리즘은 시드 0, 1, 2로 세 번, 정렬 규칙은 한 번 실행합니다. 한 번에 10분을 주고 1분, 5분, 10분 시점의 최선 길이를 기록합니다.
- **최선 대비**: 그 도면, 그 시점의 9개 조합 중 가장 짧은 평균 길이보다 몇 % 긴지를 뜻합니다.
- **시간 초과**: 첫 배치도 끝내지 못한 실행입니다. 길이 평균에서는 빼고 순위에서는 꼴찌로 둡니다.

제한 시간과 공정성 규칙은 [docs/SPEC.md](../docs/SPEC.md) 5.7절, 웹의 추천 규칙과 근거는 [web_v3/README.md](../web_v3/README.md)에 있습니다.

## 실험에 쓴 도면 (selected.txt, 7개)

부품 모양 그림: [INSTANCES.md](INSTANCES.md)

모두 sparrow 저장소 버전을 씁니다. sparrow 논문과 같은 원판 폭으로 비교하기 위해서입니다(일부는 원본보다 폭이 0.01% 큽니다).

| 도면 | 출처 | 부품 종류 / 총 개수 | 오목 종류 | 최대 꼭짓점 | 회전 | 고른 이유 |
|---|---|---|---|---|---|---|
| fu | 인공 생성 | 12 / 12 | 0 | 4 | 0/90/180/270 | 볼록한 부품만 있음 |
| jakobs1 | 인공 생성 | 25 / 25 | 10 | 12 | 0/90/180/270 | 오목한 부품 |
| shapes0 | 인공 생성 | 4 / 43 | 3 | 12 | 0 | 회전 없이 순서와 위치의 효과만 |
| shirts | 의류 산업 | 8 / 99 | 4 | 10 | 0/180 | 부품 수가 가장 많음 |
| trousers | 의류 산업 | 17 / 64 | 2 | 11 | 0/180 | 길쭉한 부품 |
| swim | 의류 산업 | 10 / 48 | 9 | 36 | 0/180 | 복잡한 곡선형 부품 |
| gardeyn1 | 실제 산업 도면 | 10 / 50 | 9 | 152 | 0/90/180/270 | 꼭짓점이 매우 많음 |
