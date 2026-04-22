"""청약홈 입주자모집공고 PDF 파서 (뼈대).

청약홈(applyhome.co.kr)은 공식 API가 없고 크롤링 정책이 까다롭다. 운영 방식:

  1. 청약홈 또는 조합/시공사 홈페이지에서 '입주자모집공고' PDF를 수동 다운로드
  2. data/raw/applyhome/ 에 `<단지명>_<YYYYMMDD>.pdf` 형식으로 저장
  3. 본 스크립트로 텍스트 추출 + 핵심 섹션 힌트 발췌

사용:
  pip install -r requirements.txt
  python scripts/parse_applyhome_pdf.py data/raw/applyhome/<단지명>_YYYYMMDD.pdf

출력:
  data/processed/applyhome/<basename>.txt          (전문 텍스트)
  data/processed/applyhome/<basename>_summary.md   (섹션 힌트 추출)

공고 포맷은 단지마다 다르므로 추출 결과는 반드시 원본 PDF로 교차검증.
"""
from __future__ import annotations

import sys
from pathlib import Path

try:
    import pdfplumber
except ImportError:
    print("pdfplumber 필요: pip install -r requirements.txt", file=sys.stderr)
    sys.exit(1)

SECTION_HINTS: list[tuple[str, list[str]]] = [
    ("공급내역",       ["주택 공급내역", "주택공급내역", "공급규모", "공급대상"]),
    ("당첨자선정",     ["당첨자 선정방법", "당첨자선정방법", "추첨방법", "가점제 및 추첨제"]),
    ("특별공급",       ["특별공급", "특별 공급"]),
    ("일반공급",       ["일반공급", "일반 공급"]),
    ("일정",           ["청약접수", "입주자모집공고일", "당첨자 발표", "계약체결"]),
    ("분양가상한제",   ["분양가상한제", "분양가 상한제"]),
    ("실거주의무",     ["실거주의무", "거주의무"]),
    ("전매제한",       ["전매제한", "전매 제한"]),
]


def extract_text(pdf_path: Path) -> str:
    chunks: list[str] = []
    with pdfplumber.open(pdf_path) as pdf:
        for i, page in enumerate(pdf.pages, 1):
            t = page.extract_text() or ""
            chunks.append(f"--- page {i} ---\n{t}")
    return "\n".join(chunks)


def locate_sections(text: str) -> dict[str, list[str]]:
    """섹션 힌트 단어 주변 컨텍스트 발췌 (앞 2줄 + 뒤 8줄)."""
    lines = text.splitlines()
    result: dict[str, list[str]] = {k: [] for k, _ in SECTION_HINTS}
    for i, line in enumerate(lines):
        for key, hints in SECTION_HINTS:
            if any(h in line for h in hints):
                start = max(0, i - 2)
                end = min(len(lines), i + 9)
                result[key].append("\n".join(lines[start:end]))
                break
    return result


def main(argv: list[str]) -> int:
    if not argv:
        print("usage: parse_applyhome_pdf.py <pdf_path>", file=sys.stderr)
        return 2
    src = Path(argv[0])
    if not src.exists():
        print(f"not found: {src}", file=sys.stderr)
        return 1

    out_dir = Path(__file__).resolve().parent.parent / "data" / "processed" / "applyhome"
    out_dir.mkdir(parents=True, exist_ok=True)

    text = extract_text(src)
    text_path = out_dir / (src.stem + ".txt")
    text_path.write_text(text, encoding="utf-8")

    sections = locate_sections(text)
    md: list[str] = [
        f"# {src.stem} — 공고 요약 (자동 추출)",
        "",
        "⚠️ 공고 포맷마다 달라 누락 가능. 원본 PDF 교차확인 필수.",
        "",
    ]
    for key, _ in SECTION_HINTS:
        md.append(f"## {key}")
        hits = sections.get(key) or []
        if not hits:
            md.append("_(검출 안됨)_")
            md.append("")
            continue
        for j, h in enumerate(hits, 1):
            md.extend([f"### 발견 {j}", "```", h, "```", ""])
    summary_path = out_dir / (src.stem + "_summary.md")
    summary_path.write_text("\n".join(md), encoding="utf-8")

    print(f"text    → {text_path}")
    print(f"summary → {summary_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
