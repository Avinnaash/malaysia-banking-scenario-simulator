# Source credits and reuse terms

Each dataset stays under its publisher's own terms. If you reuse a file, please follow them. No publisher endorses this project.

| Source | Files in `raw/` | Terms |
|---|---|---|
| Source: Bank Negara Malaysia | `banking_*`, `loans_*`, `interest_rates_monthly`, `opr_decisions`, `FSI00`, `UEM00` | [Terms of Use for BNM Datasets](https://www.bnm.gov.my/terms-of-use-bnm-datasets). Data and information are subject to Terms of Use for BNM Datasets |
| Source: Bank Negara Malaysia, via data.gov.my | `exchange_rates_monthly` | As above |
| Source: Department of Statistics Malaysia | `gdp_qtr_real`, `lfs_qtr`, `cpi_2d_inflation` | [Creative Commons BY 4.0](https://creativecommons.org/licenses/by/4.0/) |
| Source: International Monetary Fund: [Financial Soundness Indicators (FSIC, FSIBSIS)](https://data.imf.org/Datasets/FSIC) and Labor Statistics (LS) | `IMF_MYS_*` | [IMF Copyright and Usage](https://www.imf.org/en/About/copyright-and-terms). Commercial reuse may need IMF permission |
| U.S. Energy Information Administration, Crude Oil Prices: Brent - Europe [MCOILBRENTEU], retrieved from [FRED](https://fred.stlouisfed.org/series/MCOILBRENTEU), Federal Reserve Bank of St. Louis | `MCOILBRENTEU` | Public domain, citation requested |
| Source: International Labour Organization, ILOSTAT | `ILOSTAT_*` | [Creative Commons BY 4.0](https://creativecommons.org/licenses/by/4.0/) |
| Source: Asian Development Bank, Asia Regional Integration Center | `ADB_Malaysia_GDP_2006_2015` | [ADB Terms of Use](https://www.adb.org/terms-use) |

Figures in `manual/bank_rakyat.csv` come from Bank Rakyat's published reports, RAM Ratings, The Edge Malaysia and Business Today. Each row names its source.

Files in `clean/` are transformed from these sources: monthly values are averaged or taken at quarter-end, IMF amounts are converted to RM millions, and ratios are calculated. See [README.md](README.md).
