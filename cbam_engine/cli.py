"""Command line: python -m cbam_engine run loanbook.csv --scenario base --out results.xlsx"""
from __future__ import annotations

import argparse
import sys

import pandas as pd

from .models import Assumptions
from .portfolio import (load_loanbook, run_portfolio, results_table, year_table,
                        portfolio_kpis, sector_table, scenario_comparison, template_csv)
from .opportunity import evaluate_all_levers
from .trade_finance import (TFAssumptions, load_shipments, run_shipments, shipments_table,
                            tf_kpis, shipments_template_csv)


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="cbam_engine", description="CBAM credit-risk engine")
    sub = p.add_subparsers(dest="cmd", required=True)

    r = sub.add_parser("run", help="Assess a loan book")
    r.add_argument("loanbook")
    r.add_argument("--scenario", default="base", choices=["low", "base", "high"])
    r.add_argument("--pass-through", type=float, default=0.30)
    r.add_argument("--de-minimis", action="store_true",
                   help="Apply the 50-tonne de minimis screen (Reg. (EU) 2025/2083 Art. 2a). Off by default.")
    r.add_argument("--out", default="cbam_results.xlsx")

    t = sub.add_parser("template", help="Print an empty loan-book CSV template")
    t.add_argument("--shipments", action="store_true", help="Print a shipment-ledger template instead")

    tf = sub.add_parser("trade-finance", help="Assess a shipment ledger")
    tf.add_argument("shipments")
    tf.add_argument("--scenario", default="base", choices=["low", "base", "high"])
    tf.add_argument("--de-minimis", action="store_true",
                    help="Apply the 50-tonne de minimis screen (Reg. (EU) 2025/2083 Art. 2a). Off by default.")
    tf.add_argument("--out", default="tf.xlsx")

    args = p.parse_args(argv)

    if args.cmd == "template":
        sys.stdout.write(shipments_template_csv() if args.shipments else template_csv())
        return 0

    if args.cmd == "trade-finance":
        return _trade_finance(args)

    borrowers, errors = load_loanbook(args.loanbook)
    for e in errors:
        print("WARN", e, file=sys.stderr)
    if not borrowers:
        print("No valid borrowers.", file=sys.stderr)
        return 1
    a = Assumptions(price_scenario=args.scenario, default_pass_through=args.pass_through,
                    apply_de_minimis=args.de_minimis)
    res = run_portfolio(borrowers, a)
    k = portfolio_kpis(res, a)

    print(f"Borrowers: {k['borrowers']}   Total EAD: EUR {k['total_ead']:,.0f}")
    print(f"Gross CBAM cost 2034 (scenario {args.scenario}): EUR {k['gross_cbam_cost_2034']:,.0f}")
    print(f"12m ECL uplift 2034: EUR {k['ecl_12m_delta_2034']:,.0f}   "
          f"Lifetime ECL uplift: EUR {k['lifetime_ecl_delta']:,.0f}")
    print(f"Stage 2 EAD 2034: EUR {k['stage2_ead_2034']:,.0f} ({k['stage2_share']:.1%})")

    lever_rows = []
    for rr in res:
        for lr in evaluate_all_levers(rr.borrower, a)[:3]:
            lever_rows.append({"borrower_id": rr.borrower.borrower_id, **lr.summary()})

    with pd.ExcelWriter(args.out) as xw:
        pd.DataFrame([k]).T.rename(columns={0: "value"}).to_excel(xw, sheet_name="portfolio_kpis")
        results_table(res).to_excel(xw, sheet_name="borrowers", index=False)
        year_table(res).to_excel(xw, sheet_name="by_year", index=False)
        sector_table(res, a).to_excel(xw, sheet_name="sectors", index=False)
        scenario_comparison(borrowers, a).to_excel(xw, sheet_name="scenarios", index=False)
        pd.DataFrame(lever_rows).to_excel(xw, sheet_name="transition_levers", index=False)
        pd.DataFrame([a.to_dict()]).T.rename(columns={0: "value"}).to_excel(xw, sheet_name="assumptions")
    print(f"Written {args.out}")
    return 0


def _trade_finance(args) -> int:
    shipments, errors = load_shipments(args.shipments)
    for e in errors:
        print("WARN", e, file=sys.stderr)
    if not shipments:
        print("No valid shipments.", file=sys.stderr)
        return 1
    a = TFAssumptions(price_scenario=args.scenario, apply_de_minimis=args.de_minimis)
    res = run_shipments(shipments, a)
    k = tf_kpis(res)
    print(f"Shipments: {k['shipments']}   Invoice value: EUR {k['invoice_value']:,.0f}")
    print(f"CBAM exposure (declared): EUR {k['exposure_declared']:,.0f}   "
          f"default-value case: EUR {k['exposure_default']:,.0f}")
    print(f"Dilution: EUR {k['dilution']:,.0f} ({k['dilution_pct']:.1%} of invoices)")
    print(f"Borrowing base, carbon-adjusted: EUR {k['borrowing_base_carbon']:,.0f}   "
          f"reduction vs plain: EUR {k['borrowing_base_reduction']:,.0f}")
    print(f"Funded reserves (import loans): EUR {k['funded_reserve']:,.0f}   "
          f"value of verification: EUR {k['value_of_verification']:,.0f}")
    with pd.ExcelWriter(args.out) as xw:
        pd.DataFrame([k]).T.rename(columns={0: "value"}).to_excel(xw, sheet_name="tf_kpis")
        shipments_table(res).to_excel(xw, sheet_name="shipments", index=False)
    print(f"Written {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
