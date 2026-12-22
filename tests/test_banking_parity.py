"""Cross-locale functional parity tests for the trilingual banking & remittance app."""

from __future__ import annotations

from decimal import Decimal

import pytest

from banking_app.engine import Account, BankingApp
from banking_app.formatting import SUPPORTED_LOCALES


def _make_seeded_app() -> BankingApp:
    app = BankingApp()
    app.add_account(Account("KR-01", "Bakhtinur", "KRW", Decimal("3000000"), kyc_verified=True))
    app.add_account(Account("KR-NO-KYC", "Alisher", "KRW", Decimal("4000000"), kyc_verified=False))
    app.add_account(Account("UZ-01", "Dilshod", "UZS", Decimal("1000000"), kyc_verified=True))
    app.add_account(Account("US-01", "Nodira", "USD", Decimal("2500.00"), kyc_verified=True))
    return app


@pytest.mark.parametrize("locale", SUPPORTED_LOCALES)
def test_krw_to_uzs_remittance_success_and_receipt(locale: str) -> None:
    app = _make_seeded_app()
    res = app.transfer("KR-01", "UZ-01", Decimal("400000"), otp_code="482910", locale=locale)
    assert res.ok
    assert res.status_code == "OK"
    assert res.fee == Decimal("2000")  # 0.5% of 400,000 KRW
    assert res.total_debit == Decimal("402000")
    assert res.converted_amount == Decimal("3700000")  # 400,000 * 9.25 UZS
    assert app.accounts["KR-01"].balance == Decimal("2598000")
    assert app.accounts["UZ-01"].balance == Decimal("4700000")
    assert "Dilshod" in res.message
    assert res.tx_id in res.message
    assert res.secondary_message != ""
    assert "{" not in res.message and "{" not in res.secondary_message


@pytest.mark.parametrize("locale", SUPPORTED_LOCALES)
def test_minimum_fee_floor_applied_uniformly(locale: str) -> None:
    app = _make_seeded_app()
    # 0.5% of 100,000 KRW is 500 KRW -> clamped to 1,000 KRW minimum floor
    res = app.transfer("KR-01", "UZ-01", Decimal("100000"), otp_code="482910", locale=locale)
    assert res.ok
    assert res.fee == Decimal("1000")


@pytest.mark.parametrize("locale", SUPPORTED_LOCALES)
def test_error_paths_preserve_balances_and_localize_cleanly(locale: str) -> None:
    app = _make_seeded_app()
    orig_kr = app.accounts["KR-01"].balance
    orig_uz = app.accounts["UZ-01"].balance

    # Invalid OTP
    r_otp = app.transfer("KR-01", "UZ-01", Decimal("100000"), otp_code="000000", locale=locale)
    assert not r_otp.ok and r_otp.status_code == "INVALID_OTP"

    # Negative amount
    r_neg = app.transfer("KR-01", "UZ-01", Decimal("-50"), otp_code="482910", locale=locale)
    assert not r_neg.ok and r_neg.status_code == "NEGATIVE_AMOUNT"

    # Same account
    r_same = app.transfer("KR-01", "KR-01", Decimal("100000"), otp_code="482910", locale=locale)
    assert not r_same.ok and r_same.status_code == "SAME_ACCOUNT"

    # Insufficient funds (3,000,000 + fee > 3,000,000)
    r_ins = app.transfer("KR-01", "UZ-01", Decimal("3000000"), otp_code="482910", locale=locale)
    assert not r_ins.ok and r_ins.status_code == "INSUFFICIENT_FUNDS"

    # KYC threshold enforcement for unverified sender (> 2,000,000 KRW)
    r_kyc = app.transfer("KR-NO-KYC", "UZ-01", Decimal("2500000"), otp_code="482910", locale=locale)
    assert not r_kyc.ok and r_kyc.status_code == "KYC_REQUIRED"

    # Daily limit enforcement (> 5,000,000 KRW)
    app.accounts["KR-01"].balance = Decimal("9000000")
    r_lim = app.transfer("KR-01", "UZ-01", Decimal("5500000"), otp_code="482910", locale=locale)
    assert not r_lim.ok and r_lim.status_code == "DAILY_LIMIT_EXCEEDED"

    # Verify no unformatted placeholders in any localized error message
    for res in (r_otp, r_neg, r_same, r_ins, r_kyc, r_lim):
        assert res.message.strip() != ""
        assert "{" not in res.message and "}" not in res.message
        assert "[[MISSING" not in res.message

    # Recipient balance completely untouched across all rejected transfers
    assert app.accounts["UZ-01"].balance == orig_uz
    assert orig_kr == Decimal("3000000")


def test_cldr_slavic_vs_uzbek_pluralization_edge_cases() -> None:
    app = _make_seeded_app()
    assert app.format_plural("ru", "plural_attempt", 1) == "Осталась 1 попытка"
    assert app.format_plural("ru", "plural_attempt", 3) == "Осталось 3 попытки"
    assert app.format_plural("ru", "plural_attempt", 5) == "Осталось 5 попыток"
    assert app.format_plural("ru", "plural_attempt", 11) == "Осталось 11 попыток"
    assert app.format_plural("ru", "plural_attempt", 21) == "Осталась 21 попытка"
    assert app.format_plural("uz", "plural_attempt", 1) == "1 ta urinish qoldi"
    assert app.format_plural("uz", "plural_attempt", 4) == "4 ta urinish qoldi"
    assert app.format_plural("en", "plural_attempt", 1) == "1 attempt remaining"
    assert app.format_plural("en", "plural_attempt", 4) == "4 attempts remaining"
