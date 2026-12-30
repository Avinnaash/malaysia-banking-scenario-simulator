# Malaysia Macroeconomic & Banking Scenario Simulator

[![Update data](https://github.com/Avinnaash/malaysia-banking-scenario-simulator/actions/workflows/update-data.yml/badge.svg)](https://github.com/Avinnaash/malaysia-banking-scenario-simulator/actions/workflows/update-data.yml)

Tests how shocks to growth, inflation, unemployment, interest rates, the ringgit and oil prices could affect Malaysian bank loan quality, loan growth and capital.

**Status:** data collected, checked and updated automatically. Models and dashboard are not built yet.

## Data

| Folder | Contents |
|---|---|
| `data/clean/` | Quarterly tables ready for modelling. Start with `Malaysia_Quarterly.csv` (2006Q1 to 2026Q3) |
| `data/raw/` | Source files exactly as downloaded |
| `data/manual/` | Figures entered by hand from published reports (none yet) |
| `data/sources.csv` | Download address, date, record count and SHA-256 checksum for each raw file |
| `data/status.json` | Date of the last successful check and the latest quarter for each variable |
| `data/update_log.csv` | One line for every check, passed or failed |
| `data/revisions.csv` | Every published value that later changed, with the old and new figures |

Definitions, methods and known issues are in [data/README.md](data/README.md). Source credits and reuse terms are in [data/ATTRIBUTION.md](data/ATTRIBUTION.md).

## Automatic updates

Every Monday, [a scheduled job](.github/workflows/update-data.yml) downloads the source files, checks them, and rebuilds the tables in `data/clean/`. A new quarter appears once all six macro inputs are out for it. Banking values are filled in as they are published.

Nothing is published unless every check passes. If one fails, the last good version stays in place and an issue titled "Data update needs attention" is opened. Unusual but possible values are held for a person to review. To approve them, run the **Update data** workflow by hand with *Publish values that were held for review* ticked.

To run it yourself, with Python 3.13:

```bash
pip install -r requirements.txt
python scripts/update_data.py            # download, check and rebuild
python scripts/update_data.py --offline  # rebuild from data/raw only
python -m pytest                         # run the tests
```

All data are public aggregate statistics. No customer or internal bank data are used.
