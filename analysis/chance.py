"""추첨제 당첨 확률 시뮬레이션.

사용자 가점 28점은 가점컷 돌파 불가 → 가점 트랙 제외. 이 모듈은 일반공급 중 추첨제 물량과
특별공급 내 추첨 요소만 모델링. 해당지역 우선공급(투기과열) 자격 축소 효과도 반영.

## 전제 규정 (주택공급에 관한 규칙 제28조, 2023-04-01 개정, 2026-04 기준)

규제 상태별 민영주택 일반공급 추첨제 비율:

| 전용면적 | 투기과열 | 조정대상 | 비규제(수도권) |
|---|---|---|---|
| ≤60㎡   | 60% | 60% | 60% |
| 60~85㎡ | 30% | 30% | 60% |
| >85㎡   | 20% | 50% | 100% |

추첨제 내 무주택자 우선 비율: **75%** (나머지 25%는 낙첨 무주택자 + 1주택자 추첨).

**과천은 2026-04 현재 투기과열+조정대상** → 기본값 `region="speculation"`.

## 해당지역 우선공급

투기과열 민간택지 재건축은 해당지역(과천시 2년+) 100% 우선 가정. `local_eligible=True` 시뮬 시
전체 신청자 풀을 **LOCAL_APPLICANT_SHARE** 로 축소. 기본 0.15(추정값, 공고별 조정).

⚠️ 청약 제도는 자주 개정됨. 단지 공고문의 '당첨자 선정방법' 표로 비율 재확인 후 시뮬레이션.
"""
from dataclasses import dataclass, replace
from typing import Literal, Iterator, Optional

Region = Literal["speculation", "adjustment", "none"]
SizeCategory = Literal["under_60", "60_to_85", "over_85"]

CHUCHEOM_RATIO: dict[Region, dict[SizeCategory, float]] = {
    "speculation": {"under_60": 0.60, "60_to_85": 0.30, "over_85": 0.20},
    "adjustment":  {"under_60": 0.60, "60_to_85": 0.30, "over_85": 0.50},
    "none":        {"under_60": 0.60, "60_to_85": 0.60, "over_85": 1.00},
}

NO_HOUSE_PRIORITY = 0.75

# 해당지역(과천시 2년 이상 거주) 신청자가 전체 신청자에서 차지하는 비율.
# 과천 재건축은 민간택지 재건축 + 투기과열지구 → **해당지역 100% 우선 배정** 가정.
# 이 경우 사용자(해당지역 자격자)는 해당지역 풀에서만 경쟁 → total × LOCAL_APPLICANT_SHARE.
#
# 실측 역산 (디에이치 아델스타 2025):
#   전체 평균 52.3:1, 해당지역 기준 59A 19.6:1 / 59B 13.2:1 (평균 ~16:1)
#   → LOCAL_SHARE ≈ 16 / 52.3 ≈ 0.30
# 공고별로 편차 있을 수 있음. 첫 과천 재건축 공고 시점에 재교정 권장.
LOCAL_APPLICANT_SHARE = 0.30


@dataclass
class Scenario:
    name: str
    general_supply: int
    size: SizeCategory
    region: Region = "speculation"
    expected_applicants: int = 0
    no_house_applicants_ratio: float = 0.80
    local_eligible: bool = False   # True면 해당지역 풀로 경쟁 (풀 축소 효과)

    @property
    def chucheom_ratio(self) -> float:
        return CHUCHEOM_RATIO[self.region][self.size]

    @property
    def chucheom_slots(self) -> int:
        return int(self.general_supply * self.chucheom_ratio)

    @property
    def first_round_slots(self) -> int:
        return int(self.chucheom_slots * NO_HOUSE_PRIORITY)

    @property
    def second_round_slots(self) -> int:
        return self.chucheom_slots - self.first_round_slots


def simulate(s: Scenario) -> dict:
    """무주택자 본인의 일반공급 추첨제 당첨 확률 계산.

    1차 — 무주택 신청자만 경쟁, 물량 first_round_slots
    2차 — (1차 낙첨 무주택) + (유주택 신청자) 경쟁, 물량 second_round_slots
    최종 = P(1차) + P(1차 낙첨) × P(2차)

    ※ 2026-04-22 이후: demand.BENCHMARKS_BY_SIZE가 이미 해당지역 기준 경쟁률이라
    expected_applicants가 이미 해당지역 신청자 수. 여기서 LOCAL_APPLICANT_SHARE 재축소 X.
    (특공은 여전히 전체 기준 벤치마크 → simulate_special에서 축소 유지)
    """
    total = s.expected_applicants  # 이미 해당지역 기준

    nh = int(total * s.no_house_applicants_ratio)
    oth = total - nh

    p1 = _p(s.first_round_slots, nh)
    nh_losers = max(0, nh - s.first_round_slots)
    pool2 = nh_losers + oth
    p2 = _p(s.second_round_slots, pool2)

    p_final = p1 + (1 - p1) * p2
    return {
        "chucheom_ratio": s.chucheom_ratio,
        "chucheom_slots": s.chucheom_slots,
        "slots_first": s.first_round_slots,
        "slots_second": s.second_round_slots,
        "applicants_effective": total,
        "applicants_no_house": nh,
        "local_eligible": s.local_eligible,
        "p_first": p1,
        "p_second_given_first_loss": p2,
        "p_final_no_house": p_final,
    }


def _p(slots: int, applicants: int) -> float:
    if applicants <= 0:
        return 0.0
    return min(1.0, slots / applicants)


def sweep(base: Scenario, applicants_list: list[int]) -> Iterator[tuple[int, dict]]:
    for n in applicants_list:
        yield n, simulate(replace(base, expected_applicants=n))


# --- 특별공급 (민영) --------------------------------------------------------

SpecialSupplyType = Literal["sinhon", "saeng_choe"]

SPECIAL_CHUCHEOM_RATIO: dict[SpecialSupplyType, float] = {
    "sinhon":     0.30,
    "saeng_choe": 0.30,
}


@dataclass
class SpecialScenario:
    name: str
    supply_type: SpecialSupplyType
    total_slots: int
    chucheom_ratio: Optional[float] = None
    expected_applicants: int = 0
    local_eligible: bool = False

    @property
    def ratio(self) -> float:
        return self.chucheom_ratio if self.chucheom_ratio is not None else SPECIAL_CHUCHEOM_RATIO[self.supply_type]

    @property
    def chucheom_slots(self) -> int:
        return int(self.total_slots * self.ratio)


def simulate_special(s: SpecialScenario) -> dict:
    slots = s.chucheom_slots
    applicants = s.expected_applicants
    if s.local_eligible:
        applicants = int(applicants * LOCAL_APPLICANT_SHARE)
    return {
        "type": s.supply_type,
        "total_slots": s.total_slots,
        "chucheom_slots": slots,
        "applicants_effective": applicants,
        "local_eligible": s.local_eligible,
        "p": _p(slots, applicants),
    }


# --- 기본 시나리오 (수치는 가정 — 공고 확정 후 교체) -------------------------

DEFAULT_SCENARIOS: list[Scenario] = [
    Scenario(name="과천5단지 60~85㎡ (일반 200 가정)",   general_supply=200, size="60_to_85", region="speculation"),
    Scenario(name="과천5단지 >85㎡ (일반 80 가정)",      general_supply=80,  size="over_85",  region="speculation"),
    Scenario(name="과천8·9단지 60~85㎡ (일반 400 가정)", general_supply=400, size="60_to_85", region="speculation"),
    Scenario(name="과천8·9단지 >85㎡ (일반 150 가정)",   general_supply=150, size="over_85",  region="speculation"),
    Scenario(name="과천10단지 60~85㎡ (일반 150 가정)",  general_supply=150, size="60_to_85", region="speculation"),
]

DEFAULT_SPECIAL: list[SpecialScenario] = [
    SpecialScenario(name="과천8·9단지 생애최초 추첨 (총 100 가정)", supply_type="saeng_choe", total_slots=100),
    SpecialScenario(name="과천8·9단지 신혼 추첨 (총 120 가정)",    supply_type="sinhon",     total_slots=120),
]

APPLICANT_SWEEP = [500, 1_000, 2_000, 5_000, 10_000, 20_000, 50_000, 100_000]


def _fmt_pct(x: float) -> str:
    return f"{x * 100:.2f}%"


def _print_sweep(base: Scenario, applicants_list: list[int]) -> None:
    print(f"\n=== {base.name} ===")
    print(
        f"일반공급 {base.general_supply}세대 | 평형 {base.size} | 규제 {base.region} "
        f"| 추첨 비율 {base.chucheom_ratio*100:.0f}% → 추첨 물량 {base.chucheom_slots}세대"
    )
    print(f"  1차(무주택 우선) {base.first_round_slots}세대 / 2차(혼합) {base.second_round_slots}세대")
    print(f"{'신청자':>10} | {'1차':>8} | {'2차|1차낙':>10} | {'최종':>8}")
    print("-" * 46)
    for n, r in sweep(base, applicants_list):
        print(
            f"{n:>10,} | {_fmt_pct(r['p_first']):>8} | "
            f"{_fmt_pct(r['p_second_given_first_loss']):>10} | "
            f"{_fmt_pct(r['p_final_no_house']):>8}"
        )


def _print_special(base: SpecialScenario, applicants_list: list[int]) -> None:
    print(f"\n=== {base.name} ===")
    print(f"총 {base.total_slots}세대 × 추첨 {base.ratio*100:.0f}% = {base.chucheom_slots}세대")
    print(f"{'자격신청자':>10} | {'당첨확률':>10}")
    print("-" * 26)
    for n in applicants_list:
        r = simulate_special(replace(base, expected_applicants=n))
        print(f"{n:>10,} | {_fmt_pct(r['p']):>10}")


if __name__ == "__main__":
    print("추첨제 당첨 확률 시뮬레이션 (가정값 — 공고 확정 후 교체)")
    print("  전제: 과천 투기과열+조정대상, 신청자 중 무주택자 80%, 해당지역 미적용")
    print(f"  (해당지역 자격 시 전체 신청자 풀이 {LOCAL_APPLICANT_SHARE*100:.0f}%로 축소)")
    print("\n━━━ 일반공급 추첨 ━━━")
    for s in DEFAULT_SCENARIOS:
        _print_sweep(s, APPLICANT_SWEEP)
    print("\n━━━ 특별공급 추첨 요소 (자격 충족 전제) ━━━")
    for s in DEFAULT_SPECIAL:
        _print_special(s, APPLICANT_SWEEP)
