# Methodology

## 1. Scope and purpose

The engine quantifies the transition risk that the EU Carbon Border Adjustment Mechanism (CBAM) imposes on a lender's exposures to non-EU producers of CBAM goods, and the financing opportunity created by the abatement that would neutralise it. It operates at borrower level and aggregates to portfolio level.

## 2. CBAM certificate obligation

Regulation (EU) 2023/956 requires the authorised declarant to surrender certificates equal to the embedded emissions of imported goods, adjusted for free allocation granted to EU producers (Art. 31) and for any carbon price effectively paid in the country of origin (Art. 9). The engine models the obligation per tonne of product as

```
chargeable_y   = max(0, E_embedded - B * CF_y)
certificates_y = chargeable_y * (1 - min(p_dom, P_y) / P_y)
cost_per_t_y   = certificates_y * P_y
```

* `E_embedded`: direct specific emissions, plus indirect emissions where they are in scope. Annex II of Regulation (EU) 2023/956, as amended by Regulation (EU) 2025/2083, lists iron and steel, aluminium, hydrogen and electricity as goods for which only direct emissions are calculated. Cement and fertilisers include indirect emissions. Electricity is expressed in tCO2e per MWh, not per tonne (Art. 6(2)).
* `B`: EU ETS product benchmark (Implementing Regulation (EU) 2021/447). The engine uses the 2021-2025 values as a proxy until the 2026-2030 benchmarks are adopted.
* `CF_y`: CBAM factor, the share of free allocation that remains in year y under Directive 2003/87/EC Art. 10a(1a): 97.5 % (2026), 95 %, 90 %, 77.5 %, 51.5 %, 39 %, 26.5 %, 14 %, 0 % (2034). The engine stores the complement, the phase-in share (1 − CF_y).
* `P_y`: certificate price. Under Art. 21 this equals the average closing price of EUA auctions in the preceding quarter; the official Q1 2026 price was EUR 75.36/t. Three forward paths are supplied (Low, Base, High). In the dashboard they are the defaults and can be overridden for the session from an editable table or a CSV (`year, low, base, high`). The preset table in `reference.py` is not rewritten.
* `p_dom`: domestic carbon price creditable under Art. 9. India's Carbon Credit Trading Scheme has no effective price yet; Türkiye's ETS pilot starts in 2026 with free allocation. Both default to zero.

Gross cost is `cost_per_t × EU export tonnes`. The cost borne by the exporter is gross cost × (1 − pass-through). Pass-through is a judgement input, defaulting to 30 % and overridable per borrower.

An optional demand-response term reduces volumes by `elasticity × percentage price uplift`.

## 3. Earnings restatement

```
EBITDA_y    = EBITDA_0 - borne_cost_y
ICR_y       = EBITDA_y / interest
Leverage_y  = Debt / EBITDA_y
```

## 4. Probability of default

```
logit(PD_y) = logit(PD_0) + k * (borne_cost_y / EBITDA_0) + penalty * 1[ICR_y < floor]
```

The monotone link from a sectoral cost shock to PD mirrors the structure of supervisory climate stress tests (ECB 2022 climate stress test; Bank of England CBES 2021), where transition costs enter borrower financials and are mapped to PD through a satellite model. `k` (default 2.5) and the ICR penalty (default 1.0 logit) are placeholders: calibrate them against the institution's own migration data by regressing historical rating migrations on EBITDA shocks of similar magnitude.

PD is floored at the baseline so that CBAM never improves credit quality in the risk view.

## 5. Loss given default

Carbon-intensive plant and equipment loses collateral value as the carbon cost it generates rises. Following the logic of the "climate multiplier" proposed in the Journal of BRSA Banking and Financial Markets (2024), LGD is lifted in proportion to the earnings shock and capped:

```
LGD_y = min(cap, LGD_0 + s * borne_cost_y / EBITDA_0)
```

## 6. Expected credit loss and staging

* 12-month ECL_y = PD_y × LGD_y × EAD.
* Lifetime ECL = Σ discounted survival-weighted marginal ECL over the remaining maturity.
* IFRS 9 stage 2 is assigned when PD_y / PD_0 ≥ SICR ratio (default 2.0) and PD_y − PD_0 ≥ absolute threshold (default 50 bps), or when restated EBITDA is negative.
* Rating migration is reported in notches on an indicative through-the-cycle scale.
* Capital at risk = EAD × risk weight × capital ratio, as a sizing reference only.

## 7. Transition finance

For each lever catalogued for the borrower's product the engine:

1. recomputes the certificate cost path with the post-lever intensities, from the lead-time year;
2. computes avoided gross cost per year and net benefit after the opex delta;
3. sizes the loan as unit capex × retrofit capacity;
4. reports NPV at the engine discount rate, simple payback, and the minimum DSCR of net benefit against an annuity on the capex;
5. re-runs the credit assessment with baseline intensity until `horizon_start + lead_time_years`, and the post-lever intensities from that year on. Lifetime ECL, and therefore the lender's ECL saving, uses that path, and only over the borrower's remaining maturity (the same window as the unlevered lifetime ECL). A lead time that ends after that window produces no ECL saving even though the 2034 PD, which sits at the end of the phase-in horizon, is lower. Applying the new intensities from 2026 would overstate the saving whenever the lead time is longer than zero. The 2034 PD still reflects the post-lever intensity when the lead time ends on or before 2034, which it does for every catalogued lever.

Capex and opex parameters are literature ranges (IEA technology roadmaps, GCCA, IAI, Mission Possible Partnership) suitable for a first structuring conversation, not engineering estimates.

## 7a. Climate multiplier (provision and collateral overlay)

For lenders without a PD satellite model, a single multiplier scales the provision and the collateral requirement:

```
CM_y        = min(cap, 1 + alpha * borne_cost_y / EBITDA_0)
provision_y = PD_0 * LGD_0 * EAD * CM_y
collateral  = EAD * coverage_ratio * CM_y ;  top-up = max(0, collateral - collateral_held)
```

The idea of reflecting CBAM in provisions and collateral comes from Tagtekin (2024), Journal of BRSA Banking and Financial Markets 18(2), 116-134. The formula above is this engine's own transparent implementation; the paper's full text was not available when this was written, so it does not reproduce the paper's method.

## 7b. Trade finance

The legal CBAM obligation sits with the EU authorised declarant, but the cost reaches the exporter through rebates, set-offs and renegotiation. Per shipment:

1. **Intensity used.** Verified declared intensity if verified; declared × (1 + buffer) if only pre-verified; otherwise the Commission default value × (1 + mark-up). The mark-up, from the chapeau of Annex I to Implementing Regulation (EU) 2026/1740, is 10 % (2026), 20 % (2027) and 30 % (2028 onwards) for cement, iron and steel, aluminium and hydrogen, and 1 % for fertilisers. Electricity has no mark-up: recital 4 of Implementing Regulation (EU) 2025/2621 and Annex IV point 4.1 of Regulation (EU) 2023/956 confine the mark-up to goods other than electricity.

   Default values are the Annex I **total emissions** column, before mark-up, loaded from `cbam_engine/data/commission_default_values.csv` (as of 6 August 2026). The file is a transcription of the European Commission informational workbook "Default values definitive period", version 2, which reproduces Annex I as replaced by Implementing Regulation (EU) 2026/1740. The workbook states that it is not legally binding and that the binding figures are those in the regulation. India CN 7207 12 10 (4.270), Egypt CN 3102 10 19 (1.390), India grey clinker CN 2523 10 00 90 (1.440) and Albania grey Portland cement CN 2523 29 00 (0.930) were checked against the consolidated EUR-Lex text. A blank country cell falls through to "Other countries and territories", which is why Türkiye cement (own cells are "–") uses the other-countries grey Portland total of 1.440. A CN code that is still missing stays an estimated route intensity × 1.50 and is flagged. Annex III electricity factors and Annex IV unknown-origin precursor defaults are not in the workbook and are not embedded. When a shipment does not name a CN code, the engine uses one representative code per product (7207 12 10 steel, 2523 10 00 90 clinker, 2523 29 00 other cement, 7601 unwrought aluminium, 2814 10 00 anhydrous ammonia, 3102 10 19 urea, 2804 10 00 hydrogen). An explicit `cn_code` column selects any other loaded row.
2. **Exposure.** `max(0, I - B * CF_y) * P_y * tonnes`, computed for the intensity used, for the default value, and at a stress price (default EUR 100/t) on the higher of the two. A domestic carbon price is credited only in the base case and only with proof of payment.
3. **Dilution.** `max(calculated, default-value exposure) * exporter share(clause) * (1 + buffer)`, capped at invoice value. Exporter shares by clause are judgement inputs (fixed price 30 %, verified adjustment 70 %, indexed or reconciled 100 %).
4. **Borrowing base.** Advance rate × (invoice − dilution) for exporter-side instruments.
5. **Funded reserve.** For import loans, 100-125 % of the estimated liability (verified exposure if verified, otherwise the higher of calculated and default).
6. **LC discrepancy risk.** High where an emissions report is a required LC document; the recommended control is to make it a condition precedent instead.
7. **Flags.** Unverified or pre-verified data, default value more than 25 % above declared (with the value of verification), dilution above 5 % of invoice, estimated default value, domestic carbon price awaiting proof.

Control logic follows practitioner guidance (cbam.engineer, "CBAM turns EU export finance into a carbon-adjusted credit decision", 2026).

## 8. Data sources for default intensities

| Product | Default routes | Primary sources |
|---|---|---|
| Steel | BF-BOF (global, India), coal DRI, gas DRI, scrap EAF | IEA Iron and Steel Technology Roadmap 2020; worldsteel indicators; Ministry of Steel (India) Greening the Steel Sector 2024 |
| Cement | OPC, Indian blended, clinker | GCCA Getting the Numbers Right; CMA |
| Aluminium | Primary prebake, Soderberg, secondary | International Aluminium Institute GHG data 2022 |
| Ammonia / urea | Gas SMR (global, India), coal gasification, blue | IEA Ammonia Technology Roadmap 2021; IFA benchmarking |
| Hydrogen | SMR, coal gasification, electrolysis | IEA Global Hydrogen Review |
| Electricity | Grid import; intensity must be supplied | Embedded emissions are tCO2e/MWh (Reg. (EU) 2023/956 Art. 6(2), Annex IV point 4.2). Only direct emissions (Annex II, as amended by Reg. (EU) 2025/2083). Free-allocation adjustment is zero (IR (EU) 2025/2620 Art. 1(2)). Country default factors are Annex III of IR (EU) 2025/2621 and are not copied here. |

Every default carries a confidence tag. Installation-level MRV data should replace defaults wherever available; the override columns exist for that purpose.

## 9. Known limitations

* No modelling of EU demand substitution, competitor response or domestic price pass-back unless the elasticity term is set.
* No treatment of CBAM scope extensions (downstream products, Art. 30 review).
* The 50-tonne de minimis is opt-in and off by default. Regulation (EU) 2025/2083 inserts Article 2a into Regulation (EU) 2023/956. Article 2a(1) exempts an importer whose net mass of CBAM goods in a calendar year does not cumulatively exceed the single mass-based threshold. Annex VII point 1 sets that threshold at 50 tonnes. Recital 3 and Article 2a(1) apply it across iron and steel, aluminium, fertilisers and cement together, not per consignment. Article 2a(2): once the importer exceeds the threshold, every good imported that year is in scope. Article 2a(4): the article does not apply to electricity or hydrogen. The engine screens a borrower on that borrower's own `eu_export_tonnes`, and a shipment ledger by summing eligible tonnes for the same counterparty and import year. That is a lender's proxy for the importer test, not a customs determination. ELI: http://data.europa.eu/eli/reg/2025/2083/oj and the consolidated text http://data.europa.eu/eli/reg/2023/956/2025-10-20.
* Annex III electricity emission factors and Annex IV defaults for precursors of unknown origin are not loaded. An electricity exposure without a user-supplied tCO2e/MWh intensity is rejected rather than given an invented factor.
* Single-year balance-sheet snapshot: EBITDA growth, refinancing and hedging are outside the model.
* Parameters k and s are not calibrated; results are directional until the lender supplies its own migration history.
