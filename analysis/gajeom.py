"""청약 가점 계산 + 사용자 프로필 + 자격 판정.

## 가점제 (청약홈·국토교통부 고시, 2024년 기준)
- 무주택기간 32점 / 부양가족수 35점 / 청약통장 가입기간 17점 = 합계 84점

## 특별공급 자격 티어 (민영, 2024)
- priority      — 우선공급 50% (소득 130% 이하)
- general       — 일반공급 20% (소득 160% 이하)
- chucheom_only — 추첨 30% (민영만 소득 상한 없음. 자산은 별도 요건)
- none          — 자격 없음

## 자산 상한 (민영 특공 2024)
- 신혼 / 생애최초 공통: 부동산 자산 **3.37억 이하**

## 해당지역 우선공급 (투기과열지구 + 민간택지 재건축)
- **과천시 2년 이상 계속 거주자에게 100% 우선 배정**이 원칙 (공고별 확인 필수)
- 대규모택지(예: 디에트르 퍼스티지)는 30/20/50 배분으로 규정 다름 — 과천 재건축은 여기 해당 X

제도 변경 시 구간표·티어 정의를 갱신한다. CLAUDE.md의 '규정 인용 시 기준일 기록' 원칙 준수.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Literal

SpecialTier = Literal["priority", "general", "chucheom_only", "none"]

TIER_LABEL: dict[SpecialTier, str] = {
    "priority":      "우선공급 자격 (소득 130% 이하)",
    "general":       "일반공급 자격 (소득 160% 이하)",
    "chucheom_only": "추첨 30%만 자격 (소득 초과, 민영 한정)",
    "none":          "자격 없음",
}

ASSET_THRESHOLD_SINHON_PRIVATE = 3.37      # 민영 신혼 특공 자산 상한 (억원, 2024)
ASSET_THRESHOLD_SAENG_CHOE_PRIVATE = 3.37  # 민영 생애최초 특공 자산 상한 (유사 수준)
HAENGJI_RESIDENCE_YEARS = 2.0              # 투기과열지구 해당지역 자격 최소 거주기간


def score_no_house_years(years: float) -> int:
    if years < 0:
        raise ValueError("무주택기간은 음수가 될 수 없음")
    if years < 1:
        return 2
    if years >= 15:
        return 32
    return 2 + int(years) * 2


def score_dependents(n: int) -> int:
    if n < 0:
        raise ValueError("부양가족수는 음수가 될 수 없음")
    return min(5 + n * 5, 35)


def score_bankbook_years(years: float) -> int:
    if years < 0:
        raise ValueError("통장 가입기간은 음수가 될 수 없음")
    if years < 0.5:
        return 1
    if years < 1:
        return 2
    if years >= 15:
        return 17
    return 3 + (int(years) - 1)


@dataclass
class Profile:
    # 가점제
    no_house_years: float
    dependents: int
    bankbook_years: float
    # 특별공급 자격 티어
    saeng_choe: SpecialTier = "none"
    sinhon:     SpecialTier = "none"
    # 신혼 자격 유지 만료일 (혼인신고일 + 7년)
    sinhon_deadline: date | None = None
    # 거주 (해당지역 우선공급 판정용)
    resides_in_gwacheon: bool = False
    residence_years: float = 0.0
    # 자산 (특공 자격 판정용, 억원)
    assets_eok: float = 0.0

    @property
    def no_house_score(self) -> int:
        return score_no_house_years(self.no_house_years)

    @property
    def dependents_score(self) -> int:
        return score_dependents(self.dependents)

    @property
    def bankbook_score(self) -> int:
        return score_bankbook_years(self.bankbook_years)

    @property
    def total(self) -> int:
        return self.no_house_score + self.dependents_score + self.bankbook_score

    def is_sinhon_eligible_at(self, d: date) -> bool:
        if self.sinhon == "none":
            return False
        if self.sinhon_deadline is None:
            return True
        return d <= self.sinhon_deadline

    def is_haengji_eligible(self) -> bool:
        """투기과열지구 해당지역 우선공급 자격 (2년 이상 거주)."""
        return self.resides_in_gwacheon and self.residence_years >= HAENGJI_RESIDENCE_YEARS

    def asset_ok_sinhon(self) -> bool:
        return self.assets_eok <= ASSET_THRESHOLD_SINHON_PRIVATE

    def asset_ok_saeng_choe(self) -> bool:
        return self.assets_eok <= ASSET_THRESHOLD_SAENG_CHOE_PRIVATE


ME = Profile(
    no_house_years=4,
    dependents=1,
    bankbook_years=6,
    saeng_choe="chucheom_only",
    sinhon="chucheom_only",
    sinhon_deadline=date(2033, 5, 31),
    resides_in_gwacheon=True,
    residence_years=2.0,
    assets_eok=3.0,
)


if __name__ == "__main__":
    p = ME
    print("=== 가점제 ===")
    print(f"  무주택기간 {p.no_house_years}년  → {p.no_house_score}점 / 32")
    print(f"  부양가족 {p.dependents}명       → {p.dependents_score}점 / 35")
    print(f"  청약통장 {p.bankbook_years}년   → {p.bankbook_score}점 / 17")
    print(f"  합계                → {p.total}점 / 84")
    print()
    print("=== 특별공급 자격 ===")
    print(f"  생애최초: {TIER_LABEL[p.saeng_choe]}")
    print(f"  신혼부부: {TIER_LABEL[p.sinhon]} | 자격 유지 ~ {p.sinhon_deadline}")
    print()
    print("=== 해당지역 우선공급 ===")
    print(f"  과천 거주 {p.residence_years}년 (필요: 2년) → "
          f"{'O 해당지역 풀 진입' if p.is_haengji_eligible() else 'X 기타지역 풀'}")
    print()
    print("=== 자산 자격 ===")
    print(f"  부동산 자산 {p.assets_eok}억 (상한 {ASSET_THRESHOLD_SINHON_PRIVATE}억)")
    print(f"    신혼 특공 자산 요건: {'O' if p.asset_ok_sinhon() else 'X'}")
    print(f"    생최 특공 자산 요건: {'O' if p.asset_ok_saeng_choe() else 'X'}")
    print()
    checkpoints = [
        ("과천5 착공 예정",       date(2026, 11, 30)),
        ("과천5 일반분양 예정",   date(2027, 1, 31)),
        ("과천8·9 착공 예정",     date(2026, 12, 31)),
        ("과천10 착공 예정",      date(2027, 12, 31)),
        ("8·9 입주 예정",         date(2030, 4, 1)),
        ("5 입주 예정",           date(2030, 6, 30)),
    ]
    print("=== 분양 시점별 신혼 자격 유지 여부 ===")
    for label, d in checkpoints:
        ok = p.is_sinhon_eligible_at(d)
        print(f"  {label} ({d}): {'O' if ok else 'X'}")
