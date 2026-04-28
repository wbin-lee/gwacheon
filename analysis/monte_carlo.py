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
    estimate_competition_ratio,
    estimate_special_ratio,
)

DEFAULT_N = 10_000


Params = tuple[float, float, float, float]
# (comp_multiplier, local_share, sinhon_multiplier, nh_share)


def sample_params(n: int = DEFAULT_N, seed: int = 42) -> list[Params]:
    """불확실성 변수 샘플링 (시나리오간 공정 비교를 위해 공통 난수 스트림 사용).

    기존 구현은 시나리오마다 같은 seed로 RNG를 재생성해 동일한 샘플을 반복 생성했는데,
    이는 성능상 낭비가 커서 한 번만 샘플링해 재사용한다.
    """
    rng = random.Random(seed)
    out: list[Params] = []
    for _ in range(n):
        out.append((
            rng.lognormvariate(0.0, 0.4),
            rng.betavariate(6, 14),        # 특공 해당지역 축소용 (mean ≈ 0.30)
            rng.lognormvariate(0.0, 0.3),
            rng.betavariate(8, 2),
        ))
    return out


def run_mc(choice, n: int = DEFAULT_N, seed: int = 42, params: list[Params] | None = None) -> dict:
    """단일 시나리오 몬테카를로 결과.

    `params`를 주면(권장) 시나리오 간 공통 샘플을 재사용해 성능과 비교 안정성을 얻는다.
    """
    if params is None:
        params = sample_params(n=n, seed=seed)
    n = len(params)

    # --- 시나리오별 상수는 루프 밖에서 미리 계산 (가장 큰 성능 이득) -------------
    g = choice.general
    if g is not None:
        g_supply = g.general_supply
        g_size = g.size_category
        g_base_ratio = estimate_competition_ratio(g_size, g.discount_ratio)
        g_chucheom = int(g_supply * CHUCHEOM_RATIO["speculation"][g_size])
        g_first = int(g_chucheom * NO_HOUSE_PRIORITY)
        g_second = g_chucheom - g_first
        has_general = True
    else:
        g_supply = 0
        g_base_ratio = 0.0
        g_first = 0
        g_second = 0
        has_general = False

    sp = choice.special
    if sp is not None:
        sp_total = sp.total_slots
        sp_type = sp.supply_type
        sp_base_ratio = estimate_special_ratio(sp_type, sp.discount_ratio)
        sp_local = sp.local_eligible
        sp_pool_cut = int(0.70 * sp_total)
        sp_chucheom = int(0.30 * sp_total)
        has_special = True
    else:
        sp_total = 0
        sp_type = "sinhon"
        sp_base_ratio = 0.0
        sp_local = False
        sp_pool_cut = 0
        sp_chucheom = 0
        has_special = False

    min_ = min
    max_ = max

    samples: list[float] = []
    append = samples.append
    for comp_multiplier, local_share, sinhon_multiplier, nh_share in params:
        p_sp = 0.0
        if has_special:
            base = sp_base_ratio * sinhon_multiplier if sp_type == "sinhon" else sp_base_ratio
            total_applicants = int(base * sp_total)
            pool = max_(1, total_applicants - sp_pool_cut)
            if sp_local:
                pool = max_(1, int(pool * local_share))
            p_sp = min_(1.0, sp_chucheom / pool)

        p_gen = 0.0
        if has_general:
            applicants = int((g_base_ratio * comp_multiplier) * g_supply)
            nh = int(applicants * nh_share)
            oth = applicants - nh
            p1 = min_(1.0, g_first / max_(1, nh))
            pool2 = max_(0, nh - g_first) + oth
            p2 = min_(1.0, g_second / max_(1, pool2))
            p_gen = p1 + (1 - p1) * p2

        append(p_sp + (1 - p_sp) * p_gen)

    samples.sort()
    return {
        "mean": sum(samples) / n,  # keep summation order identical to previous implementation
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
    sampled = sample_params(n=n, seed=42)
    results = [(c.label, run_mc(c, params=sampled)) for c in choices]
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
