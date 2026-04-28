# Repository Guidelines

## Project Structure & Module Organization

This repository is a Python analysis workspace for Gwacheon redevelopment subscription strategy.

- `analysis/`: core simulation and strategy modules (`gajeom.py`, `chance.py`, `demand.py`, `strategy.py`, `monte_carlo.py`).
- `scripts/`: one-off data utilities, including MOLIT transaction fetching and ApplyHome PDF parsing.
- `complexes/`: Markdown notes and source references for target complexes and competition benchmarks.
- `data/raw/`: downloaded source files such as ApplyHome PDFs and generated MOLIT CSVs.
- `data/processed/`: extracted text and summaries derived from raw data.
- `README.md`: user-facing workflow and model assumptions.

Do not commit generated caches such as `analysis/__pycache__/`. Keep raw source documents separate from processed outputs.

## Build, Test, and Development Commands

Create a local environment and install dependencies:

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

Run key analysis entry points:

```bash
python3 analysis/gajeom.py          # profile, score, and eligibility checks
python3 analysis/demand.py          # price-to-competition estimates
python3 analysis/strategy.py        # combined special/general supply rankings
python3 analysis/monte_carlo.py     # uncertainty distribution, default 10,000 samples
```

Parse a manually downloaded ApplyHome PDF:

```bash
.venv/bin/python scripts/parse_applyhome_pdf.py data/raw/applyhome/<name>_YYYYMMDD.pdf
```

Fetch MOLIT data only with `DATA_GO_KR_KEY` set:

```bash
python3 scripts/fetch_molit_transactions.py 202601 202604
```

## Coding Style & Naming Conventions

Use Python 3.10+ syntax, 4-space indentation, type hints for public dataclasses/functions, and descriptive constants in `UPPER_SNAKE_CASE`. Keep module-level assumptions documented near the constants they affect, especially policy dates and benchmark sources. Prefer `pathlib.Path` for filesystem work and standard-library APIs unless a dependency is already listed in `requirements.txt`.

## Testing Guidelines

There is no formal test suite yet. Before changing model logic, run the relevant module as a smoke test and compare output shape against the README examples. For new tests, use `pytest`, place files under `tests/`, and name them `test_<module>.py`. Focus tests on deterministic helpers such as probability calculations, interpolation, and parsing edge cases.

## Commit & Pull Request Guidelines

Git history currently only shows `init`, so use concise imperative commit messages such as `add monte carlo sensitivity check` or `update applyhome parser hints`. Pull requests should explain the model or data change, list commands run, identify affected assumptions, and include screenshots or output snippets when changing tables or reports.

## Security & Configuration Tips

Never commit API keys, personal financial details, or private profile data. `analysis/gajeom.py` contains hardcoded user assumptions; anonymize or move sensitive values to environment variables before sharing the repository.
