"""Pytest suite verifying clean localization quality and 7/7 fault-injection detection."""

from __future__ import annotations

import pytest

from banking_app.engine import FaultProfile
from qa_framework.validators import run_full_audit


def test_clean_build_passes_all_seven_qa_validators() -> None:
    report = run_full_audit(FaultProfile(), build_label="clean")
    assert report.passed, f"Unexpected findings on clean build: {report.findings}"
    assert report.error_count == 0
    assert report.warning_count == 0
    assert report.metrics["total_keys_en"] == 30
    assert report.metrics["total_keys_ru"] == 32  # 26 shared + 6 Slavic plural forms
    assert report.metrics["total_keys_uz"] == 28  # 26 shared + 2 invariant Uzbek plural forms


@pytest.mark.parametrize(
    ("fault_attr", "expected_check_id"),
    [
        ("missing_key", "key_parity"),
        ("placeholder_mismatch", "placeholder_parity"),
        ("script_leakage", "script_purity"),
        ("ui_overflow", "ui_budget"),
        ("currency_format_bug", "currency_format"),
        ("plural_bug", "plural_rules"),
        ("fee_parity_bug", "functional_parity"),
    ],
)
def test_each_injected_fault_is_caught_by_its_validator(
    fault_attr: str, expected_check_id: str
) -> None:
    faults = FaultProfile(**{fault_attr: True})
    report = run_full_audit(faults, build_label=f"fault_{fault_attr}")
    assert not report.passed, f"QA suite missed injected fault '{fault_attr}'"
    caught_ids = {f.check_id for f in report.findings if f.severity == "ERROR"}
    assert expected_check_id in caught_ids, (
        f"Expected validator '{expected_check_id}' to catch '{fault_attr}', got {caught_ids}"
    )


def test_combined_fault_profile_catches_all_seven_categories() -> None:
    report = run_full_audit(FaultProfile.all_enabled(), build_label="all_faults")
    assert not report.passed
    caught_ids = {f.check_id for f in report.findings if f.severity == "ERROR"}
    assert caught_ids == {
        "key_parity",
        "placeholder_parity",
        "script_purity",
        "ui_budget",
        "currency_format",
        "plural_rules",
        "functional_parity",
    }
