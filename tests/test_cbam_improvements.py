"""Tests for the approved CBAM-1 to CBAM-7 behaviour changes."""
from pathlib import Path

import pytest

from cbam_engine import Assumptions, Borrower, assess_borrower, year_cost, evaluate_lever
from cbam_engine.cli import main
from cbam_engine.reference import DE_MINIMIS_TONNES, Lever, PRICE_SCENARIOS, PRODUCTS
from cbam_engine.trade_finance import (
    DEFAULT_AS_OF, Shipment, TFAssumptions, assess_shipment, default_markup, default_value,
    lookup_published, published_default_count, run_shipments,
)

ROOT = Path(__file__).resolve().parents[1]
LOANBOOK = ROOT / "sample_data" / "loanbook_sample.csv"
SHIPMENTS = ROOT / "sample_data" / "shipments_sample.csv"


def make(**kw) -> Borrower:
    base = dict(borrower_id="T1", name="Test Steel", country="IN", product="steel",
                route="bf_bof_india", eu_export_tonnes=100000, revenue_eur=100e6, ebitda_eur=15e6,
                interest_expense_eur=4e6, total_debt_eur=50e6, ead_eur=20e6, pd_baseline=0.02,
                lgd_baseline=0.45, pass_through_rate=0.0, maturity_years=5)
    base.update(kw)
    return Borrower(**base)


def ship(**kw) -> Shipment:
    base = dict(shipment_id="S1", borrower_id="B1", counterparty="EU Buyer",
                instrument="receivables_discounting", product="steel", route="bf_bof_india",
                country="IN", tonnes=10000, invoice_value_eur=5.5e6, import_year=2028,
                declared_intensity=2.55, verification_status="verified",
                contract_clause="indexed_certificate", advance_rate=0.8)
    base.update(kw)
    return Shipment(**base)


def _lever(lead: int) -> Lever:
    return Lever("t_scrap", "steel", "Test scrap switch", 0.30, 0.0, 100.0, 0.0, lead, "test")


def test_published_table_matches_checked_annex_rows():
    assert DEFAULT_AS_OF == "2026-08-06"
    assert published_default_count() > 5000
    # Checked against the consolidated EUR-Lex text of IR (EU) 2025/2621 as amended.
    assert lookup_published("IN", "7207 12 10").total == pytest.approx(4.270)
    assert lookup_published("EG", "3102 10 19").total == pytest.approx(1.390)
    assert lookup_published("IN", "2523 10 00 90").total == pytest.approx(1.440)
    assert lookup_published("AL", "2523 29 00").total == pytest.approx(0.930)
    # Same workbook, same columns, for rows past the truncated EUR-Lex extract.
    assert lookup_published("AE", "7601").total == pytest.approx(1.870)
    assert lookup_published("OTHER", "2523 29 00").total == pytest.approx(1.440)
    assert default_markup("electricity", 2030) == 0.0


def test_lead_time_keeps_early_pd_at_baseline():
    b = make()
    a = Assumptions()
    base = assess_borrower(b, a)
    delayed = evaluate_lever(b, a, _lever(3))
    immediate = evaluate_lever(b, a, _lever(0))
    start = a.horizon_start + 3
    for i, credit in enumerate(base.credit):
        if credit.year < start:
            assert delayed.pd_after_by_year[i] == pytest.approx(credit.pd_adj)
            assert delayed.avoided_cost_by_year[i] == 0.0
        else:
            assert delayed.pd_after_by_year[i] < credit.pd_adj
            assert delayed.avoided_cost_by_year[i] > 0
    # 2034 is after both lead times, so the end-point PD matches an immediate retrofit.
    assert delayed.pd_2034_after == pytest.approx(immediate.pd_2034_after)
    assert delayed.pd_2034_after < delayed.pd_2034_before
    # Lifetime ECL covers the pre-lead years, so the lender's saving is smaller.
    assert delayed.ecl_saving_for_lender < immediate.ecl_saving_for_lender
    assert immediate.ecl_saving_for_lender > 0


def test_price_override_replaces_the_preset_for_that_run_only():
    b = make()
    preset = year_cost(b, Assumptions(price_scenario="base"), 2034).eua_price
    assert preset == pytest.approx(PRICE_SCENARIOS["base"].path[2034])
    overridden = year_cost(
        b, Assumptions(price_scenario="base", price_path_override={y: 200.0 for y in range(2026, 2035)}),
        2034,
    )
    assert overridden.eua_price == pytest.approx(200.0)
    assert overridden.gross_cost > year_cost(b, Assumptions(price_scenario="base"), 2034).gross_cost
    # The preset table itself is unchanged.
    assert PRICE_SCENARIOS["base"].path[2034] == pytest.approx(preset)


def test_de_minimis_is_opt_in_and_excludes_hydrogen_and_electricity():
    small = make(eu_export_tonnes=DE_MINIMIS_TONNES)
    on = Assumptions(apply_de_minimis=True)
    off = Assumptions(apply_de_minimis=False)
    assert year_cost(small, off, 2034).gross_cost > 0
    assert year_cost(small, on, 2034).gross_cost == 0.0
    assert year_cost(make(eu_export_tonnes=DE_MINIMIS_TONNES + 1), on, 2034).gross_cost > 0
    hydrogen = make(product="hydrogen", route="smr", eu_export_tonnes=10)
    assert year_cost(hydrogen, on, 2034).gross_cost > 0
    power = make(product="electricity", route="grid", eu_export_tonnes=10,
                 direct_intensity_override=0.7)
    assert not power.validate()
    assert year_cost(power, on, 2034).gross_cost > 0
    assert PRODUCTS["electricity"].unit == "MWh"
    assert PRODUCTS["electricity"].benchmark_tco2_per_t == 0.0
    assert PRODUCTS["electricity"].indirect_in_scope is False


def test_de_minimis_aggregates_shipments_by_importer_and_year():
    a = TFAssumptions(apply_de_minimis=True)
    left = ship(shipment_id="A", counterparty="Same", tonnes=30, import_year=2028)
    right = ship(shipment_id="B", counterparty="Same", tonnes=30, import_year=2028)
    separate = ship(shipment_id="C", counterparty="Other", tonnes=30, import_year=2028)
    hydrogen = ship(shipment_id="H", product="hydrogen", route="smr", tonnes=10,
                    declared_intensity=9.0, counterparty="Same", import_year=2028)
    results = {r.shipment.shipment_id: r for r in run_shipments([left, right, separate, hydrogen], a)}
    assert results["A"].exposure_declared > 0  # 60 t combined, over the threshold
    assert results["B"].exposure_declared > 0
    assert results["C"].exposure_declared == 0.0
    assert any("De minimis" in f for f in results["C"].flags)
    assert results["H"].exposure_declared > 0
    alone = assess_shipment(ship(tonnes=40), a)
    assert alone.exposure_declared == 0.0
    assert assess_shipment(ship(tonnes=40), TFAssumptions()).exposure_declared > 0


def test_trade_finance_cli_and_template(tmp_path, capsys):
    out = tmp_path / "tf.xlsx"
    assert main(["trade-finance", str(SHIPMENTS), "--out", str(out)]) == 0
    assert out.exists()
    assert main(["template", "--shipments"]) == 0
    text = capsys.readouterr().out
    assert "shipment_id" in text and "cn_code" in text
    assert main(["run", str(LOANBOOK), "--out", str(tmp_path / "loan.xlsx")]) == 0


def test_electricity_shipment_needs_an_intensity():
    bare = ship(product="electricity", route="grid", declared_intensity=None, tonnes=100)
    assert bare.validate()
    priced = ship(product="electricity", route="grid", declared_intensity=0.5, tonnes=100,
                  verification_status="verified")
    assert not priced.validate()
    result = assess_shipment(priced, TFAssumptions())
    assert result.default_markup == 0.0
    assert result.exposure_declared > 0
    value, prov = default_value("electricity", "IN", "grid")
    assert prov.startswith("estimated")
    assert value == 0.0
