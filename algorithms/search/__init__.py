"""배치 순서 탐색. 가능 위치 계산(삼각법, NFP, 래스터)과 Bottom-Left는 그대로 두고 순서만 바꾼다.

비교 구조 (실험 4)
    배치 순서         비교  정렬 규칙 / 국소 탐색 / 유전 알고리즘
    위치 선택 규칙     고정  Bottom-Left
    가능 위치 계산     비교  trig / nfp / raster

목표: 제한 시간 T(초기해 포함) 안에서 사용 길이를 최소로 한다. T를 넘긴 평가는 쓰지 않는다.
"""

from .common import SearchResult, decode
from .genetic import genetic
from .local_search import local_search
from .rules import rule_search

__all__ = ["SearchResult", "decode", "genetic", "local_search", "rule_search"]

METHODS = {"rules": rule_search, "ls": local_search, "ga": genetic}
