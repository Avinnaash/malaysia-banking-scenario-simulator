# Bank Rakyat figures

`bank_rakyat.csv` is entered by hand from published reports. It is not updated automatically.

- `group_impaired_pct` is the Group's gross impaired financing ratio. Capital ratios are for the Bank, after dividends where the report gives both. The FY2025 row is the Group's, rounded, as reported in the press.
- Bank Rakyat reports capital on the Basel I basis. It cannot be compared directly with the national ratio, which is on Basel III.
- **To confirm:** the figures from Bank Rakyat's reports were read from search-engine copies of the PDFs, because the original links returned "not found" on 31 December 2026. Page numbers are therefore not recorded. Please check them against the reports before relying on them.

To add a quarter, add a row and run `python scripts/build_models.py --force`.
