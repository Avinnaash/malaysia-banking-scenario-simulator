# Data notes

The tables are rebuilt by `scripts/update_data.py`. See `status.json` for the last successful check and `sources.csv` for each file's download date.

`clean/Malaysia_Quarterly.csv` starts in 2006Q1 and ends at the latest quarter with all six macro inputs. `clean/Malaysia_Complete_13.csv` is the subset with all 13 variables present, starting in 2006Q4. Blanks mean the value is unavailable. Nothing is interpolated or forecast.

## Macro series

- `gdp_yoy_pct`: real GDP growth on the same quarter a year earlier. ADB ARIC for 2006 to 2015, DOSM from 2016.
- `cpi_yoy_pct`: mean of the three monthly DOSM headline inflation rates.
- `unemployment_pct`: IMF Labor Statistics for 2006 to 2009, DOSM from 2010. `clean/Unemployment_Comparison.csv` compares the sources as they stood in December 2026 and is not updated.
- `opr_eoq_pct`: BNM overnight policy rate in force at quarter-end.
- `usd_myr_avg`: mean of the three monthly averages, in ringgit per US dollar.
- `brent_usd_bbl`: mean of the three monthly Brent spot prices (EIA via FRED).

## Banking series

Money values are in RM millions and ratios in percent.

- **Loans and NPLs:** IMF Financial Soundness Indicators for deposit takers. The IMF publishes later, so the newest quarters use BNM's banking system total until the IMF figure arrives. The two matched to within 0.03% from 2021Q3 to 2026Q2.
- **Capital:** IMF to 2012Q4, then BNM's monthly file from 2013Q1.
- `loans_source` and `capital_source` show which one each quarter uses.
- `npl_pct` = gross NPLs / gross loans.
- `car_pct` = regulatory capital / risk-weighted assets.
- `loan_growth_yoy_pct` = change in gross loans over four quarters. It starts in 2006Q4 because the first loan figure is 2005Q4.

`clean/Banking_Additional.csv` adds lending and deposit rates, profitability and provisions, plus CET1 and Tier 1 ratios on the same capital basis as above. `clean/BNM_by_sector.csv` and `clean/BNM_by_purpose.csv` hold quarter-end loans from 2021Q3, in RM. Do not add totals to their components, and do not combine the two breakdowns.

## Known issues

- **IMF and BNM capital figures differ in some quarters.** For 2025Q4 the IMF ratio is 17.8% and BNM's 18.6%. For 2026Q2 they are 17.4% and 18.0%. The tables use BNM. In most other quarters since 2013 they agree to within 0.1 points.
- **Break in 2011Q1.** The capital ratio falls from 17.5% to 14.3% in one quarter. The cause has not been confirmed.
- **Income and provisions are year-to-date totals.** Convert them to quarterly flows before modelling. Dividends are not observed.
- **Detailed sectors have no impaired-loan figures.** Only the total and main sectors do.
- **Coverage.** BNM's banking system data cover commercial, Islamic and investment banks. Bank Rakyat is a development financial institution, so its own figures are kept separately in `manual/bank_rakyat.csv`.
- **Files not updated.** The ADB, ILO and IMF Labor Statistics files cover closed historical periods, so the job does not download them again.
