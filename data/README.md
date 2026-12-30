# Data notes

Snapshot downloaded on 30 December 2026, except the ADB GDP file (14 December 2026).

`clean/Malaysia_Quarterly.csv` holds 83 calendar quarters, 2006Q1 to 2026Q3. `clean/Malaysia_Complete_13.csv` is the subset with all 13 fields present: 79 quarters, 2006Q4 to 2026Q2. Blanks mean the value is unavailable. Nothing is interpolated or forecast.

## Macro series

- `gdp_yoy_pct`: real GDP growth on the same quarter a year earlier. ADB ARIC for 2006 to 2015, DOSM from 2016.
- `cpi_yoy_pct`: mean of the three monthly DOSM headline inflation rates.
- `unemployment_pct`: IMF Labor Statistics for 2006 to 2009, DOSM from 2010. `clean/Unemployment_Comparison.csv` compares the sources.
- `opr_eoq_pct`: BNM overnight policy rate in force at quarter-end.
- `usd_myr_avg`: mean of the three monthly averages, in ringgit per US dollar.
- `brent_usd_bbl`: mean of the three monthly Brent spot prices (EIA via FRED).

## Banking series

From IMF Financial Soundness Indicators for deposit takers. Money values are in RM millions and ratios in percent.

- `npl_pct` = gross NPLs / gross loans.
- `car_pct` = regulatory capital / risk-weighted assets.
- `loan_growth_yoy_pct` = change in gross loans over four quarters. It starts in 2006Q4 because the first loan figure is 2005Q4.

`clean/Banking_Additional.csv` adds lending and deposit rates, profitability, provisions and other capital measures. `clean/BNM_by_sector.csv` and `clean/BNM_by_purpose.csv` hold quarter-end loans from 2021Q3 to 2026Q3, in RM. Do not add totals to their components, and do not combine the two breakdowns.

## Known issues

- **2026Q3 banking values are blank** because the IMF series ends at 2026Q2. BNM's monthly files in `raw/` already cover that quarter.
- **Capital ratios differ by source.** For 2025Q4 the IMF series gives 17.8% and BNM's monthly file 18.6%. For 2026Q2 they give 17.4% and 18.0%.
- **Break in 2011Q1.** The capital ratio falls from 17.5% to 14.3% in one quarter. The cause has not been confirmed.
- **Income and provisions are year-to-date totals.** Convert them to quarterly flows before modelling. Dividends are not observed.
- **Detailed sectors have no impaired-loan figures.** Only the total and main sectors do.
- **Coverage.** BNM's banking system data cover commercial, Islamic and investment banks. Bank Rakyat is a development financial institution and is not shown separately.
