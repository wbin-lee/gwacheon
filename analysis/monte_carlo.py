"""몬테카를로 시뮬레이션 — 추정 변수 불확실성을 확률 분포로 전파.

현재 모델의 주요 추정 변수와 그 불확실성을 prior 분포로 둔 뒤 수만 회 샘플링해서
당첨 확률의 실제 분포(p5 / p25 / p50 / p75 / p95)를 출력.

## 불확실성을 부여한 변수

| 변수                     | 분포                            | 의미 |
|---|---|---|
| 경쟁률 승수               | LogNormal(0, 0.4)               | 평형별 벤치마크 log-보간 ±50% 잡음 |
| 해당지역 자격자 비율      | Beta(6, 14) (특공에만)          | mean≈0.30 (아델스타 실측) — 일반공급 벤치마크는 이미 해당지역 기준 |
| 신혼 벤치마크 승수        | LogNormal(0, 0.3)               | ±35% (디에트르 1개 케이스 기반) |
| 신청자 중 무주택 비율     | Beta(8, 2)                      | mean 0.8, 5~95% ≈ [0.6, 0.95] |

## 사용

  python3 analysis/monte_carlo.py          # 기본 10,000 샘플
  python3 analysis/monte_carlo.py 100000   # 10만 샘플 (~15초)

시나리오는 strategy.build_scenarios() 결과를 그대로 사용 (신혼 특공 + 평형별 일반).
"""
from __future__ import annotations

import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from chance import CHUCHEOM_RATIO, NO_HOUSE_PRIORITY  # noqa: E402
from demand import (  # noqa: E402
    PriceScenario,
    SpecialPriceScenario,
    estimate_competition_ratio,
    estimate_special_ratio,
)

DEFAULT_N = 10_000


def _sample_params(rng: random.Random) -> dict:
    return {
        "comp_multiplier":     rng.lognormvariate(0.0, 0.4),
        "local_share":         rng.betavariate(6, 14),   # 특공 해당지역 축소용 (mean ≈ 0.30)
        "sinhon_multiplier":   rng.lognormvariate(0.0, 0.3),
        "nh_share":            rng.betavariate(8, 2),
    }


def _simulate_general(g: PriceScenario, params: dict) -> float:
    size = g.size_category
    comp = estimate_competition_ratio(size, g.discount_ratio) * params["comp_multiplier"]
    applicants = int(comp * g.general_supply)
    nh = int(applicants * params["nh_share"])
    oth = applicants - nh
    chucheom = int(g.general_supply * CHUCHEOM_RATIO["speculation"][size])
    first = int(chucheom * NO_HOUSE_PRIORITY)
    second = chucheom - first
    p1 = min(1.0, first / max(1, nh))
    pool2 = max(0, nh - first) + oth
    p2 = min(1.0, second / max(1, pool2))
    return p1 + (1 - p1) * p2


def _simulate_special(s: SpecialPriceScenario, params: dict) -> float:
    base = estimate_special_ratio(s.supply_type, s.discount_ratio)
    if s.supply_type == "sinhon":
        base = base * params["sinhon_multiplier"]
    total_applicants = int(base * s.total_slots)
    pool = max(1, total_applicants - int(0.70 * s.total_slots))
    if s.local_eligible:
        pool = max(1, int(pool * params["local_share"]))
    chucheom = int(s.total_slots * 0.30)
    return min(1.0, chucheom / pool)


def simulate_choice(choice, params: dict) -> float:
    p_sp = _simulate_special(choice.special, params) if choice.special else 0.0
    p_gen = _simulate_general(choice.general, params) if choice.general else 0.0
    return p_sp + (1 - p_sp) * p_gen


def run_mc(choice, n: int = DEFAULT_N, seed: int = 42) -> dict:
    rng = random.Random(seed)
    samples = [simulate_choice(choice, _sample_params(rng)) for _ in range(n)]
    samples.sort()
    return {
        "mean": sum(samples) / n,
        "p05":  samples[int(n * 0.05)],
        "p25":  samples[int(n * 0.25)],
        "p50":  samples[int(n * 0.50)],
        "p75":  samples[int(n * 0.75)],
        "p95":  samples[int(n * 0.95)],
    }


def _fmt_pct(x: float) -> str:
    return f"{x*100:5.1f}%"


if __name__ == "__main__":
    from strategy import build_scenarios  # noqa: E402
    n = int(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_N
    print(f"몬테카를로 시뮬레이션 ({n:,} 샘플/시나리오)")
    print("  변수 분포: 경쟁률 ±50% / 해당지역비율(특공) β(6,14)≈0.30 / 신혼벤치 ±35% / 무주택비율 β(8,2)")
    print("  (일반공급 벤치마크는 평형별 해당지역 기준이라 별도 축소 안 함)")
    print()

    choices = build_scenarios(use_sinhon=True)
    results = [(c.label, run_mc(c, n=n)) for c in choices]
    results.sort(key=lambda x: -x[1]["p50"])

    header = f"{'시나리오':<48} | {'p05':>6} | {'p25':>6} | {'p50':>6} | {'p75':>6} | {'p95':>6} | {'mean':>6}"
    print(header)
    print("-" * len(header))
    for label, r in results:
        print(
            f"{label:<48} | {_fmt_pct(r['p05'])} | {_fmt_pct(r['p25'])} | "
            f"{_fmt_pct(r['p50'])} | {_fmt_pct(r['p75'])} | {_fmt_pct(r['p95'])} | "
            f"{_fmt_pct(r['mean'])}"
        )
