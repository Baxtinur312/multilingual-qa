"""CLI runner, HTML QA dashboard generator, JSON exporter, and chart plotter."""

from __future__ import annotations

import argparse
import html
import json
import sys
from pathlib import Path

from banking_app.engine import BankingApp, FaultProfile
from qa_framework.validators import AuditReport, run_full_audit

ROOT = Path(__file__).resolve().parent.parent
REPORTS_DIR = ROOT / "reports"
FIGURES_DIR = ROOT / "docs" / "figures"

CHECK_IDS = [
    ("key_parity", "Key & Plural Schema Parity"),
    ("placeholder_parity", "Placeholder Integrity"),
    ("script_purity", "Script Purity (Latin / Cyrillic)"),
    ("ui_budget", "Mobile UI Length Budgets"),
    ("currency_format", "Locale Currency Formatting"),
    ("plural_rules", "CLDR Pluralization Rules"),
    ("functional_parity", "Cross-Locale Financial Parity"),
]


def render_html_report(clean_rep: AuditReport, faulty_rep: AuditReport) -> str:
    app = BankingApp()

    def status_pill(passed: bool) -> str:
        return (
            '<span class="pill pass">PASS</span>'
            if passed
            else '<span class="pill fail">FAIL</span>'
        )

    check_rows = []
    for cid, cname in CHECK_IDS:
        c_cnt = clean_rep.metrics["findings_by_check"].get(cid, 0)
        f_cnt = faulty_rep.metrics["findings_by_check"].get(cid, 0)
        check_rows.append(
            f"<tr><td>{html.escape(cname)}</td>"
            f"<td>{status_pill(c_cnt == 0)} ({c_cnt} issues)</td>"
            f"<td>{status_pill(f_cnt == 0)} ({f_cnt} caught)</td></tr>"
        )

    finding_rows = []
    for f in faulty_rep.findings:
        finding_rows.append(
            f"<tr><td><code>{html.escape(f.check_id)}</code></td>"
            f"<td><strong>{html.escape(f.locale)}</strong></td>"
            f"<td><code>{html.escape(f.key)}</code></td>"
            f"<td>{html.escape(f.message)}</td></tr>"
        )

    catalog_rows = []
    for key, budget in app.ui_budgets.items():
        en_s = app.catalogs["en"][key]
        ru_s = app.catalogs["ru"][key]
        uz_s = app.catalogs["uz"][key]
        catalog_rows.append(
            f"<tr><td><code>{html.escape(key)}</code></td>"
            f"<td>{budget}</td>"
            f"<td>{html.escape(en_s)} <span class='len'>({len(en_s)})</span></td>"
            f"<td>{html.escape(ru_s)} <span class='len'>({len(ru_s)})</span></td>"
            f"<td>{html.escape(uz_s)} <span class='len'>({len(uz_s)})</span></td></tr>"
        )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>SilkRoad Pay — Trilingual (EN / RU / UZ) QA Audit Report</title>
<style>
  body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; background: #0f172a; color: #f1f5f9; margin: 0; padding: 28px; line-height: 1.5; }}
  .wrap {{ max-width: 1220px; margin: 0 auto; }}
  h1 {{ margin: 0 0 6px; font-size: 1.65rem; }}
  .sub {{ color: #94a3b8; margin: 0 0 22px; }}
  .grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 14px; margin-bottom: 22px; }}
  .kpi {{ background: #1e293b; border: 1px solid #334155; border-radius: 10px; padding: 14px 16px; }}
  .kpi .v {{ font-size: 1.5rem; font-weight: 700; }}
  .kpi .l {{ font-size: 0.82rem; color: #94a3b8; }}
  .card {{ background: #1e293b; border: 1px solid #334155; border-radius: 12px; padding: 18px; margin-bottom: 20px; overflow-x: auto; }}
  h2 {{ margin: 0 0 12px; font-size: 1.12rem; color: #e2e8f0; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 0.88rem; }}
  th, td {{ text-align: left; padding: 8px 10px; border-bottom: 1px solid #334155; vertical-align: top; }}
  th {{ color: #94a3b8; font-weight: 600; }}
  code {{ background: #0f172a; padding: 2px 6px; border-radius: 5px; font-size: 0.84rem; color: #7dd3fc; }}
  .pill {{ display: inline-block; padding: 2px 8px; border-radius: 99px; font-size: 0.74rem; font-weight: 700; }}
  .pill.pass {{ background: rgba(34, 197, 94, 0.2); color: #86efac; }}
  .pill.fail {{ background: rgba(239, 68, 68, 0.2); color: #fca5a5; }}
  .len {{ color: #94a3b8; font-size: 0.78rem; }}
</style>
</head>
<body>
<div class="wrap">
  <h1>SilkRoad Pay — Trilingual Fintech QA Audit Report</h1>
  <p class="sub">Automated verification across <strong>English (en)</strong>, <strong>Russian (ru)</strong>, and <strong>Uzbek Latin (uz)</strong> covering schema parity, script purity, CLDR pluralization, currency formatting, UI budgets, and cross-locale financial parity.</p>

  <div class="grid">
    <div class="kpi"><div class="v" style="color:#86efac;">{clean_rep.error_count} Errors</div><div class="l">Clean Release Build ({status_pill(clean_rep.passed)})</div></div>
    <div class="kpi"><div class="v" style="color:#fca5a5;">{faulty_rep.error_count} Caught</div><div class="l">Fault-Injected Regression Build (7/7 classes)</div></div>
    <div class="kpi"><div class="v">{clean_rep.metrics['avg_expansion_ru']:.2f}x</div><div class="l">Avg Russian UI String Expansion vs. EN</div></div>
    <div class="kpi"><div class="v">{clean_rep.metrics['avg_expansion_uz']:.2f}x</div><div class="l">Avg Uzbek Latin UI String Expansion vs. EN</div></div>
  </div>

  <div class="card">
    <h2>QA Suite Verification Matrix (Clean vs. Fault-Injected Build)</h2>
    <table>
      <thead><tr><th>QA Validator</th><th>Clean Build</th><th>Fault-Injected Build</th></tr></thead>
      <tbody>{''.join(check_rows)}</tbody>
    </table>
  </div>

  <div class="card">
    <h2>Detected Findings in Fault-Injected Regression Build ({len(faulty_rep.findings)})</h2>
    <table>
      <thead><tr><th>Check</th><th>Locale</th><th>Key</th><th>Diagnostic Message</th></tr></thead>
      <tbody>{''.join(finding_rows)}</tbody>
    </table>
  </div>

  <div class="card">
    <h2>Side-by-Side Trilingual Catalog &amp; Mobile Character Budgets</h2>
    <table>
      <thead><tr><th>Key</th><th>Budget</th><th>English (en)</th><th>Russian (ru)</th><th>Uzbek Latin (uz)</th></tr></thead>
      <tbody>{''.join(catalog_rows)}</tbody>
    </table>
  </div>
</div>
</body>
</html>
"""


def generate_qa_chart(clean_rep: AuditReport, faulty_rep: AuditReport) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np

    app = BankingApp()
    FIGURES_DIR.mkdir(parents=True, exist_ok=True)

    plt.rcParams.update({
        "figure.facecolor": "#ffffff",
        "axes.facecolor": "#fafbfc",
        "axes.edgecolor": "#cbd5e1",
        "axes.grid": True,
        "grid.color": "#e2e8f0",
        "grid.linestyle": "--",
        "grid.alpha": 0.85,
        "font.size": 10,
        "axes.titlesize": 11.8,
        "axes.titleweight": "bold",
    })

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.4, 4.7), dpi=160)

    # Panel A: UI string length usage (% of mobile budget) for key buttons & prompts
    sample_keys = [
        "nav_transfer", "btn_send", "btn_confirm", "btn_verify_otp",
        "receipt_header", "err_daily_limit", "err_kyc_required",
    ]
    short_labels = ["nav_xfer", "btn_send", "btn_conf", "btn_otp", "rcpt_hdr", "err_limit", "err_kyc"]
    x = np.arange(len(sample_keys))
    w = 0.25
    for idx, (loc, col, lbl) in enumerate([("en", "#2563eb", "English (en)"), ("ru", "#dc2626", "Russian (ru)"), ("uz", "#059669", "Uzbek (uz)")]):
        pct = [len(app.catalogs[loc][k]) / app.ui_budgets[k] * 100.0 for k in sample_keys]
        ax1.bar(x + (idx - 1) * w, pct, w, color=col, label=lbl)
    ax1.axhline(100.0, color="#b91c1c", ls="--", lw=1.4, label="100% Mobile Budget")
    ax1.set_xticks(x)
    ax1.set_xticklabels(short_labels, rotation=20, ha="right")
    ax1.set_ylim(0, 118)
    ax1.set_ylabel("Budget Utilization (%)")
    ax1.set_title("Trilingual Mobile UI Budget Utilization (Clean Build)")
    ax1.legend(loc="upper right", fontsize=8.5, ncol=2)

    # Panel B: Fault-detection coverage across all 7 QA checks
    c_labels = ["Key\nParity", "Place-\nholders", "Script\nPurity", "UI\nBudget", "Currency\nFormat", "CLDR\nPlurals", "Financial\nParity"]
    c_ids = [c[0] for c in CHECK_IDS]
    clean_vals = [clean_rep.metrics["findings_by_check"].get(cid, 0) for cid in c_ids]
    fault_vals = [faulty_rep.metrics["findings_by_check"].get(cid, 0) for cid in c_ids]
    x2 = np.arange(len(c_ids))
    b1 = ax2.bar(x2 - 0.18, clean_vals, 0.35, color="#16a34a", label="Clean Build (0 errors)")
    b2 = ax2.bar(x2 + 0.18, fault_vals, 0.35, color="#ea580c", label="Fault-Injected Build (Caught)")
    ax2.bar_label(b2, padding=2, fontsize=9)
    ax2.set_xticks(x2)
    ax2.set_xticklabels(c_labels, fontsize=8.8)
    ax2.set_ylim(0, max(fault_vals) + 2.2)
    ax2.set_ylabel("Defects Detected")
    ax2.set_title("Automated QA Defect Detection (7/7 Bug Classes)")
    ax2.legend(loc="upper right", fontsize=9)

    fig.tight_layout()
    fig.savefig(FIGURES_DIR / "qa_metrics.png")
    plt.close(fig)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Trilingual (en/ru/uz) Banking QA Audit CLI")
    parser.add_argument("--inject-faults", action="store_true", help="Run QA against fault-injected build")
    parser.add_argument("--generate-artifacts", action="store_true", help="Write HTML, JSON, and PNG reports")
    args = parser.parse_args(argv)

    if args.generate_artifacts:
        REPORTS_DIR.mkdir(parents=True, exist_ok=True)
        clean_rep = run_full_audit(FaultProfile(), build_label="clean")
        faulty_rep = run_full_audit(FaultProfile.all_enabled(), build_label="fault_injected")
        html_out = render_html_report(clean_rep, faulty_rep)
        (REPORTS_DIR / "qa_audit_report.html").write_text(html_out, encoding="utf-8")
        summary = {
            "clean": clean_rep.metrics,
            "fault_injected": faulty_rep.metrics,
        }
        (REPORTS_DIR / "qa_summary.json").write_text(
            json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        generate_qa_chart(clean_rep, faulty_rep)
        print(
            f"Clean build: {clean_rep.error_count} errors | "
            f"Fault-injected build: {faulty_rep.error_count} defects caught across "
            f"{len(faulty_rep.metrics['findings_by_check'])}/7 check categories."
        )
        return 0 if clean_rep.passed else 1

    faults = FaultProfile.all_enabled() if args.inject_faults else FaultProfile()
    label = "fault_injected" if args.inject_faults else "clean"
    rep = run_full_audit(faults, build_label=label)
    print(f"QA Audit [{label}]: passed={rep.passed}, errors={rep.error_count}, warnings={rep.warning_count}")
    for f in rep.findings:
        print(f"  [{f.severity}] ({f.check_id}) {f.locale}.{f.key}: {f.message}")
    return 0 if rep.passed else 1


if __name__ == "__main__":
    sys.exit(main())
