"""Modular QA validators for trilingual (en / ru / uz) fintech applications."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from banking_app.engine import Account, BankingApp, FaultProfile
from banking_app.formatting import SUPPORTED_LOCALES

PLACEHOLDER_RE = re.compile(r"\{([a-zA-Z0-9_]+)\}")
LATIN_ALLOWED_IN_RU = {"SilkRoad", "Pay", "SMS", "OTP", "KYC", "KRW", "USD", "UZS"}
PLURAL_PREFIXES = ("plural_transfer_", "plural_attempt_")

EXPECTED_PLURAL_KEYS: dict[str, set[str]] = {
    "en": {
        "plural_transfer_one", "plural_transfer_other",
        "plural_attempt_one", "plural_attempt_other",
    },
    "ru": {
        "plural_transfer_one", "plural_transfer_few", "plural_transfer_many",
        "plural_attempt_one", "plural_attempt_few", "plural_attempt_many",
    },
    "uz": {
        "plural_transfer_other",
        "plural_attempt_other",
    },
}


@dataclass
class Finding:
    check_id: str
    severity: str  # "ERROR" | "WARN"
    locale: str
    key: str
    message: str


@dataclass
class AuditReport:
    build_label: str
    findings: list[Finding] = field(default_factory=list)
    metrics: dict[str, Any] = field(default_factory=dict)

    @property
    def passed(self) -> bool:
        return not any(f.severity == "ERROR" for f in self.findings)

    @property
    def error_count(self) -> int:
        return sum(1 for f in self.findings if f.severity == "ERROR")

    @property
    def warning_count(self) -> int:
        return sum(1 for f in self.findings if f.severity == "WARN")


def _extract_placeholders(text: str) -> set[str]:
    return set(PLACEHOLDER_RE.findall(text))


def _non_plural_keys(catalog: dict[str, str]) -> set[str]:
    return {k for k in catalog if not k.startswith(PLURAL_PREFIXES)}


def check_key_parity(app: BankingApp) -> list[Finding]:
    """Ensure every non-plural key exists in all locales and required CLDR plural keys exist."""
    findings: list[Finding] = []
    base_keys = _non_plural_keys(app.catalogs["en"])

    for loc in SUPPORTED_LOCALES:
        loc_keys = _non_plural_keys(app.catalogs[loc])
        for missing in sorted(base_keys - loc_keys):
            findings.append(Finding(
                check_id="key_parity",
                severity="ERROR",
                locale=loc,
                key=missing,
                message=f"Missing translation key '{missing}' in locale '{loc}'.",
            ))
        for extra in sorted(loc_keys - base_keys):
            findings.append(Finding(
                check_id="key_parity",
                severity="WARN",
                locale=loc,
                key=extra,
                message=f"Extra/orphan key '{extra}' in locale '{loc}' not present in 'en'.",
            ))

        for req_plural in sorted(EXPECTED_PLURAL_KEYS[loc]):
            if req_plural not in app.catalogs[loc]:
                findings.append(Finding(
                    check_id="key_parity",
                    severity="ERROR",
                    locale=loc,
                    key=req_plural,
                    message=f"Missing required CLDR plural key '{req_plural}' for '{loc}'.",
                ))
    return findings


def check_placeholders(app: BankingApp) -> list[Finding]:
    """Verify exact `{variable}` placeholder parity between English reference and every locale."""
    findings: list[Finding] = []
    en_cat = app.catalogs["en"]

    for loc in ("ru", "uz"):
        for key, en_val in en_cat.items():
            if key.startswith(PLURAL_PREFIXES):
                continue
            loc_val = app.catalogs[loc].get(key)
            if loc_val is None:
                continue
            en_vars = _extract_placeholders(en_val)
            loc_vars = _extract_placeholders(loc_val)
            if en_vars != loc_vars:
                findings.append(Finding(
                    check_id="placeholder_parity",
                    severity="ERROR",
                    locale=loc,
                    key=key,
                    message=(
                        f"Placeholder mismatch in '{loc}.{key}': "
                        f"expected {sorted(en_vars)}, got {sorted(loc_vars)}."
                    ),
                ))
    return findings


def _char_script(ch: str) -> str | None:
    if not ch.isalpha():
        return None
    name = unicodedata.name(ch, "")
    if "CYRILLIC" in name:
        return "CYRILLIC"
    if "LATIN" in name:
        return "LATIN"
    return "OTHER"


def check_script_purity(app: BankingApp) -> list[Finding]:
    """Detect stray Cyrillic in Uzbek Latin / English or unintended Latin in Russian."""
    findings: list[Finding] = []

    for loc in SUPPORTED_LOCALES:
        for key, raw_text in app.catalogs[loc].items():
            # Strip placeholders before checking script purity
            stripped = PLACEHOLDER_RE.sub("", raw_text)
            if loc in ("en", "uz"):
                bad = [ch for ch in stripped if _char_script(ch) == "CYRILLIC"]
                if bad:
                    findings.append(Finding(
                        check_id="script_purity",
                        severity="ERROR",
                        locale=loc,
                        key=key,
                        message=(
                            f"Cyrillic script leakage detected in '{loc}.{key}': "
                            f"found {len(bad)} Cyrillic char(s) in '{raw_text}'."
                        ),
                    ))
            elif loc == "ru":
                # Allow known brand/ISO/acronym tokens in Russian text
                cleaned = stripped
                for token in LATIN_ALLOWED_IN_RU:
                    cleaned = cleaned.replace(token, "")
                bad = [ch for ch in cleaned if _char_script(ch) == "LATIN"]
                if bad:
                    findings.append(Finding(
                        check_id="script_purity",
                        severity="ERROR",
                        locale=loc,
                        key=key,
                        message=(
                            f"Unexpected Latin characters in '{loc}.{key}': '{raw_text}'."
                        ),
                    ))
    return findings


def check_ui_budgets(app: BankingApp) -> tuple[list[Finding], dict[str, Any]]:
    """Enforce mobile UI string length budgets and compute expansion ratios vs. English."""
    findings: list[Finding] = []
    ratios: dict[str, list[float]] = {"ru": [], "uz": []}
    max_expansion: dict[str, tuple[str, float]] = {"ru": ("", 0.0), "uz": ("", 0.0)}

    for key, budget in app.ui_budgets.items():
        en_len = len(PLACEHOLDER_RE.sub("X" * 6, app.catalogs["en"].get(key, "")))
        for loc in SUPPORTED_LOCALES:
            text = app.catalogs[loc].get(key)
            if text is None:
                continue
            rendered_len = len(PLACEHOLDER_RE.sub("X" * 6, text))
            if rendered_len > budget:
                findings.append(Finding(
                    check_id="ui_budget",
                    severity="ERROR",
                    locale=loc,
                    key=key,
                    message=(
                        f"UI overflow in '{loc}.{key}': rendered length {rendered_len} "
                        f"exceeds mobile budget {budget} ('{text}')."
                    ),
                ))
            if loc in ratios and en_len > 0:
                ratio = rendered_len / en_len
                ratios[loc].append(ratio)
                if ratio > max_expansion[loc][1]:
                    max_expansion[loc] = (key, round(ratio, 3))

    stats = {
        "avg_expansion_ru": round(sum(ratios["ru"]) / max(len(ratios["ru"]), 1), 3),
        "avg_expansion_uz": round(sum(ratios["uz"]) / max(len(ratios["uz"]), 1), 3),
        "max_expansion_ru": max_expansion["ru"],
        "max_expansion_uz": max_expansion["uz"],
    }
    return findings, stats


def check_currency_formatting(app: BankingApp) -> list[Finding]:
    """Verify exact locale-aware formatting across KRW, USD, and UZS edge values."""
    findings: list[Finding] = []
    expected_cases: list[tuple[Decimal, str, str, str]] = [
        (Decimal("1250.50"), "USD", "en", "$1,250.50"),
        (Decimal("1250.50"), "USD", "ru", "1 250,50 $"),
        (Decimal("1250.50"), "USD", "uz", "$1 250,50"),
        (Decimal("150000"), "KRW", "en", "₩150,000"),
        (Decimal("150000"), "KRW", "ru", "150 000 ₩"),
        (Decimal("150000"), "KRW", "uz", "150 000 ₩"),
        (Decimal("1250000"), "UZS", "en", "1,250,000 UZS"),
        (Decimal("1250000"), "UZS", "ru", "1 250 000 сум"),
        (Decimal("1250000"), "UZS", "uz", "1 250 000 soʻm"),
        (Decimal("0"), "USD", "en", "$0.00"),
        (Decimal("0"), "USD", "ru", "0,00 $"),
        (Decimal("0"), "USD", "uz", "$0,00"),
    ]
    for amount, ccy, loc, expected in expected_cases:
        actual = app.format_money(amount, ccy, loc)
        if actual != expected:
            findings.append(Finding(
                check_id="currency_format",
                severity="ERROR",
                locale=loc,
                key=f"{ccy}:{amount}",
                message=f"Currency formatting mismatch for {ccy} in '{loc}': expected '{expected}', got '{actual}'.",
            ))
    return findings


def check_plural_rules(app: BankingApp) -> list[Finding]:
    """Verify CLDR plural forms across boundary integers (0, 1, 2, 4, 5, 11, 14, 21, 22, 111)."""
    findings: list[Finding] = []
    cases: list[tuple[str, int, str]] = [
        ("en", 0, "0 transfers"),
        ("en", 1, "1 transfer"),
        ("en", 2, "2 transfers"),
        ("en", 21, "21 transfers"),
        ("ru", 0, "0 переводов"),
        ("ru", 1, "1 перевод"),
        ("ru", 2, "2 перевода"),
        ("ru", 4, "4 перевода"),
        ("ru", 5, "5 переводов"),
        ("ru", 11, "11 переводов"),
        ("ru", 12, "12 переводов"),
        ("ru", 14, "14 переводов"),
        ("ru", 21, "21 перевод"),
        ("ru", 22, "22 перевода"),
        ("ru", 25, "25 переводов"),
        ("ru", 111, "111 переводов"),
        ("uz", 0, "0 ta oʻtkazma"),
        ("uz", 1, "1 ta oʻtkazma"),
        ("uz", 2, "2 ta oʻtkazma"),
        ("uz", 11, "11 ta oʻtkazma"),
        ("uz", 21, "21 ta oʻtkazma"),
    ]
    for loc, n, expected in cases:
        actual = app.format_plural(loc, "plural_transfer", n)
        if actual != expected:
            findings.append(Finding(
                check_id="plural_rules",
                severity="ERROR",
                locale=loc,
                key=f"plural_transfer({n})",
                message=f"Pluralization error in '{loc}' for n={n}: expected '{expected}', got '{actual}'.",
            ))
    return findings


def check_functional_parity(faults: FaultProfile) -> list[Finding]:
    """Run identical Korea->Uzbekistan remittance flows in en, ru, uz and verify financial parity."""
    findings: list[Finding] = []
    outcomes = {}

    for loc in SUPPORTED_LOCALES:
        app = BankingApp(faults=faults)
        app.add_account(Account("KR-01", "Bakhtinur", "KRW", Decimal("2000000")))
        app.add_account(Account("UZ-01", "Dilshod", "UZS", Decimal("500000")))
        res = app.transfer("KR-01", "UZ-01", Decimal("500000"), otp_code="482910", locale=loc)
        outcomes[loc] = res

        for field_name, text in (("receipt_summary", res.message), ("receipt_converted", res.secondary_message)):
            if "[[FORMAT_ERROR" in text or "[[MISSING" in text or "{" in text or "}" in text:
                findings.append(Finding(
                    check_id="functional_parity",
                    severity="ERROR",
                    locale=loc,
                    key=field_name,
                    message=f"Broken rendered UI text in '{loc}.{field_name}': '{text}'.",
                ))

    ref = outcomes["en"]
    for loc in ("ru", "uz"):
        cur = outcomes[loc]
        if (cur.status_code != ref.status_code or cur.fee != ref.fee or
                cur.total_debit != ref.total_debit or cur.converted_amount != ref.converted_amount):
            findings.append(Finding(
                check_id="functional_parity",
                severity="ERROR",
                locale=loc,
                key="transfer_krw_uzs",
                message=(
                    f"Cross-locale financial parity violation in '{loc}': "
                    f"fee={cur.fee} (en={ref.fee}), debit={cur.total_debit} (en={ref.total_debit}), "
                    f"converted={cur.converted_amount} (en={ref.converted_amount})."
                ),
            ))
    return findings


def run_full_audit(faults: FaultProfile | None = None, build_label: str = "clean") -> AuditReport:
    """Execute all 7 automated QA suites and return a structured AuditReport."""
    active_faults = faults or FaultProfile()
    app = BankingApp(faults=active_faults)
    report = AuditReport(build_label=build_label)

    report.findings.extend(check_key_parity(app))
    report.findings.extend(check_placeholders(app))
    report.findings.extend(check_script_purity(app))
    ui_findings, ui_stats = check_ui_budgets(app)
    report.findings.extend(ui_findings)
    report.findings.extend(check_currency_formatting(app))
    report.findings.extend(check_plural_rules(app))
    report.findings.extend(check_functional_parity(active_faults))

    by_check: dict[str, int] = {}
    for f in report.findings:
        by_check[f.check_id] = by_check.get(f.check_id, 0) + 1

    report.metrics = {
        "total_keys_en": len(app.catalogs["en"]),
        "total_keys_ru": len(app.catalogs["ru"]),
        "total_keys_uz": len(app.catalogs["uz"]),
        "errors": report.error_count,
        "warnings": report.warning_count,
        "passed": report.passed,
        "findings_by_check": by_check,
        **ui_stats,
    }
    return report
