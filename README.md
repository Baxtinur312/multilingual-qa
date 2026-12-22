# Trilingual Banking App QA & Localization Framework (`multilingual-qa`)

An automated **Python** & **pytest** quality-assurance and localization verification framework for a trilingual (**Uzbek Latin `uz`**, **Russian Cyrillic `ru`**, and **English `en`**) Korea–Uzbekistan fintech remittance application (*SilkRoad Pay*).

---

## Why This Matters in Fintech

Cross-border banking and remittance platforms operating between Korea and Central Asia ship localized interfaces in **Uzbek**, **Russian**, and **English** across currencies with different precision rules (**KRW** and **UZS** have 0 decimal places; **USD** has 2). Subtle localization bugs in financial apps are not just cosmetic:

- A broken `{recipient}` placeholder corrupts transaction receipts.
- Stray Cyrillic words leaked into Uzbek Latin erode user trust.
- Naive binary pluralization (`n == 1 ? one : many`) breaks East Slavic Russian grammar on `2, 3, 4, 21, 22, ...` (`2 переводов` instead of `2 перевода`), whereas Uzbek numerals remain grammatically invariant (`2 ta oʻtkazma`).
- Unchecked Russian or Uzbek string expansion (**up to 1.75×–2.0× English length**) truncates mobile confirmation buttons.
- Locale-specific rounding or decimal-separator bugs introduce silent financial discrepancies.

This repository provides **both** a realistic `Decimal`-based trilingual banking simulator (`banking_app/`) and a **7-validator automated QA engine (`qa_framework/`)** verified via controlled **7-class fault injection** (mutation self-testing).

---

## Automated QA Validators & Fault-Detection Matrix

| # | Validator (`check_id`) | What It Verifies | Clean Build | Fault-Injected Build |
| :-: | :--- | :--- | :---: | :---: |
| 1 | `key_parity` | Non-plural key completeness + locale-specific CLDR plural key schemas (`en`: 2, `ru`: 3, `uz`: 1) | 0 errors | **1 caught** (`uz.receipt_converted`) |
| 2 | `placeholder_parity` | Exact `{var}` placeholder set match against English reference | 0 errors | **1 caught** (`ru.receipt_summary`: `{user}`) |
| 3 | `script_purity` | Unicode script check (catches Cyrillic leaked into Uzbek Latin / English or stray Latin in Russian) | 0 errors | **1 caught** (`uz.receipt_header`) |
| 4 | `ui_budget` | Mobile viewport character budgets + expansion ratios (`ru` avg 1.04×, `uz` avg 1.16×, max 2.00×) | 0 errors | **1 caught** (`ru.btn_confirm`: 41 > 22 chars) |
| 5 | `currency_format` | Locale grouping, decimal marks, and currency symbols across `KRW`, `USD`, `UZS` | 0 errors | **2 caught** (`ru.USD` truncation/separator) |
| 6 | `plural_rules` | CLDR cardinal plural boundaries (`0, 1, 2, 4, 5, 11, 14, 21, 22, 111`) | 0 errors | **4 caught** (`ru` `few`/`one` failures) |
| 7 | `functional_parity` | Identical `Decimal` fees, debits, FX conversions, and clean rendered receipts across `en`/`ru`/`uz` | 0 errors | **2 caught** (`uz` fee drift + `ru` format error) |

![Trilingual QA Metrics and Defect Detection](docs/figures/qa_metrics.png)

Open [`reports/qa_audit_report.html`](reports/qa_audit_report.html) in a browser to inspect the full side-by-side `EN | RU | UZ` catalog table, mobile character budgets, and regression findings.

---

## Locale Formatting & Pluralization Examples

| Feature | English (`en`) | Russian (`ru`) | Uzbek Latin (`uz`) |
| :--- | :--- | :--- | :--- |
| USD (`1250.50`) | `$1,250.50` | `1 250,50 $` | `$1 250,50` |
| KRW (`150000`) | `₩150,000` | `150 000 ₩` | `150 000 ₩` |
| UZS (`1250000`) | `1,250,000 UZS` | `1 250 000 сум` | `1 250 000 soʻm` |
| Plural `n = 1` | `1 transfer` | `1 перевод` | `1 ta oʻtkazma` |
| Plural `n = 2` | `2 transfers` | `2 перевода` | `2 ta oʻtkazma` |
| Plural `n = 11` | `11 transfers` | `11 переводов` | `11 ta oʻtkazma` |
| Plural `n = 21` | `21 transfers` | `21 перевод` | `21 ta oʻtkazma` |

---

## Quick Start

### Prerequisites
- Python 3.10+
- `pytest` (core framework uses only Python standard library; optional `matplotlib` + `numpy` to regenerate `docs/figures/qa_metrics.png`)

### Run Tests & QA CLI

```bash
# Run all 19 pytest tests (cross-locale remittance parity + 7/7 fault-injection checks)
pytest -v

# Run CI QA gate on clean build (exits 0)
python3 -m qa_framework.reporter

# Run CI QA gate on fault-injected regression build (catches 12 defects across 7/7 classes, exits 1)
python3 -m qa_framework.reporter --inject-faults

# Regenerate HTML dashboard, JSON summary, and PNG chart
python3 -m qa_framework.reporter --generate-artifacts
```

---

## Project Structure

```text
multilingual-qa/
├── banking_app/
│   ├── locales/
│   │   ├── en.json                  # English UI & plural catalog (30 keys)
│   │   ├── ru.json                  # Russian Cyrillic catalog with 3-form Slavic plurals (32 keys)
│   │   ├── uz.json                  # Uzbek Latin catalog with proper oʻ/gʻ orthography (28 keys)
│   │   └── ui_budgets.json          # Per-key mobile UI character length budgets
│   ├── formatting.py                # Locale-aware KRW/USD/UZS Decimal formatter & CLDR plural engine
│   └── engine.py                    # Remittance domain engine + 7-class FaultProfile injector
├── qa_framework/
│   ├── validators.py                # 7 modular QA validators & run_full_audit()
│   └── reporter.py                  # CI CLI gate + HTML dashboard + JSON + matplotlib metrics chart
├── tests/
│   ├── test_banking_parity.py       # Parametrized en/ru/uz financial & error-path parity tests
│   └── test_localization_qa.py      # Clean-build gate + individual & combined fault-injection tests
├── reports/
│   ├── qa_audit_report.html         # Generated standalone visual QA audit report
│   └── qa_summary.json              # Machine-readable audit metrics
├── docs/figures/
│   └── qa_metrics.png               # UI budget utilization & fault-detection coverage plot
├── .github/workflows/ci.yml         # Automated pytest + clean/fault CLI gate verification
└── pyproject.toml
```

---

## Known Limitations & Future Work

- **Character-Count vs. Pixel-Width Budgets:** Mobile UI overflow is currently approximated using character counts; rendering inside a headless browser (Playwright) to measure real pixel bounding boxes across proportional fonts is a natural extension.
- **No Korean (`ko`) Locale Yet:** Adding Korean (`ko`) alongside `en`/`ru`/`uz`—including Hangul script validation and particle agreement (`은/는`, `이/가`)—would expand coverage for Korea-based banking apps.
- **In-Memory Ledger:** Transfers run against an in-memory `Decimal` engine rather than a persistent SQL database with concurrent transaction locking.
