"""특공 유형 선택 + 평형 선택 + 중복 신청 합산 기대 당첨 확률.

## 청약 중복 신청 규칙 (2024 기준)

- 한 단지에서 특별공급 1건 + 일반공급 1건 동시 신청 가능.
- 특공 낙첨 시 자동으로 일반공급 심사.
- 결합 확률: P(당첨) = P(특공) + (1 − P(특공)) × P(일반)

## 사용자 조건 (`gajeom.py` ME 자동 반영)

- 가점 28점: 가점 트랙 불가 → 일반공급은 추첨 슬롯만 의미
- 특공: 생애최초·신혼 둘 다 자격 (소득 초과로 **추첨 30% 풀만**)
- 신혼 자격 유지 2033-05-31까지
- 과천 2년 거주 → **해당지역 자격 O** (신청자 풀 15%로 축소 적용)
- 자산 3억(상한 3.37억 이하) → 신혼·생최 특공 자산 요건 충족

## 최적 선택 원칙

1. 특공 내: 신혼 123.6:1 ≪ 생애최초 362.2:1 → 신혼 고정
2. 평형 선택: `COMPLEX_CONFIG`의 평형별 일반공급 · 평형별 신혼 특공 슬롯으로 비교
3. 분양가가 시세 근접(할인율 낮음)할수록 경쟁률 급락 — 가장 큰 변수
"""
from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))

from chance import CHUCHEOM_RATIO  # noqa: E402
from demand import (  # noqa: E402
    PriceScenario,
    SpecialPriceScenario,
    estimate_special_ratio,
    full_scenario,
    project_special_demand,
)
from gajeom import ME  # noqa: E402

USER_LOCAL_ELIGIBLE = ME.is_haengji_eligible()
USER_ASSET_OK_SINHON = ME.asset_ok_sinhon()
USER_ASSET_OK_SAENG_CHOE = ME.asset_ok_saeng_choe()


@dataclass
class DualChoice:
    label: str
    special: Optional[SpecialPriceScenario]
    general: Optional[PriceScenario]
    scenario_probability: float = 1.0   # 해당 분양가 시나리오 실현 확률
    size_group: str = ""                # 같은 평형이지만 분양가 시나리오 분기 그룹 ("과천8·9 84")

    def expected(self, general_label: str = "base") -> dict:
        p_sp = 0.0
        sp_detail: dict = {}
        if self.special is not None:
            sp_detail = project_special_demand(self.special)
            p_sp = sp_detail["win_probability"]
        p_gen = 0.0
        gen_detail: dict = {}
        if self.general is not None:
            r = full_scenario(self.general)
            gen_detail = r["win"][general_label]
            p_gen = gen_detail["p_final_no_house"]
        return {
            "label": self.label,
            "p_special": p_sp,
            "p_general": p_gen,
            "p_combined": p_sp + (1 - p_sp) * p_gen,
            "special_detail": sp_detail,
            "general_detail": gen_detail,
        }


# --- 단지별 공급·가격 구성 (가정값 — 공고 확정 후 교체) -----------------------
# 특공 슬롯은 디에트르 비율(신혼 26%, 생최 23%)을 과천 재건축 평형 구성에 적용한 추정값.
# 평형별 특공 분배는 일반적 민간재건축 패턴: 84㎡에 집중, 59/115㎡는 소량.

COMPLEX_CONFIG: dict = {
    # 평형 단위 단순 시나리오 — 주택형(A/B/C/D) 분해는 공고 확정 전까지 유보.
    # 분양가·시세·일반공급 세대수는 조합원 배정 추정 기반. 공고 시 교체 필요.
    # 특공 배분: 디에트르 기준 (신혼 26% / 생최 23%) × 평형별 공급 비례.
    "과천8·9": {
        # 공식: 일반분양 631가구 / 평형 59(245) 74(206) 84(1322) 94(529) 99(255) 115+(181)
        # 분양가상한제 미적용. 2026 하반기 일반분양.
        #
        # 2026-04 갱신: 프레스티어자이 공고 PDF 실측 기반 특공·일반 비율 보정
        #   프레스티어자이 84 = 특공 42 / 일반 31 (특공:일반 = 58:42, 특공이 더 많음!)
        #   신혼 13/42 = 31%, 생최 9/42 = 21% (디에트르 26/23%와 약간 다름)
        #   이 비율을 과천8·9에 적용.
        #
        # 84 분양가 시나리오별 실현 확률 (조합 동향 기반 주관 추정):
        #   관리처분 17.2억: P=0.10  (조합이 시장가 반영 안 할 가능성 낮음)
        #   기본 22.0억:    P=0.55  (프레스티어자이 21.6억 수준 가장 현실적)
        #   고   25.0억:    P=0.35  (디에이치 프리미엄·2년 상승)
        "special": {
            "59":  {"sinhon": 19, "saeng_choe": 13},
            "74":  {"sinhon":  8, "saeng_choe":  5},
            "84":  {"sinhon": 50, "saeng_choe": 34},   # 프레스티어자이 비율 반영
            "94":  {"sinhon": 22, "saeng_choe": 15},
            "99":  {"sinhon": 10, "saeng_choe":  7},
            "115": {"sinhon":  8, "saeng_choe":  5},
        },
        "general": [
            {"label": "59㎡",      "size_key": "59",  "size": "under_60", "supply":  35, "sale": 13.0, "market": 18.0, "prob": 1.00, "group": "과천8·9 59"},
            {"label": "84㎡ 관리", "size_key": "84",  "size": "60_to_85", "supply": 118, "sale": 17.2, "market": 28.0, "prob": 0.10, "group": "과천8·9 84"},
            {"label": "84㎡ 기본", "size_key": "84",  "size": "60_to_85", "supply": 118, "sale": 22.0, "market": 28.0, "prob": 0.55, "group": "과천8·9 84"},
            {"label": "84㎡ 고",   "size_key": "84",  "size": "60_to_85", "supply": 118, "sale": 25.0, "market": 28.0, "prob": 0.35, "group": "과천8·9 84"},
            {"label": "94㎡",      "size_key": "94",  "size": "over_85",  "supply":  51, "sale": 23.0, "market": 32.0, "prob": 1.00, "group": "과천8·9 94"},
            {"label": "99㎡",      "size_key": "99",  "size": "over_85",  "supply":  24, "sale": 24.0, "market": 33.0, "prob": 1.00, "group": "과천8·9 99"},
            {"label": "115㎡",     "size_key": "115", "size": "over_85",  "supply":  25, "sale": 27.0, "market": 36.0, "prob": 1.00, "group": "과천8·9 115"},
        ],
    },
    "과천5": {
        # 계획 1,242 / 조합원 800. 일반+특공 ~400 추정.
        # 분양가 시나리오 확률: 저(13억)=30% / 고(16.5억)=70% — 과천8·9와 유사 가정
        "special": {
            "59":  {"sinhon": 8,  "saeng_choe": 5},
            "84":  {"sinhon": 30, "saeng_choe": 20},
            "115": {"sinhon": 10, "saeng_choe": 8},
        },
        "general": [
            {"label": "59㎡",    "size_key": "59",  "size": "under_60", "supply": 10, "sale":  9.5, "market": 16.0, "prob": 1.00, "group": "과천5 59"},
            {"label": "84㎡ 저", "size_key": "84",  "size": "60_to_85", "supply": 60, "sale": 13.0, "market": 22.0, "prob": 0.30, "group": "과천5 84"},
            {"label": "84㎡ 고", "size_key": "84",  "size": "60_to_85", "supply": 60, "sale": 16.5, "market": 22.0, "prob": 0.70, "group": "과천5 84"},
            {"label": "115㎡",   "size_key": "115", "size": "over_85",  "supply": 15, "sale": 18.0, "market": 28.0, "prob": 1.00, "group": "과천5 115"},
        ],
    },
    "과천10": {
        # 계획 미정, 기존 632. 일반+특공 ~200 추정. 분양가 동일 가정.
        "special": {
            "59":  {"sinhon": 5,  "saeng_choe": 3},
            "84":  {"sinhon": 20, "saeng_choe": 13},
            "115": {"sinhon": 8,  "saeng_choe": 5},
        },
        "general": [
            {"label": "59㎡",    "size_key": "59",  "size": "under_60", "supply":  5, "sale":  9.5, "market": 16.0, "prob": 1.00, "group": "과천10 59"},
            {"label": "84㎡ 저", "size_key": "84",  "size": "60_to_85", "supply": 40, "sale": 13.0, "market": 22.0, "prob": 0.30, "group": "과천10 84"},
            {"label": "84㎡ 고", "size_key": "84",  "size": "60_to_85", "supply": 40, "sale": 16.5, "market": 22.0, "prob": 0.70, "group": "과천10 84"},
            {"label": "115㎡",   "size_key": "115", "size": "over_85",  "supply": 10, "sale": 18.0, "market": 28.0, "prob": 1.00, "group": "과천10 115"},
        ],
    },
}


def build_scenarios(use_sinhon: bool = True) -> list[DualChoice]:
    """평형 단위 일반공급 + 평형 단위 신혼 특공 조합.

    주택형(A/B/C/D) 세분화는 공고 전에는 미적용.
    """
    if use_sinhon and not (USER_ASSET_OK_SINHON and ME.sinhon != "none"):
        use_sinhon = False

    out: list[DualChoice] = []
    for cname, cfg in COMPLEX_CONFIG.items():
        for g in cfg["general"]:
            sp_slots = cfg["special"].get(g["size_key"], {}).get("sinhon", 0)
            discount = (g["market"] - g["sale"]) / g["market"] if g["market"] > 0 else 0.0
            sp = None
            if use_sinhon and sp_slots > 0:
                sp = SpecialPriceScenario(
                    name=f"{cname} {g['size_key']}㎡ 신혼",
                    supply_type="sinhon",
                    total_slots=sp_slots,
                    discount_ratio=discount,
                    local_eligible=USER_LOCAL_ELIGIBLE,
                )
            gen = PriceScenario(
                name=f"{cname} {g['label']}",
                size_category=g["size"],
                general_supply=g["supply"],
                sale_price_eok=g["sale"],
                market_price_eok=g["market"],
                local_eligible=USER_LOCAL_ELIGIBLE,
            )
            sp_desc = f"신혼{sp_slots}" if sp else "특공X"
            out.append(DualChoice(
                label=f"[{cname}] {g['label']} ({g['sale']}억) + {sp_desc}",
                special=sp,
                general=gen,
                scenario_probability=g.get("prob", 1.0),
                size_group=g.get("group", f"{cname} {g['size_key']}"),
            ))
    return out


def weighted_expected_by_group(choices: list[DualChoice]) -> list[dict]:
    """같은 size_group(예: '과천8·9 84')의 분양가 시나리오를 P(실현) 가중 평균으로 통합."""
    from collections import defaultdict
    groups: dict[str, list[DualChoice]] = defaultdict(list)
    for c in choices:
        groups[c.size_group].append(c)
    out = []
    for group, members in groups.items():
        total_prob = sum(m.scenario_probability for m in members)
        if total_prob <= 0:
            continue
        weighted = 0.0
        detail = []
        for m in members:
            r = m.expected()
            w = m.scenario_probability / total_prob
            weighted += w * r["p_combined"]
            detail.append({
                "label": m.label,
                "prob": m.scenario_probability,
                "p_combined": r["p_combined"],
            })
        out.append({
            "group": group,
            "weighted_p": weighted,
            "total_scenario_prob": total_prob,
            "members": detail,
        })
    return sorted(out, key=lambda x: -x["weighted_p"])


def compare_special_types(slots_by_type: dict[str, int], discount_ratio: float = 0.40) -> list[dict]:
    """특공 유형간 당첨확률 비교 (기본 상한제 할인율 40% 전제)."""
    rows = []
    for t, slots in slots_by_type.items():
        s = SpecialPriceScenario(
            name=f"{t}",
            supply_type=t,  # type: ignore[arg-type]
            total_slots=slots,
            discount_ratio=discount_ratio,
            local_eligible=USER_LOCAL_ELIGIBLE,
        )
        r = project_special_demand(s)
        rows.append({
            "type": t,
            "slots": slots,
            "benchmark_ratio": r["benchmark_ratio"],
            "p": r["win_probability"],
        })
    return sorted(rows, key=lambda x: -x["p"])


def _fmt_pct(x: float) -> str:
    return f"{x * 100:.3f}%"


def _print_complex_table(cname: str) -> None:
    cfg = COMPLEX_CONFIG[cname]
    print(f"\n━━━ {cname} ━━━")
    print(
        f"{'평형':<10}| {'분양':>6} | {'시세':>5} | {'할인':>6} | "
        f"{'추첨비':>5} | {'경쟁률':>9} | {'신혼':>5} | {'P(일반)':>9} | {'P(합산)':>9}"
    )
    print("-" * 98)
    for g in cfg["general"]:
        gen = PriceScenario(
            f"{cname} {g['label']}", g["size"], g["supply"], g["sale"], g["market"],
            local_eligible=USER_LOCAL_ELIGIBLE,
        )
        r = full_scenario(gen)
        win_gen = r["win"]["base"]["p_final_no_house"]
        ratio = r["competition"]["base"]
        discount_pct = r["discount_ratio"] * 100
        sp_slots = cfg["special"].get(g["size_key"], {}).get("sinhon", 0)
        p_sp = 0.0
        if USER_ASSET_OK_SINHON and sp_slots > 0:
            sinhon = SpecialPriceScenario(
                f"{cname} 신혼", "sinhon", sp_slots,
                discount_ratio=r["discount_ratio"],
                local_eligible=USER_LOCAL_ELIGIBLE,
            )
            p_sp = project_special_demand(sinhon)["win_probability"]
        p_combined = p_sp + (1 - p_sp) * win_gen
        chucheom_pct = CHUCHEOM_RATIO["speculation"][g["size"]] * 100
        print(
            f"{g['label']:<10}| {g['sale']:>5.1f}억 | {g['market']:>4.0f}억 | {discount_pct:>5.1f}% | "
            f"{chucheom_pct:>4.0f}% | {ratio:>7.1f}:1 | "
            f"{sp_slots:>5} | {_fmt_pct(win_gen):>9} | {_fmt_pct(p_combined):>9}"
        )


def _print_top_ranked(choices: list[DualChoice], n: int = 8) -> None:
    ranked = sorted(
        (c.expected() for c in choices),
        key=lambda r: -r["p_combined"],
    )[:n]
    print(f"\n━━━ 합산 기대 확률 TOP {n} ━━━")
    for i, r in enumerate(ranked, 1):
        print(f"  {i}. {r['label']:<48} → {_fmt_pct(r['p_combined'])}")


def _print_special_comparison() -> None:
    print("\n━━━ 특공 유형 단순 비교 (동일 세대 100, 사용자 해당지역 반영) ━━━")
    for item in compare_special_types({"sinhon": 100, "saeng_choe": 100}):
        ok_mark = "✓" if item["type"] == "sinhon" else " "
        print(
            f"  {ok_mark} {item['type']:>12} (벤치마크 {item['benchmark_ratio']:>5.1f}:1) "
            f"→ {_fmt_pct(item['p'])}"
        )


def _print_weighted_groups(choices: list[DualChoice]) -> None:
    """평형 단위 분양가 가중 기대값 출력."""
    groups = weighted_expected_by_group(choices)
    print(f"\n━━━ 평형 단위 분양가 가중 기대 당첨확률 (분양가 시나리오 확률 가중) ━━━")
    for g in groups:
        if len(g["members"]) == 1:
            # 가격 시나리오 1개 — 가중 필요 없음
            continue
        print(f"\n  [{g['group']}] 가중 기대 = {_fmt_pct(g['weighted_p'])}")
        for m in sorted(g["members"], key=lambda x: -x["prob"]):
            print(
                f"     P(실현)={m['prob']*100:>4.0f}% × P(당첨)={_fmt_pct(m['p_combined']):>8} "
                f"|  {m['label']}"
            )
    # 가격 시나리오 1개짜리도 표시
    print(f"\n  [기타 평형 (단일 분양가 시나리오)]")
    for g in groups:
        if len(g["members"]) == 1:
            m = g["members"][0]
            print(f"     P(당첨)={_fmt_pct(m['p_combined']):>8}  |  {m['label']}")


if __name__ == "__main__":
    print("특공 유형 선택 + 평형 선택 + 중복 신청 기대 당첨 확률")
    print(f"  사용자 프로필 자동 반영 (gajeom.py ME):")
    print(f"    해당지역(과천 2년+) 자격:  {'O' if USER_LOCAL_ELIGIBLE else 'X'}")
    print(f"    신혼 특공 자산 요건:       {'O' if USER_ASSET_OK_SINHON else 'X'}")
    print(f"    생최 특공 자산 요건:       {'O' if USER_ASSET_OK_SAENG_CHOE else 'X'}")
    print(f"  모델: 평형별 수요 탄력(over_85=0.5), 해당지역 풀 축소(15%), 신혼 벤치마크 123.6:1")

    _print_special_comparison()

    choices = build_scenarios(use_sinhon=True)

    for cname in COMPLEX_CONFIG:
        _print_complex_table(cname)

    _print_top_ranked(choices, n=10)
    _print_weighted_groups(choices)
