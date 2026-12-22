"""Locale-aware currency formatting and CLDR pluralization for en, ru, and uz."""

from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP

SUPPORTED_LOCALES = ("en", "ru", "uz")

# Decimal places per ISO-4217 currency
CURRENCY_DECIMALS: dict[str, int] = {
    "USD": 2,
    "KRW": 0,
    "UZS": 0,
}


def plural_category(locale: str, n: int, inject_plural_bug: bool = False) -> str:
    """Return the CLDR cardinal plural category for integer `n`.

    - English (`en`): `one` (n == 1) | `other`
    - Uzbek (`uz`): `other` (invariant after numerals, e.g. "1 ta oʻtkazma", "5 ta oʻtkazma")
    - Russian (`ru`): East Slavic 3-way split:
        * `one`:  n % 10 == 1 and n % 100 != 11
        * `few`:  2 <= n % 10 <= 4 and not (12 <= n % 100 <= 14)
        * `many`: all other integers (0, 5..20, 25..30, ...)
    """
    n_abs = abs(int(n))
    if locale == "en":
        return "one" if n_abs == 1 else "other"
    if locale == "uz":
        return "other"
    if locale == "ru":
        if inject_plural_bug:
            # Classic localization bug: applying English binary plural rule to Russian
            return "one" if n_abs == 1 else "many"
        mod10 = n_abs % 10
        mod100 = n_abs % 100
        if mod10 == 1 and mod100 != 11:
            return "one"
        if 2 <= mod10 <= 4 and not (12 <= mod100 <= 14):
            return "few"
        return "many"
    raise ValueError(f"Unsupported locale: {locale}")


def _group_thousands(int_part: str, sep: str) -> str:
    parts = []
    while len(int_part) > 3:
        parts.append(int_part[-3:])
        int_part = int_part[:-3]
    parts.append(int_part)
    return sep.join(reversed(parts))


def format_currency(
    amount: Decimal | int | float | str,
    currency: str,
    locale: str,
    inject_currency_bug: bool = False,
) -> str:
    """Format a monetary amount with locale-specific grouping, decimal mark, and unit."""
    if locale not in SUPPORTED_LOCALES:
        raise ValueError(f"Unsupported locale: {locale}")
    if currency not in CURRENCY_DECIMALS:
        raise ValueError(f"Unsupported currency: {currency}")

    dec = Decimal(str(amount))
    places = CURRENCY_DECIMALS[currency]
    quant = Decimal("1") if places == 0 else Decimal("1." + "0" * places)
    rounded = dec.quantize(quant, rounding=ROUND_HALF_UP)

    sign = "-" if rounded < 0 else ""
    abs_val = abs(rounded)
    raw = f"{abs_val:.{places}f}"
    if places > 0:
        int_str, frac_str = raw.split(".")
    else:
        int_str, frac_str = raw, ""

    if locale == "en":
        num = _group_thousands(int_str, ",")
        if places > 0:
            num = f"{num}.{frac_str}"
        if currency == "USD":
            return f"{sign}${num}"
        if currency == "KRW":
            return f"{sign}₩{num}"
        return f"{sign}{num} UZS"

    if locale == "ru":
        if inject_currency_bug and currency == "USD":
            # Bug: uses English comma/dot separators and drops trailing cents
            return f"{sign}${_group_thousands(int_str, ',')}"
        num = _group_thousands(int_str, " ")
        if places > 0:
            num = f"{num},{frac_str}"
        if currency == "USD":
            return f"{sign}{num} $"
        if currency == "KRW":
            return f"{sign}{num} ₩"
        return f"{sign}{num} сум"

    # Uzbek Latin (`uz`)
    num = _group_thousands(int_str, " ")
    if places > 0:
        num = f"{num},{frac_str}"
    if currency == "USD":
        return f"{sign}${num}"
    if currency == "KRW":
        return f"{sign}{num} ₩"
    return f"{sign}{num} soʻm"
