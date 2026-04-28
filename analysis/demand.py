"""분양가·시세 기반 예상 경쟁률 역산 + 평형별 당첨확률 시뮬레이션.

## 핵심 재설계 (2026-04-22)

**기존 문제**: BENCHMARKS가 단지 평균 경쟁률 단일값. SIZE_DEMAND_FACTOR(고정 비율)로 평형 보정.
  → 아델스타 84/59 비율 0.25 vs 원펜타스 84/59 비율 0.44. 할인율에 따라 평형간 경쟁 비율도 변함.
  → 같은 할인율에서도 평형별 3~5배 편차라 단일 팩터 부정확.

**새 구조**: `BENCHMARKS_BY_SIZE` — 평형군별로 독립된 log-보간 벤치마크.
  기준은 **해당지역 1순위 경쟁률** (사용자 해당지역 자격 O 전제).
  → chance.simulate에서 LOCAL_APPLICANT_SHARE 이중 축소 방지 (제거).

## 평형별 벤치마크 (해당지역 기준, **과천 전용**)

강남 프리미엄 단지(반포 원펜타스, 메이플자이)는 경쟁률이 과천 대비 ~20배 → 과천 모델에 혼용 금지.
과천 내 실측 데이터만 사용. 부족 구간은 추정 명시.

| 평형군 | 할인율 | 경쟁률 | 출처 |
|---|---|---|---|
| **under_60 (59㎡)** | 18% | 15:1 | 아델스타 59A/B/C 해당지역 평균 (2025) |
|  | 40% | 228:1 | 디에트르 59 단일 (2024) |
| **60_to_85 (74/84㎡)** | 18% | 3.7:1 | 아델스타 84D 해당지역 (2025) |
|  | 45% | 37:1 | **벨라르테 74A 해당지역 (2020) — 실측** |
| **over_85 (94/99/115+)** | 18% | 2:1 | 추정 — 아델스타 대형 미공급, 84D × 0.5 |
|  | 45% | 20:1 | **벨라르테 99 해당지역 평균 (2020)** (99A 추정·99B 13:1 평균) |

강남 참고값 (모델 미사용): 원펜타스 59B 1604:1 / 84A 699:1 / 107 ~500:1 추정 — 지역 프리미엄 분리 필요.

## 특별공급 (분양가 민감 벤치마크, 전체 기준)

디에트르(할인40%) 신혼 123.6:1·생최 362.2:1, 아델스타(할인18%) 신혼 17.7:1·생최 55.5:1.
전체 신청자 기준이라 해당지역 자격자는 `LOCAL_APPLICANT_SHARE` 축소 적용됨 (chance.simulate_special).

## 제외된 케이스

- 과천자이 2018 / 과천 푸르지오 써밋 2018: 2018 부동산 침체기 특수. 시기 요인 모델 없음 → 제외.
- 반포 메이플자이 2024: 59㎡ 단일 소형 수요 집중 특이치.
- 지식정보타운 S1/S4/S5 2020: 평형별 세부 경쟁률 공개 제한적, 블록 평균만.
"""
from __future__ import annotations

import sys
from dataclasses import dataclass
from math import exp, log
from pathlib import Path
from typing import Literal

sys.path.insert(0, str(Path(__file__).resolve().parent))

from chance import (  # noqa: E402
    LOCAL_APPLICANT_SHARE,
    Region,
    Scenario,
    SizeCategory,
    simulate,
)

# --- 일반공급 평형별 벤치마크 (해당지역 1순위 경쟁률) -------------------------

#
# 과천 실측 벤치마크 (평형 단위 해당지역 경쟁률).
# 각 점에 '주택형 factor'(subtype) 기록 — 실측 당시 특정 주택형(A/F/D 등) 편향 제거용.
# 보간 파이프라인: (1) subtype factor로 "평형 평균"으로 환산 → (2) PAV 단조화 → (3) log-보간.
#
# tuple: (할인율, 원본경쟁률, subtype, 출처_라벨)
BENCHMARKS_BY_SIZE: dict[SizeCategory, list[tuple[float, float, str, str]]] = {
    "under_60": [
        (0.10,   25.0, "A", "프레스티어자이 59A 해당지역 2024"),
        (0.18,   15.0, "",  "아델스타 59 평균 (A/B/C 평균) 2025"),
        (0.40,  228.0, "",  "디에트르 59 단일 2024"),
    ],
    "60_to_85": [
        (0.10,   26.0, "F", "프레스티어자이 84F 해당지역 2024"),
        (0.18,    3.7, "D", "아델스타 84D 해당지역 2025"),
        (0.45,   37.0, "A", "벨라르테 74A 해당지역 2020"),
    ],
    "over_85": [
        # 프레스티어자이 99A(50.5)는 공급 2세대 편향 극대치라 제외. 벨라르테 99만 사용.
        (0.45,   20.0, "", "벨라르테 99 해당지역 평균 2020"),
    ],
}

# 주택형 factor (평균 경쟁률 = 실측값 / factor). 실측 기반 역산:
#   아델스타 59A/B/C 실측 19.6/13.2/11.7 (평균 14.8) → A 1.32, B 0.89, C 0.79
#   아델스타 84D=3.7 vs 84 평균 추정 → D 0.35
#   벨라르테 99A≈27, 99B=13 (평균 20) → A 1.35, B 0.65
#   벨라르테 74A=37 vs 74 평균 추정 → A 1.30
# F는 평면·구조 열위형(대개 C~D 사이). 보수적으로 0.70 (C급).
SUBTYPE_FACTOR: dict[str, float] = {
    "":  1.00,
    "A": 1.30,
    "B": 0.85,
    "C": 0.70,
    "D": 0.35,
    "F": 0.70,
    "T": 0.60,
}

# 참고 — 과천 모델 제외:
#   반포 원펜타스 2024 (강남 프리미엄 19배 차)
#   과천자이·푸르지오써밋 2018 (침체기 특이치)
#   오르투스 S1 84A 전체 1169:1 (해당지역 환산 불확실성 큼)


UNCERTAINTY_BAND = 0.5  # ±50% 불확실성


@dataclass
class PriceScenario:
    name: str
    size_category: SizeCategory
    general_supply: int
    sale_price_eok: float
    market_price_eok: float
    local_eligible: bool = False

    @property
    def discount_ratio(self) -> float:
        if self.market_price_eok <= 0:
            return 0.0
        return (self.market_price_eok - self.sale_price_eok) / self.market_price_eok

    @property
    def margin_eok(self) -> float:
        return self.market_price_eok - self.sale_price_eok


def _log_interp(points: list[tuple[float, float]], x: float) -> float:
    if not points:
        return 1.0
    if len(points) == 1:
        return points[0][1]
    xs = [p[0] for p in points]
    ys = [log(p[1]) for p in points]
    if x <= xs[0]:
        return points[0][1]
    if x >= xs[-1]:
        return points[-1][1]
    for i in range(len(xs) - 1):
        if xs[i] <= x <= xs[i + 1]:
            t = (x - xs[i]) / (xs[i + 1] - xs[i])
            return exp(ys[i] + t * (ys[i + 1] - ys[i]))
    return points[-1][1]


def _monotonize(points: list[tuple[float, float]]) -> list[tuple[float, float]]:
    """PAV(Pool Adjacent Violators) — 단조 증가 보장. 위반 쌍은 평균화."""
    pts = sorted(points, key=lambda p: p[0])
    if len(pts) <= 1:
        return pts
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    while True:
        idx = -1
        for i in range(len(ys) - 1):
            if ys[i] > ys[i + 1]:
                idx = i
                break
        if idx < 0:
            break
        xs[idx] = (xs[idx] + xs[idx + 1]) / 2
        ys[idx] = (ys[idx] + ys[idx + 1]) / 2
        del xs[idx + 1]
        del ys[idx + 1]
    return list(zip(xs, ys))


def _prepared_benchmark(size_category: SizeCategory) -> list[tuple[float, float]]:
    """벤치마크 → (1) subtype factor 보정 → (2) PAV 단조화. 캐시 가능."""
    raw = BENCHMARKS_BY_SIZE[size_category]
    # subtype 편향 제거: 해당 주택형의 factor로 나눠 평형 평균 경쟁률로 환산
    corrected = [(d, c / SUBTYPE_FACTOR.get(s, 1.0)) for (d, c, s, _) in raw]
    return _monotonize(corrected)


def estimate_competition_ratio(size_category: SizeCategory, discount_ratio: float) -> float:
    """평형군별 해당지역 1순위 경쟁률.

    1. 벤치마크 점에 subtype factor로 보정 (84D → 84 평균 등)
    2. PAV 단조화 (할인율 증가에 따른 경쟁률 단조 증가 강제)
    3. log-보간
    """
    return _log_interp(_prepared_benchmark(size_category), discount_ratio)


def project_demand(p: PriceScenario) -> dict:
    """해당지역 자격자 기준 평형 단위 경쟁률·신청자 추정."""
    mid = estimate_competition_ratio(p.size_category, p.discount_ratio)
    low = mid * (1 - UNCERTAINTY_BAND)
    high = mid * (1 + UNCERTAINTY_BAND)
    competition = {"optimistic": low, "base": mid, "pessimistic": high}
    applicants = {k: int(v * p.general_supply) for k, v in competition.items()}
    return {
        "discount_ratio": p.discount_ratio,
        "margin_eok": p.margin_eok,
        "competition": competition,
        "applicants": applicants,
    }


def full_scenario(p: PriceScenario, region: Region = "speculation") -> dict:
    demand = project_demand(p)
    probs: dict[str, dict] = {}
    for label, applicants in demand["applicants"].items():
        s = Scenario(
            name=f"{p.name} ({label})",
            general_supply=p.general_supply,
            size=p.size_category,
            region=region,
            expected_applicants=applicants,
            local_eligible=p.local_eligible,
        )
        probs[label] = simulate(s)
    return {**demand, "win": probs}


# --- 특별공급 (전체 기준 벤치마크 — 해당지역 축소는 chance.simulate_special에서) ---

SpecialSupplyType = Literal["saeng_choe", "sinhon"]

SPECIAL_BENCHMARK_POINTS: dict[SpecialSupplyType, list[tuple[float, float]]] = {
    "sinhon":     [(0.18,  17.69), (0.40, 123.6)],
    "saeng_choe": [(0.18,  55.52), (0.40, 362.2)],
}


def estimate_special_ratio(supply_type: SpecialSupplyType, discount_ratio: float) -> float:
    return _log_interp(SPECIAL_BENCHMARK_POINTS[supply_type], discount_ratio)


@dataclass
class SpecialPriceScenario:
    name: str
    supply_type: SpecialSupplyType
    total_slots: int
    discount_ratio: float = 0.0
    competition_ratio: float | None = None
    local_eligible: bool = False

    @property
    def ratio(self) -> float:
        if self.competition_ratio is not None:
            return self.competition_ratio
        return estimate_special_ratio(self.supply_type, self.discount_ratio)


def project_special_demand(s: SpecialPriceScenario) -> dict:
    chucheom_slots = int(s.total_slots * 0.30)
    total_applicants = int(s.ratio * s.total_slots)
    chucheom_pool = max(1, total_applicants - int(0.70 * s.total_slots))
    effective_pool = int(chucheom_pool * LOCAL_APPLICANT_SHARE) if s.local_eligible else chucheom_pool
    effective_pool = max(1, effective_pool)
    p = min(1.0, chucheom_slots / effective_pool)
    return {
        "type": s.supply_type,
        "total_slots": s.total_slots,
        "chucheom_slots": chucheom_slots,
        "benchmark_ratio": s.ratio,
        "discount_ratio": s.discount_ratio,
        "total_applicants": total_applicants,
        "chucheom_pool": chucheom_pool,
        "effective_pool": effective_pool,
        "local_eligible": s.local_eligible,
        "win_probability": p,
    }


# --- 기본 시나리오 ---------------------------------------------------------

DEFAULT_PRICE_SCENARIOS: list[PriceScenario] = [
    PriceScenario("과천8·9 59㎡A",           "under_60",  20,  9.5,  16.0),
    PriceScenario("과천8·9 84㎡A",           "60_to_85", 120, 13.5,  22.0),
    PriceScenario("과천8·9 84㎡ (고분양 시)", "60_to_85", 120, 17.0,  22.0),
    PriceScenario("과천8·9 115㎡A",          "over_85",   30, 18.0,  28.0),
]

DEFAULT_SPECIAL_PRICE_SCENARIOS: list[SpecialPriceScenario] = [
    SpecialPriceScenario("과천8·9 생최 (총 60, 할인 40%)",  "saeng_choe", 60, discount_ratio=0.40),
    SpecialPriceScenario("과천8·9 신혼 (총 100, 할인 40%)", "sinhon",     100, discount_ratio=0.40),
]


def _fmt_pct(x: float) -> str:
    return f"{x * 100:.2f}%"


def _print_scenario(p: PriceScenario, region: Region = "speculation") -> None:
    r = full_scenario(p, region=region)
    print(f"\n=== {p.name} ===")
    print(
        f"일반공급 {p.general_supply} | 분양 {p.sale_price_eok}억 | 시세 {p.market_price_eok}억 "
        f"| 할인 {r['discount_ratio'] * 100:.1f}% | 안전마진 {r['margin_eok']:.1f}억"
    )
    comp = r["competition"]; win = r["win"]
    print(
        f"  해당지역 경쟁률  낙관 {comp['optimistic']:>7.1f}:1  "
        f"기본 {comp['base']:>7.1f}:1  비관 {comp['pessimistic']:>7.1f}:1"
    )
    print(
        f"  추첨 당첨확률   낙관 {_fmt_pct(win['optimistic']['p_final_no_house']):>7}  "
        f"기본 {_fmt_pct(win['base']['p_final_no_house']):>7}  "
        f"비관 {_fmt_pct(win['pessimistic']['p_final_no_house']):>7}"
    )


def _print_special(s: SpecialPriceScenario) -> None:
    r = project_special_demand(s)
    print(f"\n=== {s.name} ===")
    print(
        f"총 특공 {s.total_slots}세대 × 추첨 30% = {r['chucheom_slots']}세대 | "
        f"할인 {r['discount_ratio']*100:.0f}% → 전체 경쟁률 {r['benchmark_ratio']:.1f}:1"
    )
    print(f"추첨 당첨 확률(해당지역 축소 {LOCAL_APPLICANT_SHARE*100:.0f}% 적용): {_fmt_pct(r['win_probability'])}")


if __name__ == "__main__":
    print("분양가·평형 기반 당첨확률 (해당지역 벤치마크 기준)")
    print(f"  전제: 과천 투기과열, 무주택 80%, 평형별 BENCHMARKS_BY_SIZE 사용")
    print("\n━━━ 일반공급 추첨 ━━━")
    for p in DEFAULT_PRICE_SCENARIOS:
        _print_scenario(p)
    print("\n━━━ 특별공급 추첨 30% ━━━")
    for s in DEFAULT_SPECIAL_PRICE_SCENARIOS:
        _print_special(s)
