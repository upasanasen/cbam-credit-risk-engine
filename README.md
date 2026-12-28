# PIGOU — Pricing Imports, GHG Obligations & Underwriting Engine

[![Open in Streamlit](https://static.streamlit.io/badges/streamlit_badge_black_white.svg)](https://cbam-credit-risk-engine.streamlit.app/)

**Live demo:** https://cbam-credit-risk-engine.streamlit.app/

Translates the EU Carbon Border Adjustment Mechanism (CBAM) into lender metrics for non-EU exporters: certificate cost paths 2026 to 2034, restated EBITDA and interest cover, probability of default, loss given default, expected credit loss, IFRS 9 staging, and the size and bankability of the decarbonisation loan that would remove the drag.

Built for banks in exporting economies (India, Türkiye, Gulf, North Africa, Ukraine) whose steel, cement, aluminium, fertiliser, hydrogen and electricity borrowers sell into the EU, and for EU institutions embedding ESG factors into credit underwriting under the EBA Guidelines on the management of ESG risks (EBA/GL/2025/01, applicable from 11 January 2026).

## What it does

| Layer | Output |
|---|---|
| CBAM cost | Chargeable intensity above the EU benchmark, certificates per tonne, gross cost, cost borne after pass-through, cost / EBITDA, per year under Low, Base and High EUA price paths |
| Credit | PD (logit shift on the earnings shock), LGD (stranded-collateral haircut), 12-month and lifetime ECL, rating migration in notches, IFRS 9 stage 1 or 2, capital at risk |
| Portfolio | EAD-weighted PD, ECL uplift in bps of EAD, stage-2 share, sector table, scenario and pass-through sensitivities, Excel export |
| Climate multiplier | Model-light overlay for lenders without a PD satellite model: provision and collateral requirement scaled by 1 + α × borne CBAM cost / EBITDA, with collateral top-up per borrower |
| Trade finance | Shipment-level carbon ledger for receivables discounting, supplier-side SCF, LCs, pre-export and import loans: exposure on declared vs default values (with statutory mark-ups), dilution by contract carbon clause, carbon-adjusted borrowing base, funded certificate reserves, LC discrepancy risk, early-warning flags, value of verification |
| Transition finance | For each catalogued lever: capex, avoided certificate cost, NPV, payback, DSCR against an annuity, post-lever PD and the lender's ECL saving |

## Quick start

```bash
pip install -r requirements.txt
pytest -q                                 # works from the repo root; pyproject sets pythonpath
pip install -e .                          # optional: install the package
streamlit run app.py                      # interactive dashboard
python -m cbam_engine run sample_data/loanbook_sample.csv --scenario base --out results.xlsx
python -m cbam_engine template > my_loanbook.csv
python -m cbam_engine trade-finance sample_data/shipments_sample.csv --out tf.xlsx
python -m cbam_engine template --shipments > my_shipments.csv
```

`pytest -q` does not depend on the current directory for the sample files: tests and `app.py` resolve `sample_data/` from their own file paths. Add `--de-minimis` to `run` or `trade-finance` to turn on the 50-tonne screen; it is off unless you ask.

## Loan-book schema

Required columns: `borrower_id, name, country, product, route, eu_export_tonnes, revenue_eur, ebitda_eur, interest_expense_eur, total_debt_eur, ead_eur, pd_baseline, lgd_baseline`.

Optional: `collateral_value_eur, maturity_years, direct_intensity_override, indirect_intensity_override, pass_through_rate, domestic_carbon_price_override, rating_internal, sector_note`.

`product` is one of `steel, cement, aluminium, ammonia, urea, hydrogen, electricity`; `route` is a production route listed in `cbam_engine/reference.py` (for example `bf_bof_india`, `scrap_eaf`, `blended_india`, `primary_prebake`, `smr_india`, `grid`). Supply verified installation intensities through the override columns whenever MRV data exists; route defaults are sectoral literature values. For `electricity`, `eu_export_tonnes` is megawatt-hours and `direct_intensity_override` is required, in tCO2e/MWh. The engine does not embed Annex III country factors.

## Shipment-ledger schema (trade finance)

`shipment_id, borrower_id, counterparty, instrument, product, route, country, tonnes, invoice_value_eur, import_year, declared_intensity, verification_status, contract_clause, advance_rate, tenor_days, lc_requires_emissions_doc, domestic_carbon_price_paid, cn_code`

`cn_code` is optional. When it is omitted the engine uses one representative CN code per product (see `docs/methodology.md`). For electricity, `declared_intensity` is required, in tCO2e/MWh, and `tonnes` is megawatt-hours.

* `instrument`: `receivables_discounting`, `scf_supplier`, `letter_of_credit`, `pre_export`, `import_loan`
* `verification_status`: `verified`, `pre_verified`, `none`
* `contract_clause`: `fixed_price`, `indexed_certificate`, `verified_adjustment`, `retro_reconcile`, `ddp_exporter_declarant`

## Regulatory anchors

* Regulation (EU) 2023/956: definitive period from 1 January 2026; certificate obligation (Art. 22); deduction for carbon price paid abroad (Art. 9); certificate price equals the previous quarter's average EUA auction price (Art. 21); first annual declaration for 2026 imports due 30 September 2027.
* Directive 2003/87/EC Art. 10a(1a): free-allocation phase-out 2026 to 2034, CBAM factor (share of free allocation remaining) of 97.5 %, 95 %, 90 %, 77.5 %, 51.5 %, 39 %, 26.5 %, 14 %, 0 %; the engine reports its complement as the phase-in share.
* Implementing Regulation (EU) 2021/447: product benchmarks used as the free-allocation proxy.
* Implementing Regulation (EU) 2025/2621 (default values), as corrected by Implementing Regulation (EU) 2026/1740, which replaced Annex I. The engine loads the Annex I total-emissions column from `cbam_engine/data/commission_default_values.csv`, as of 6 August 2026, transcribed from the Commission's informational workbook (version 2). Mark-ups, applied by the engine, are 10 % (2026), 20 % (2027) and 30 % from 2028 for cement, iron and steel, aluminium and hydrogen, and 1 % for fertilisers. Electricity has no mark-up. A blank country cell uses "Other countries and territories" (Türkiye cement grey Portland stays 1.440 for that reason). India semi-finished steel CN 7207 12 10 stays 4.270, UAE unwrought aluminium CN 7601 stays 1.870, and Egypt urea CN 3102 10 19 stays 1.390. Rows with no Annex I total stay flagged as estimated. Annex III electricity factors are not embedded.
* Regulation (EU) 2025/2083 (CBAM simplification): 50-tonne annual de minimis per importer, cumulative across iron and steel, aluminium, fertilisers and cement, and not applicable to hydrogen or electricity (Art. 2a and Annex VII). The engine's switch is opt-in and defaults to off.
* EBA/GL/2025/01: ESG factors in credit underwriting, risk classification and portfolio management.

## Structure

```
cbam_engine/
  reference.py    phase-in schedule, benchmarks, route intensities, price scenarios, levers, rating scale
  models.py       Borrower and Assumptions dataclasses
  cbam_cost.py    certificate obligation and cost path
  credit.py       PD, LGD, ECL, staging, borrower assessment
  opportunity.py  decarbonisation lever evaluation and loan sizing
  trade_finance.py  shipment ledger, default values and mark-ups, borrowing base, reserves, flags
  data/commission_default_values.csv  Annex I totals, as of 6 August 2026
  portfolio.py    loan-book I/O, aggregation, scenario comparison
  cli.py          command line entry point (`run`, `template`, `trade-finance`)
app.py            Streamlit dashboard
sample_data/      synthetic 17-borrower loan book and 12-shipment trade ledger
docs/methodology.md
tests/
```

## Limitations

Route intensities are indicative; benchmarks for 2026 to 2030 await Commission adoption and the engine still uses the 2021-2025 proxy; the PD elasticity and LGD sensitivity are placeholders to be calibrated against the lender's migration history; pass-through is a judgement input; second-round demand effects are off unless the elasticity slider is set. The de minimis switch is a screening proxy for the importer-level test, not a customs calculation. The engine is decision support for credit and sustainability teams, not a regulatory capital model.

## Licence

MIT.
