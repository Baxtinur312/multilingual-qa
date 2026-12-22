"""Core trilingual banking & Korea-Uzbekistan remittance simulator."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from typing import Any

from .formatting import CURRENCY_DECIMALS, SUPPORTED_LOCALES, format_currency, plural_category

LOCALES_DIR = Path(__file__).resolve().parent / "locales"

# Deterministic FX mid-rates for reproducible cross-currency QA tests
FX_RATES: dict[tuple[str, str], Decimal] = {
    ("KRW", "KRW"): Decimal("1"),
    ("USD", "USD"): Decimal("1"),
    ("UZS", "UZS"): Decimal("1"),
    ("KRW", "USD"): Decimal("0.00072"),
    ("USD", "KRW"): Decimal("1388.89"),
    ("KRW", "UZS"): Decimal("9.25"),
    ("UZS", "KRW"): Decimal("0.1081"),
    ("USD", "UZS"): Decimal("12850.00"),
    ("UZS", "USD"): Decimal("0.00007782"),
}

DAILY_LIMITS: dict[str, Decimal] = {
    "KRW": Decimal("5000000"),
    "USD": Decimal("3500.00"),
    "UZS": Decimal("45000000"),
}

KYC_THRESHOLDS: dict[str, Decimal] = {
    "KRW": Decimal("2000000"),
    "USD": Decimal("1500.00"),
    "UZS": Decimal("20000000"),
}

MIN_FEES: dict[str, Decimal] = {
    "KRW": Decimal("1000"),
    "USD": Decimal("1.00"),
    "UZS": Decimal("10000"),
}


@dataclass
class FaultProfile:
    """Toggleable realistic localization & fintech QA bugs for self-testing the QA suite."""

    missing_key: bool = False
    placeholder_mismatch: bool = False
    script_leakage: bool = False
    ui_overflow: bool = False
    currency_format_bug: bool = False
    plural_bug: bool = False
    fee_parity_bug: bool = False

    @classmethod
    def all_enabled(cls) -> "FaultProfile":
        return cls(
            missing_key=True,
            placeholder_mismatch=True,
            script_leakage=True,
            ui_overflow=True,
            currency_format_bug=True,
            plural_bug=True,
            fee_parity_bug=True,
        )


@dataclass
class Account:
    account_id: str
    owner: str
    currency: str
    balance: Decimal
    kyc_verified: bool = True
    daily_spent: Decimal = field(default_factory=lambda: Decimal("0"))


@dataclass
class TransferResult:
    ok: bool
    status_code: str
    locale: str
    tx_id: str
    amount: Decimal
    fee: Decimal
    total_debit: Decimal
    converted_amount: Decimal
    src_currency: str
    dst_currency: str
    message: str
    secondary_message: str = ""


class BankingApp:
    """In-memory trilingual banking app with deterministic financial rules."""

    FEE_RATE = Decimal("0.005")  # 0.5% remittance fee

    def __init__(self, faults: FaultProfile | None = None) -> None:
        self.faults = faults or FaultProfile()
        self.catalogs: dict[str, dict[str, str]] = {}
        self.ui_budgets: dict[str, int] = json.loads(
            (LOCALES_DIR / "ui_budgets.json").read_text(encoding="utf-8")
        )
        for loc in SUPPORTED_LOCALES:
            raw = json.loads((LOCALES_DIR / f"{loc}.json").read_text(encoding="utf-8"))
            self.catalogs[loc] = dict(raw)

        self._apply_catalog_faults()
        self.accounts: dict[str, Account] = {}
        self._tx_counter = 1000
        self._valid_otp = "482910"

    def _apply_catalog_faults(self) -> None:
        if self.faults.missing_key:
            self.catalogs["uz"].pop("receipt_converted", None)
        if self.faults.placeholder_mismatch:
            self.catalogs["ru"]["receipt_summary"] = (
                "Отправлено {amount} пользователю {user} (комиссия {fee}). Код: {tx_id}."
            )
        if self.faults.script_leakage:
            # Cyrillic 'Перевод' accidentally left inside Uzbek Latin catalog
            self.catalogs["uz"]["receipt_header"] = "Перевод bajarildi"
        if self.faults.ui_overflow:
            # Unedited verbose Russian button exceeding 22-char mobile CTA budget
            self.catalogs["ru"]["btn_confirm"] = "Подтвердить международный перевод средств"

    def add_account(self, account: Account) -> None:
        self.accounts[account.account_id] = account

    def translate(self, locale: str, key: str, **kwargs: Any) -> str:
        if locale not in SUPPORTED_LOCALES:
            raise ValueError(f"Unsupported locale: {locale}")
        template = self.catalogs[locale].get(key)
        if template is None:
            # Fallback to English marks a localization defect
            template = self.catalogs["en"].get(key, f"[[MISSING:{key}]]")
        try:
            return template.format(**kwargs)
        except KeyError as exc:
            return f"[[FORMAT_ERROR:{key}:missing_{exc.args[0]}]]"

    def format_plural(self, locale: str, stem: str, n: int) -> str:
        cat = plural_category(locale, n, inject_plural_bug=self.faults.plural_bug)
        key = f"{stem}_{cat}"
        return self.translate(locale, key, n=n)

    def format_money(self, amount: Decimal, currency: str, locale: str) -> str:
        return format_currency(
            amount,
            currency,
            locale,
            inject_currency_bug=self.faults.currency_format_bug,
        )

    def calculate_fee(self, amount: Decimal, currency: str, locale: str = "en") -> Decimal:
        places = CURRENCY_DECIMALS[currency]
        quant = Decimal("1") if places == 0 else Decimal("1." + "0" * places)
        if self.faults.fee_parity_bug and locale == "uz":
            # Bug: locale-dependent rounding bug causing silent fee drift in Uzbek UI
            raw_fee = (amount * Decimal("0.006")).quantize(quant, rounding=ROUND_HALF_UP)
        else:
            raw_fee = (amount * self.FEE_RATE).quantize(quant, rounding=ROUND_HALF_UP)
        return max(raw_fee, MIN_FEES[currency])

    def convert_amount(self, amount: Decimal, src_ccy: str, dst_ccy: str) -> tuple[Decimal, Decimal]:
        rate = FX_RATES[(src_ccy, dst_ccy)]
        places = CURRENCY_DECIMALS[dst_ccy]
        quant = Decimal("1") if places == 0 else Decimal("1." + "0" * places)
        converted = (amount * rate).quantize(quant, rounding=ROUND_HALF_UP)
        return converted, rate

    def transfer(
        self,
        sender_id: str,
        recipient_id: str,
        amount: Decimal | str | int,
        otp_code: str,
        locale: str = "en",
    ) -> TransferResult:
        if locale not in SUPPORTED_LOCALES:
            raise ValueError(f"Unsupported locale: {locale}")

        amt = Decimal(str(amount))
        sender = self.accounts[sender_id]
        recipient = self.accounts[recipient_id]
        src_ccy = sender.currency
        dst_ccy = recipient.currency

        def fail(code: str, msg: str) -> TransferResult:
            return TransferResult(
                ok=False,
                status_code=code,
                locale=locale,
                tx_id="",
                amount=amt,
                fee=Decimal("0"),
                total_debit=Decimal("0"),
                converted_amount=Decimal("0"),
                src_currency=src_ccy,
                dst_currency=dst_ccy,
                message=msg,
            )

        if sender_id == recipient_id:
            return fail("SAME_ACCOUNT", self.translate(locale, "err_same_account"))

        if amt <= Decimal("0"):
            return fail("NEGATIVE_AMOUNT", self.translate(locale, "err_negative_amount"))

        if otp_code != self._valid_otp:
            return fail("INVALID_OTP", self.translate(locale, "err_invalid_otp"))

        if not sender.kyc_verified and amt > KYC_THRESHOLDS[src_ccy]:
            return fail(
                "KYC_REQUIRED",
                self.translate(
                    locale,
                    "err_kyc_required",
                    threshold=self.format_money(KYC_THRESHOLDS[src_ccy], src_ccy, locale),
                ),
            )

        limit = DAILY_LIMITS[src_ccy]
        if sender.daily_spent + amt > limit:
            return fail(
                "DAILY_LIMIT_EXCEEDED",
                self.translate(
                    locale,
                    "err_daily_limit",
                    limit=self.format_money(limit, src_ccy, locale),
                ),
            )

        fee = self.calculate_fee(amt, src_ccy, locale=locale)
        total_debit = amt + fee
        if total_debit > sender.balance:
            return fail(
                "INSUFFICIENT_FUNDS",
                self.translate(
                    locale,
                    "err_insufficient_funds",
                    required=self.format_money(total_debit, src_ccy, locale),
                    available=self.format_money(sender.balance, src_ccy, locale),
                ),
            )

        converted, rate = self.convert_amount(amt, src_ccy, dst_ccy)
        sender.balance -= total_debit
        sender.daily_spent += amt
        recipient.balance += converted
        self._tx_counter += 1
        tx_id = f"SRP-{self._tx_counter}"

        msg = self.translate(
            locale,
            "receipt_summary",
            amount=self.format_money(amt, src_ccy, locale),
            recipient=recipient.owner,
            fee=self.format_money(fee, src_ccy, locale),
            tx_id=tx_id,
        )
        secondary = ""
        if src_ccy != dst_ccy:
            secondary = self.translate(
                locale,
                "receipt_converted",
                converted_amount=self.format_money(converted, dst_ccy, locale),
                rate=str(rate),
            )

        return TransferResult(
            ok=True,
            status_code="OK",
            locale=locale,
            tx_id=tx_id,
            amount=amt,
            fee=fee,
            total_debit=total_debit,
            converted_amount=converted,
            src_currency=src_ccy,
            dst_currency=dst_ccy,
            message=msg,
            secondary_message=secondary,
        )
