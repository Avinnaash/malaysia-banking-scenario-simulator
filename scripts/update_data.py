"""Download the source files, check them, and rebuild the clean tables.

    python scripts/update_data.py                   download, check, publish
    python scripts/update_data.py --offline         rebuild from data/raw only
    python scripts/update_data.py --accept-unusual  publish values held for review

Nothing in data/raw or data/clean changes unless every check passes. Each run,
good or bad, adds one line to data/update_log.csv.
"""
import argparse
import csv
import datetime as dt
import hashlib
import io
import json
import shutil
import sys
import tempfile
import time
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
START = pd.Period("2006Q1", freq="Q")
BNM_CAPITAL_FROM = pd.Period("2013Q1", freq="Q")
USER_AGENT = "malaysia-banking-scenario-simulator (github.com/Avinnaash)"

BNM = "https://data.bnm.gov.my/dataset/"
IMF = "https://api.imf.org/external/sdmx/3.0/data/dataflow/IMF.STA/"
# file: (address, columns that must be present, needed for the clean tables)
SOURCES = {
    "opr_decisions.csv": (BNM + "opr_decisions.csv", ["date", "opr"], True),
    "banking_capital_monthly.csv": (
        BNM + "banking_capital_monthly.csv",
        ["date", "institution", "cet1_capital", "tier1_capital", "total_capital",
         "risk_weighted_assets", "total_capital_ratio"], True),
    "loans_sector_monthly.csv": (
        BNM + "loans_sector_monthly.csv?download=1",
        ["date", "institution", "sector", "sector_level", "outstanding", "impaired"], True),
    "loans_purpose_monthly.csv": (
        BNM + "loans_purpose_monthly.csv",
        ["date", "institution", "purpose", "purpose_level", "outstanding", "impaired"], True),
    "interest_rates_monthly.csv": (
        BNM + "interest_rates_monthly.csv", ["date", "institution", "rate", "value"], True),
    "gdp_qtr_real.csv": (
        "https://storage.dosm.gov.my/gdp/gdp_qtr_real.csv", ["series", "date", "value"], True),
    "lfs_qtr.csv": ("https://storage.dosm.gov.my/labour/lfs_qtr.csv", ["date", "u_rate"], True),
    "cpi_2d_inflation.csv": (
        "https://storage.dosm.gov.my/cpi/cpi_2d_inflation.csv",
        ["date", "division", "inflation_yoy"], True),
    "exchange_rates_monthly.csv": (
        "https://storage.data.gov.my/finsector/exr/monthly.csv", ["date", "indicator", "USD"], True),
    "MCOILBRENTEU.csv": (
        "https://fred.stlouisfed.org/graph/fredgraph.csv?id=MCOILBRENTEU", ["MCOILBRENTEU"], True),
    "IMF_MYS_FSIC.xml": (IMF + "FSIC/~/MYS", None, True),
    "IMF_MYS_FSIBSIS.xml": (IMF + "FSIBSIS/~/MYS?format=csvfile", None, True),
    # Kept up to date, but the clean tables do not use them yet.
    "loans_mfrs9_monthly.csv": (BNM + "loans_mfrs9_monthly.csv", ["date", "stage", "loans"], False),
    "banking_balance_sheet_monthly.csv": (
        BNM + "banking_balance_sheet_monthly.csv", ["date", "item", "value"], False),
    "FSI00.csv": ("https://data.bnm.gov.my/file/nsdp/FSI00.csv",
                  ["INDICATOR", "TIME_PERIOD", "OBS_VALUE"], False),
    "UEM00.csv": ("https://data.bnm.gov.my/file/nsdp/UEM00.csv",
                  ["INDICATOR", "TIME_PERIOD", "OBS_VALUE"], False),
}
# Cover closed historical periods, so they are not downloaded again.
STATIC = ["ADB_Malaysia_GDP_2006_2015.csv", "IMF_MYS_LS.xml"]

MACRO = ["gdp_yoy_pct", "cpi_yoy_pct", "unemployment_pct", "opr_eoq_pct",
         "usd_myr_avg", "brent_usd_bbl"]
CORE = MACRO + ["npl_pct", "gross_loans_rm_mn", "gross_npl_rm_mn", "car_pct",
                "reg_capital_rm_mn", "rwa_rm_mn", "loan_growth_yoy_pct"]
# Outside these limits a value is almost certainly an error.
LIMITS = {
    "gdp_yoy_pct": (-25, 25), "cpi_yoy_pct": (-5, 15), "unemployment_pct": (1, 12),
    "opr_eoq_pct": (0, 10), "usd_myr_avg": (2, 8), "brent_usd_bbl": (5, 250),
    "npl_pct": (0.3, 20), "car_pct": (8, 30), "loan_growth_yoy_pct": (-15, 30),
}
# A larger move than this in one quarter, or a larger revision to a published
# value, is held for a person to look at. (move, revision)
REVIEW = {
    "gdp_yoy_pct": (8, 1.5), "cpi_yoy_pct": (3, 0.5), "unemployment_pct": (1, 0.5),
    "opr_eoq_pct": (1, 0.01), "usd_myr_avg": (0.6, 0.05), "brent_usd_bbl": (45, 3),
    "npl_pct": (0.5, 0.2), "car_pct": (1.75, 0.75), "loan_growth_yoy_pct": (4, 1),
}


class CheckFailed(Exception):
    """The update must not be published."""


# ---------------------------------------------------------------- download

def download(url, tries=3):
    for attempt in range(1, tries + 1):
        try:
            headers = {"User-Agent": USER_AGENT}
            if url.startswith(IMF):
                headers["Accept"] = "application/xml"  # the IMF sends JSON otherwise
            request = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(request, timeout=120) as reply:
                return reply.read()
        except Exception:
            if attempt == tries:
                raise
            time.sleep(15 * attempt)


def read_csv(path):
    return pd.read_csv(path, encoding="utf-8-sig")


def date_column(frame):
    for name in ("date", "TIME_PERIOD", "observation_date", "DATE"):
        if name in frame.columns:
            return name
    raise CheckFailed(f"no date column among {list(frame.columns)[:6]}")


def check_file(name, new, old, columns):
    """Compare a downloaded file with the copy already held."""
    if new.stat().st_size == 0:
        raise CheckFailed(f"{name}: the download is empty")
    head = new.read_bytes()[:300].lstrip().lower()
    if head.startswith((b"<!doctype html", b"<html")):
        raise CheckFailed(f"{name}: got a web page instead of data")
    if columns is None:
        try:
            size, held = (sum(1 for _ in observations(p)) for p in (new, old))
        except ET.ParseError as error:
            raise CheckFailed(f"{name}: not readable as XML ({error})")
    else:
        try:
            frame = read_csv(new)
        except Exception as error:
            raise CheckFailed(f"{name}: not readable as CSV ({error})")
        missing = [c for c in columns if c not in frame.columns]
        if missing:
            raise CheckFailed(f"{name}: missing columns {missing}")
        previous = read_csv(old)
        latest, held_latest = (str(f[date_column(f)].max()) for f in (frame, previous))
        if latest < held_latest:
            raise CheckFailed(f"{name}: ends {latest}, but the held copy ends {held_latest}")
        size, held = len(frame), len(previous)
    if size < 0.97 * held:
        raise CheckFailed(f"{name}: only {size} records, down from {held}")


def differs(new, old):
    """IMF files carry a new timestamp every time, so compare their values."""
    if new.suffix == ".xml":
        return list(observations(new)) != list(observations(old))
    return new.read_bytes() != old.read_bytes()


# ---------------------------------------------------------------- build

def quarter(dates):
    return pd.PeriodIndex(pd.to_datetime(dates), freq="Q")


def full_quarter_mean(dates, values):
    """Mean of the three months. Quarters with a missing month are left out."""
    values = pd.Series(pd.to_numeric(values, errors="coerce").to_numpy(), quarter(dates))
    groups = values.groupby(level=0)
    return groups.mean()[groups.count() == 3]


def quarter_end(frame):
    """Rows for March, June, September and December."""
    return frame[pd.to_datetime(frame["date"]).dt.month % 3 == 0]


def observations(path):
    for series in ET.parse(path).getroot().iter():
        if series.tag.rsplit("}", 1)[-1] == "Series":
            for obs in series:
                yield series.attrib, obs.attrib


def imf_quarterly(path, wanted, **attributes):
    """{column: (indicator, divisor)} -> frame indexed by quarter."""
    names = {indicator: (column, divisor) for column, (indicator, divisor) in wanted.items()}
    out = {column: {} for column in wanted}
    for series, obs in observations(path):
        if series.get("FREQUENCY") != "Q" or series.get("INDICATOR") not in names:
            continue
        if any(series.get(k) != v for k, v in attributes.items()):
            continue
        if obs.get("OBS_VALUE") in (None, "", "NaN"):
            continue
        column, divisor = names[series["INDICATOR"]]
        period = pd.Period(obs["TIME_PERIOD"].replace("-", ""), freq="Q")
        out[column][period] = float(obs["OBS_VALUE"]) / divisor
    empty = [c for c, v in out.items() if not v]
    if empty:
        raise CheckFailed(f"{path.name}: no quarterly data for {empty}")
    return pd.DataFrame({c: pd.Series(v) for c, v in out.items()}).sort_index()


def build_macro(raw):
    adb = read_csv(raw / "ADB_Malaysia_GDP_2006_2015.csv")
    adb = pd.Series(adb["real_growth_yoy_pct"].to_numpy(), pd.PeriodIndex(adb["quarter"], freq="Q"))
    gdp = read_csv(raw / "gdp_qtr_real.csv")
    gdp = gdp[gdp["series"] == "growth_yoy"].dropna(subset=["value"])
    gdp = pd.Series(gdp["value"].to_numpy(), quarter(gdp["date"]))
    gdp = pd.concat([adb, gdp[gdp.index > adb.index.max()]])

    cpi = read_csv(raw / "cpi_2d_inflation.csv")
    cpi = cpi[cpi["division"] == "overall"]

    dosm = read_csv(raw / "lfs_qtr.csv").dropna(subset=["u_rate"])
    dosm = pd.Series(dosm["u_rate"].to_numpy(), quarter(dosm["date"]))
    early = imf_quarterly(raw / "IMF_MYS_LS.xml", {"u": ("U", 1)}, TYPE_OF_TRANSFORMATION="PT")["u"]
    unemployment = pd.concat([early[early.index < dosm.index.min()], dosm])

    fx = read_csv(raw / "exchange_rates_monthly.csv")
    fx = fx[fx["indicator"] == "avg"]
    brent = read_csv(raw / "MCOILBRENTEU.csv")

    macro = pd.DataFrame({
        "gdp_yoy_pct": gdp,
        "cpi_yoy_pct": full_quarter_mean(cpi["date"], cpi["inflation_yoy"]).round(6),
        "unemployment_pct": unemployment.round(6),
        "usd_myr_avg": full_quarter_mean(fx["date"], fx["USD"]).round(7),
        "brent_usd_bbl": full_quarter_mean(brent[date_column(brent)], brent["MCOILBRENTEU"]).round(6),
    }).sort_index()
    # The table ends at the last quarter with every macro input.
    complete = macro.dropna().index
    if not len(complete):
        raise CheckFailed("no quarter has every macro input")
    macro = macro.reindex(pd.period_range(START, complete.max(), freq="Q"))

    opr = read_csv(raw / "opr_decisions.csv")
    opr = pd.Series(opr["opr"].to_numpy(), pd.to_datetime(opr["date"])).sort_index()
    macro["opr_eoq_pct"] = [opr[:q.end_time].iloc[-1] for q in macro.index]
    return macro[MACRO]


def bnm_capital(raw):
    capital = read_csv(raw / "banking_capital_monthly.csv")
    capital = quarter_end(capital[capital["institution"] == "banking_system"])
    capital = capital.set_index(quarter(capital["date"]))
    capital = capital[capital.index >= BNM_CAPITAL_FROM]
    if capital.index.has_duplicates:
        raise CheckFailed("banking_capital_monthly.csv: repeated months")
    calculated = 100 * capital["total_capital"] / capital["risk_weighted_assets"]
    if (calculated - capital["total_capital_ratio"]).abs().max() > 0.11:
        raise CheckFailed("banking_capital_monthly.csv: ratio does not match capital / RWA")
    return capital


def build_main(raw):
    table = build_macro(raw)
    imf = imf_quarterly(raw / "IMF_MYS_FSIC.xml", {
        "loans": ("FSI131_TGF4_XDC", 1e6), "npl": ("AQ12_NPF4_XDC", 1e6),
        "capital": ("FSI688_TREGK_XDC", 1e6), "rwa": ("FSI688_RWA_XDC", 1e6),
    }, SECTOR="S12CFSI")

    # Loans and NPLs: IMF, then BNM's banking system total until the IMF catches up.
    total = read_csv(raw / "loans_sector_monthly.csv")
    total = total[(total["institution"] == "banking_system") & (total["sector"] == "total")]
    total = quarter_end(total)
    total = total.set_index(quarter(total["date"]))[["outstanding", "impaired"]] / 1e6
    both = imf.join(total, how="inner").dropna()
    for ours, theirs in (("loans", "outstanding"), ("npl", "impaired")):
        gap = (100 * (both[theirs] / both[ours] - 1)).abs().iloc[-4:].max()
        if gap > 0.5:
            raise CheckFailed(f"IMF and BNM {ours} differ by {gap:.2f}% in recent quarters")
    later = total[total.index > imf["loans"].dropna().index.max()]
    loans = pd.concat([imf["loans"].dropna(), later["outstanding"]])
    npl = pd.concat([imf["npl"].dropna(), later["impaired"]])

    # Capital: IMF before 2013, BNM from then on.
    bnm = bnm_capital(raw)
    early = imf[imf.index < BNM_CAPITAL_FROM]
    capital = pd.concat([early["capital"], bnm["total_capital"] / 1e6])
    rwa = pd.concat([early["rwa"], bnm["risk_weighted_assets"] / 1e6])

    q = table.index
    table["npl_pct"] = (100 * npl / loans).reindex(q).round(9)
    table["gross_loans_rm_mn"] = loans.reindex(q).round(6)
    table["gross_npl_rm_mn"] = npl.reindex(q).round(6)
    table["car_pct"] = (100 * capital / rwa).reindex(q).round(9)
    table["reg_capital_rm_mn"] = capital.reindex(q).round(6)
    table["rwa_rm_mn"] = rwa.reindex(q).round(6)
    year_ago = pd.Series(loans.reindex(q - 4).to_numpy(), q)
    table["loan_growth_yoy_pct"] = (100 * (loans.reindex(q) / year_ago - 1)).round(9)

    def source(name, first_bnm, has_value):
        labels = pd.Series(["BNM" if p >= first_bnm else "IMF" for p in q], q)
        table[name] = labels.where(has_value)

    source("loans_source", imf["loans"].dropna().index.max() + 1, table["gross_loans_rm_mn"].notna())
    source("capital_source", BNM_CAPITAL_FROM, table["car_pct"].notna())
    return table


def build_additional(raw, quarters):
    rates = read_csv(raw / "interest_rates_monthly.csv")
    rates = rates[rates["institution"] == "commercial_banks"]

    def rate(name):
        rows = rates[rates["rate"] == name]
        return full_quarter_mean(rows["date"], rows["value"])

    out = pd.DataFrame({"commercial_lending_pct": rate("average_lending_rate"),
                        "commercial_12m_fd_pct": rate("fixed_deposit_12m")})
    ratios = imf_quarterly(raw / "IMF_MYS_FSIC.xml", {
        "roa_pct": ("ROA_CFSI_PT", 1), "roe_pct": ("ROE_CFSI_PT", 1),
        "provisions_npl_pct": ("AQ14_CFSI_PT", 1), "tier1_pct": ("FSI626_CFSI_PT", 1),
    }, SECTOR="S12CFSI")
    income = imf_quarterly(raw / "IMF_MYS_FSIBSIS.xml", {
        "net_income_after_tax_reported_rm_mn": ("NINCATX_XDC", 1e6),
        "loan_loss_provisions_reported_rm_mn": ("PROVNLLP_XDC", 1e6),
        "retained_earnings_reported_rm_mn": ("RETEARN_XDC", 1e6),
        "total_provisions_reported_rm_mn": ("PROVN_XDC", 1e6),
    }, SECTOR="S12CFSI")
    bnm = bnm_capital(raw)
    cet1 = 100 * bnm["cet1_capital"] / bnm["risk_weighted_assets"]
    tier1 = pd.concat([ratios["tier1_pct"][ratios.index < BNM_CAPITAL_FROM],
                       100 * bnm["tier1_capital"] / bnm["risk_weighted_assets"]])
    out = out.reindex(quarters).join(ratios[["roa_pct", "roe_pct", "provisions_npl_pct"]])
    out["cet1_pct"] = cet1.reindex(quarters)
    out["tier1_pct"] = tier1.reindex(quarters)
    return out.join(income).round(9)


def build_breakdown(raw, name):
    """Quarter-end loans by sector or by purpose."""
    frame = read_csv(raw / f"loans_{name}_monthly.csv")
    frame = quarter_end(frame[frame["institution"] == "banking_system"])
    out = frame[["date", name, f"{name}_level", "outstanding", "impaired"]].copy()
    out[f"{name}_level"] = out[f"{name}_level"].astype("Int64")
    out["quarter"] = quarter(out["date"]).astype(str)
    out["impaired_ratio_pct"] = (100 * out["impaired"] / out["outstanding"]).round(6)
    if out.duplicated(["quarter", name]).any():
        raise CheckFailed(f"loans_{name}_monthly.csv: repeated rows")
    sums = out.groupby(["quarter", f"{name}_level"])["outstanding"].sum().unstack()
    if ((sums[1] / sums[0] - 1).abs() > 0.001).any():
        raise CheckFailed(f"loans_{name}_monthly.csv: parts do not add up to the total")
    return out.set_index("date")


def build(raw):
    main = build_main(raw)
    tables = {
        "Malaysia_Quarterly.csv": main,
        "Malaysia_Complete_13.csv": main.dropna(subset=CORE),
        "Banking_Additional.csv": build_additional(raw, main.index),
        "BNM_by_sector.csv": build_breakdown(raw, "sector"),
        "BNM_by_purpose.csv": build_breakdown(raw, "purpose"),
    }
    for name in list(tables)[:3]:
        tables[name].index = tables[name].index.astype(str)
        tables[name].index.name = "quarter"
    return tables


# ---------------------------------------------------------------- checks

def compare(new, old):
    """Changes to values that were already published."""
    changes = []
    for column in new.columns.intersection(old.columns):
        if not pd.api.types.is_numeric_dtype(old[column]):
            continue
        for q in old.index.intersection(new.index):
            a, b = old.at[q, column], new.at[q, column]
            if pd.isna(a) and pd.isna(b):
                continue
            if pd.isna(a) or pd.isna(b) or abs(a - b) > 1e-6 * max(1, abs(a)):
                changes.append((q, column, a, b))
    return changes


def check_tables(new, old):
    """Return (errors, items to review). Errors can never be overridden."""
    errors, review = [], []
    main, held = new["Malaysia_Quarterly.csv"], old["Malaysia_Quarterly.csv"]
    expected = pd.period_range(START, main.index[-1], freq="Q").astype(str)
    if list(main.index) != list(expected):
        errors.append("quarters are not continuous")
    if main.index[-1] < held.index[-1]:
        errors.append(f"table ends {main.index[-1]}, earlier than {held.index[-1]}")
    for name in ("Malaysia_Quarterly.csv", "Banking_Additional.csv"):
        for q, column, a, b in compare(new[name], old[name]):
            if pd.isna(b):
                errors.append(f"{column} {q}: value disappeared (was {a:g})")
    for column, (low, high) in LIMITS.items():
        values = main[column].dropna()
        for q, value in values[(values < low) | (values > high)].items():
            errors.append(f"{column} {q}: {value:g} is outside {low} to {high}")
        blank = main[column].loc[values.index[0]:values.index[-1]].isna()
        if blank.any():
            errors.append(f"{column}: gap at {list(blank[blank].index)}")

    for column, (move, revision) in REVIEW.items():
        change = main[column].diff()
        for q in main.index:
            is_new = q not in held.index or pd.isna(held.at[q, column])
            if is_new and abs(change[q]) > move:
                review.append(f"{column} {q}: moved {change[q]:+.2f} in one quarter")
        for q, c, a, b in compare(main[[column]], held):
            if not pd.isna(a) and not pd.isna(b) and abs(a - b) > revision:
                review.append(f"{column} {q}: revised from {a:g} to {b:g}")
    return errors, review


# ---------------------------------------------------------------- run

def append_csv(path, header, rows):
    is_new = not path.exists()
    with open(path, "a", newline="", encoding="utf-8") as f:
        writer = csv.writer(f, lineterminator="\n")
        if is_new:
            writer.writerow(header)
        writer.writerows(rows)


def table_text(frame):
    buffer = io.StringIO()
    frame.to_csv(buffer, lineterminator="\n")
    return "\ufeff" + buffer.getvalue()


def read_clean(folder):
    return {name: read_csv(folder / name).set_index("quarter")
            for name in ("Malaysia_Quarterly.csv", "Banking_Additional.csv")}


def update_sources(data, changed, today):
    path = data / "sources.csv"
    sources = read_csv(path).astype({"rows_or_observations": "int64"})
    for name in changed:
        file = data / "raw" / name
        row = sources["file"] == f"data/raw/{name}"
        count = (sum(1 for _ in observations(file)) if file.suffix == ".xml" else len(read_csv(file)))
        sources.loc[row, "downloaded"] = today
        sources.loc[row, "rows_or_observations"] = count
        sources.loc[row, "sha256"] = hashlib.sha256(file.read_bytes()).hexdigest()
    path.write_text("\ufeff" + sources.to_csv(index=False, lineterminator="\n"), encoding="utf-8")


def run(data, fetch=download, offline=False, accept_unusual=False, today=None):
    """Returns a list of problems. An empty list means the data is up to date."""
    today = today or dt.datetime.now(dt.timezone.utc).date().isoformat()
    raw, clean = data / "raw", data / "clean"
    problems, warnings, changed, revisions, latest = [], [], [], [], ""
    with tempfile.TemporaryDirectory() as tmp:
        new = Path(tmp) / "raw"
        shutil.copytree(raw, new)
        for name, (url, columns, needed) in ({} if offline else SOURCES).items():
            target = new / name
            try:
                target.write_bytes(fetch(url))
                check_file(name, target, raw / name, columns)
                if differs(target, raw / name):
                    changed.append(name)
            except Exception as error:
                shutil.copy(raw / name, target)  # carry on with the held copy
                text = str(error) if isinstance(error, CheckFailed) else f"{name}: download failed ({error})"
                (problems if needed else warnings).append(text)
        if not problems:
            try:
                tables = build(new)
                errors, review = check_tables(tables, read_clean(clean))
                problems += errors
                if accept_unusual:
                    warnings += [f"accepted: {item}" for item in review]
                else:
                    problems += [f"needs review: {item}" for item in review]
            except CheckFailed as error:
                problems.append(str(error))
            except Exception as error:
                problems.append(f"rebuild failed ({type(error).__name__}: {error})")

        if not problems:
            held = read_clean(clean)
            for name in held:
                revisions += [(today, name, q, c, a, b) for q, c, a, b in compare(tables[name], held[name])
                              if not pd.isna(a)]
            for name in changed:
                shutil.copy(new / name, raw / name)
            for name, frame in tables.items():
                (clean / name).write_text(table_text(frame), encoding="utf-8", newline="")
            if changed:
                update_sources(data, changed, today)
            if revisions:
                append_csv(data / "revisions.csv", ["date", "table", "quarter", "column", "old", "new"], revisions)
            main = tables["Malaysia_Quarterly.csv"]
            latest = main.index[-1]
            status = {
                "last_successful_check": today,
                "latest_quarter": latest,
                "latest_by_column": {c: main[c].last_valid_index() for c in CORE},
                "complete_quarters": len(tables["Malaysia_Complete_13.csv"]),
            }
            (data / "status.json").write_text(json.dumps(status, indent=2) + "\n", encoding="utf-8")

    append_csv(data / "update_log.csv",
               ["date", "result", "latest_quarter", "files_changed", "values_revised", "notes"],
               [(today, "failed" if problems else "ok", latest, len(changed) if not problems else 0,
                 len(revisions), " | ".join(problems + warnings))])
    return problems, warnings


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--offline", action="store_true", help="rebuild from data/raw without downloading")
    parser.add_argument("--accept-unusual", action="store_true", help="publish values held for review")
    parser.add_argument("--report", type=Path, help="write the problems to this file")
    args = parser.parse_args()
    problems, warnings = run(ROOT / "data", offline=args.offline, accept_unusual=args.accept_unusual)
    lines = [f"- {p}" for p in problems] + [f"- Note: {w}" for w in warnings]
    print("\n".join(lines) or "All checks passed.")
    if args.report and problems:
        args.report.write_text("\n".join(lines) + "\n", encoding="utf-8")
    sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main()
