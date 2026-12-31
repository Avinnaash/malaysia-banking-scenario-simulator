# Malaysia Macroeconomic & Banking Scenario Simulator

[![Update data](https://github.com/Avinnaash/malaysia-banking-scenario-simulator/actions/workflows/update-data.yml/badge.svg)](https://github.com/Avinnaash/malaysia-banking-scenario-simulator/actions/workflows/update-data.yml)

**[Open the simulator](https://avinnaash.github.io/malaysia-banking-scenario-simulator/)**

Move growth, inflation, unemployment, interest rates, the ringgit and oil prices, and see what could happen to Malaysian bank loan quality, loan growth and capital.

This is a what-if tool, not a forecast. The [Accuracy page](https://avinnaash.github.io/malaysia-banking-scenario-simulator/#accuracy) shows how the models performed on past data and how the results compare with Bank Negara Malaysia's own stress test.

## How it works

| Part | Where | Tools |
|---|---|---|
| Download and check data | `scripts/update_data.py` | pandas |
| Estimate and backtest models | `scripts/build_models.py` | PyMC, statsmodels, pandera |
| Scenario engine | `scripts/engine.py`, `site/engine.js` | Python and JavaScript versions, tested to match |
| Website | `site/` | HTML, JavaScript, Plotly.js |
| Glossary of terms | `site/glossary.pdf`, built by `scripts/build_glossary.py` | ReportLab |
| Offline version, not published | `offline/`, built by `scripts/build_offline.py` | One self-contained HTML file |
| Weekly update and hosting | `.github/workflows/` | GitHub Actions, GitHub Pages |

**Bad loans** respond to growth, unemployment and the OPR. Malaysian data since 2007 show almost no such link, partly because old bad loans were being cleared and because of repayment holidays during COVID-19. The default therefore uses published estimates for 26 advanced economies ([Nkusu 2011, IMF WP/11/161](https://www.imf.org/external/pubs/ft/wp/2011/wp11161.pdf)), with bad loans clearing at Malaysia's own pace. The Malaysian estimates can be selected instead.

**Loan growth** starts from its two-year average and responds to all six inputs, estimated by Bayesian regression on Malaysian data. **Capital** is an accounting calculation: extra bad loans, times the share lost, come off bank capital.

## Data

| Folder | Contents |
|---|---|
| `data/clean/` | Quarterly tables ready for modelling. Start with `Malaysia_Quarterly.csv` (2006Q1 to 2026Q3) |
| `data/raw/` | Source files exactly as downloaded |
| `data/manual/` | Figures entered by hand from published reports, used only by the [offline version](offline/README.md) |
| `data/sources.csv` | Download address, date, record count and SHA-256 checksum for each raw file |
| `data/status.json` | Date of the last successful check and the latest quarter for each variable |
| `data/update_log.csv` | One line for every check, passed or failed |
| `data/revisions.csv` | Every published value that later changed, with the old and new figures |

Definitions, methods and known issues are in [data/README.md](data/README.md). Source credits and reuse terms are in [data/ATTRIBUTION.md](data/ATTRIBUTION.md).

## Automatic updates

Every Monday, [a scheduled job](.github/workflows/update-data.yml) downloads the source files, checks them, rebuilds the tables in `data/clean/`, updates the models and republishes the site. The models are re-estimated only when the data change. A new quarter appears once all six macro inputs are out for it. Banking values are filled in as they are published.

Nothing is published unless every check passes. If one fails, the last good version stays in place and an issue titled "Data update needs attention" is opened. Unusual but possible values, and model results that move sharply, are held for a person to review. To approve them, run the **Update data and site** workflow by hand with *Publish values that were held for review* ticked.

To run it yourself, with Python 3.13:

```bash
pip install -r requirements.txt
python scripts/update_data.py            # download, check and rebuild
python scripts/update_data.py --offline  # rebuild from data/raw only
python scripts/build_models.py           # update the models and site figures
python -m http.server -d site            # view the site at localhost:8000
python -m pytest                         # run the tests
node --test tests/engine.test.mjs        # check the browser engine against Python
```

All data are public aggregate statistics. No customer or internal bank data are used. This is an independent project, not produced or endorsed by Bank Negara Malaysia or any bank.

Third-party files in `site/`: Plotly.js (MIT), Bricolage Grotesque and Public Sans (SIL Open Font License). Their licences sit beside them.
