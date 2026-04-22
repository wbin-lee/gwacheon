"""국토교통부 아파트 매매 실거래가 수집 (과천시).

공공데이터포털 '국토교통부_아파트매매 실거래자료' API를 호출해 월별 CSV로 저장.

사용 전 준비:
  1. https://www.data.go.kr 에서 위 API 활용 신청 (무료, 즉시 승인)
  2. 발급받은 '일반 인증키(Decoding)'를 환경변수로 설정:
       export DATA_GO_KR_KEY='발급키'
     (Encoding 키를 받았다면 URL에 이미 퍼센트인코딩된 상태이므로, 아래 urlencode 동작과
      충돌 가능. Decoding 키 권장.)

사용:
  python scripts/fetch_molit_transactions.py 202603              # 단일 월
  python scripts/fetch_molit_transactions.py 202601 202604        # 월 범위

출력: data/raw/molit/gwacheon_apt_trade_YYYYMM.csv

참고: 엔드포인트·스펙은 공공데이터포털에서 가끔 바뀐다. 실패 시 해당 페이지의 '요청변수'
확인 후 BASE_URL/파라미터 조정.
"""
from __future__ import annotations

import csv
import os
import sys
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen
import xml.etree.ElementTree as ET

GWACHEON_LAWD_CD = "41290"  # 과천시 법정동코드 앞 5자리
BASE_URL = "http://apis.data.go.kr/1613000/RTMSDataSvcAptTrade/getRTMSDataSvcAptTrade"
OUT_DIR = Path(__file__).resolve().parent.parent / "data" / "raw" / "molit"


def fetch_month(service_key: str, ym: str, lawd_cd: str = GWACHEON_LAWD_CD) -> list[dict]:
    rows: list[dict] = []
    page = 1
    while True:
        params = {
            "serviceKey": service_key,
            "LAWD_CD": lawd_cd,
            "DEAL_YMD": ym,
            "pageNo": page,
            "numOfRows": 1000,
        }
        url = f"{BASE_URL}?{urlencode(params)}"
        with urlopen(url, timeout=30) as resp:
            xml_bytes = resp.read()
        root = ET.fromstring(xml_bytes)

        result_code = root.findtext(".//resultCode")
        if result_code not in (None, "00", "000"):
            msg = root.findtext(".//resultMsg") or ""
            raise RuntimeError(f"API error (resultCode={result_code}): {msg}")

        items = root.findall(".//item")
        if not items:
            break
        for it in items:
            rows.append({child.tag: (child.text or "").strip() for child in it})
        if len(items) < 1000:
            break
        page += 1
    return rows


def save_csv(rows: list[dict], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        path.write_text("", encoding="utf-8")
        return
    keys = sorted({k for r in rows for k in r.keys()})
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        w.writerows(rows)


def ym_range(start: str, end: str) -> list[str]:
    sy, sm = int(start[:4]), int(start[4:6])
    ey, em = int(end[:4]), int(end[4:6])
    out = []
    while (sy, sm) <= (ey, em):
        out.append(f"{sy:04d}{sm:02d}")
        sm += 1
        if sm > 12:
            sm = 1
            sy += 1
    return out


def main(argv: list[str]) -> int:
    service_key = os.environ.get("DATA_GO_KR_KEY")
    if not service_key:
        print("DATA_GO_KR_KEY 환경변수에 공공데이터포털 API 키를 설정하세요.", file=sys.stderr)
        return 1

    if len(argv) == 1:
        months = [argv[0]]
    elif len(argv) == 2:
        months = ym_range(argv[0], argv[1])
    else:
        print("usage: fetch_molit_transactions.py <YYYYMM> [<YYYYMM_END>]", file=sys.stderr)
        return 2

    for ym in months:
        print(f"fetching {ym}...", end=" ", flush=True)
        rows = fetch_month(service_key, ym)
        out = OUT_DIR / f"gwacheon_apt_trade_{ym}.csv"
        save_csv(rows, out)
        print(f"{len(rows)} rows → {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
