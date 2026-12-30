"""Each test feeds the updater a realistic fault and checks nothing is published."""
import io
import shutil
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import update_data as u  # noqa: E402


@pytest.fixture
def data(tmp_path):
    shutil.copytree(ROOT / "data", tmp_path / "data")
    return tmp_path / "data"


def fetcher(data, change=None):
    """Serve the held files, with some replaced: {name: function(bytes) -> bytes}."""
    by_url = {url: name for name, (url, _, _) in u.SOURCES.items()}

    def fetch(url):
        name = by_url[url]
        content = (data / "raw" / name).read_bytes()
        return change[name](content) if change and name in change else content
    return fetch


def snapshot(data):
    return {p: p.read_bytes() for folder in ("raw", "clean") for p in (data / folder).iterdir()}


def edit(column, value, **match):
    """Change one column on the rows that match."""
    def change(content):
        frame = pd.read_csv(io.BytesIO(content))
        rows = pd.Series(True, frame.index)
        for key, wanted in match.items():
            rows &= frame[key] == wanted
        assert rows.any()
        frame.loc[rows, column] = value
        return frame.to_csv(index=False).encode()
    return change


def last_log(data):
    return pd.read_csv(data / "update_log.csv").iloc[-1]


def test_no_new_data_changes_nothing(data):
    before = snapshot(data)
    problems, _ = u.run(data, fetcher(data))
    assert problems == []
    assert snapshot(data) == before
    assert last_log(data)["result"] == "ok"


def broken(_):
    raise OSError("503 Service Unavailable")


@pytest.mark.parametrize("name, change, message", [
    ("opr_decisions.csv", broken, "download failed"),
    ("lfs_qtr.csv", lambda b: b"", "empty"),
    ("gdp_qtr_real.csv", lambda b: b"<!DOCTYPE html><html>Blocked</html>", "web page"),
    ("cpi_2d_inflation.csv", lambda b: b.replace(b"inflation_yoy", b"yoy"), "missing columns"),
    ("loans_sector_monthly.csv", lambda b: b[: len(b) // 2], "loans_sector_monthly.csv"),
    ("IMF_MYS_FSIC.xml", lambda b: b[:-500], "not readable as XML"),
    ("lfs_qtr.csv", edit("u_rate", 30.0, date="2026-07-01"), "outside"),
    ("lfs_qtr.csv", edit("u_rate", 4.4, date="2015-01-01"), "needs review"),
    ("lfs_qtr.csv", edit("u_rate", None, date="2015-01-01"), "disappeared"),
    ("banking_capital_monthly.csv",
     edit("total_capital", 1.0e11, date="2026-09-01", institution="banking_system"), "does not match"),
])
def test_bad_data_is_never_published(data, name, change, message):
    before = snapshot(data)
    problems, _ = u.run(data, fetcher(data, {name: change}))
    assert any(message in p for p in problems), problems
    assert snapshot(data) == before
    assert last_log(data)["result"] == "failed"


def test_unused_file_only_warns(data):
    problems, warnings = u.run(data, fetcher(data, {"UEM00.csv": broken}))
    assert problems == []
    assert "UEM00.csv" in warnings[0]


def test_small_revision_is_published_and_recorded(data):
    change = {"lfs_qtr.csv": edit("u_rate", 3.2, date="2015-01-01")}
    problems, _ = u.run(data, fetcher(data, change), today="2030-01-01")
    assert problems == []
    row = pd.read_csv(data / "revisions.csv").iloc[-1]
    assert (row["quarter"], row["column"], row["new"]) == ("2015Q1", "unemployment_pct", 3.2)
    sources = u.read_csv(data / "sources.csv").set_index("file")
    assert sources.at["data/raw/lfs_qtr.csv", "downloaded"] == "2030-01-01"


def test_reviewed_change_can_be_accepted(data):
    change = {"lfs_qtr.csv": edit("u_rate", 4.4, date="2015-01-01")}
    problems, _ = u.run(data, fetcher(data, change), accept_unusual=True)
    assert problems == []


def test_imf_timestamp_alone_is_not_a_change(data):
    change = {"IMF_MYS_FSIC.xml": lambda b: b.replace(b"<message:Prepared>2", b"<message:Prepared>3")}
    before = snapshot(data)
    problems, _ = u.run(data, fetcher(data, change))
    assert problems == []
    assert snapshot(data) == before


def test_new_quarter_is_added(data):
    """The next quarter arrives in full from every macro source."""
    main = u.read_csv(data / "clean" / "Malaysia_Quarterly.csv").set_index("quarter")
    last = main.iloc[-1]
    following = pd.Period(main.index[-1], freq="Q") + 1
    first = str(following.start_time.date())
    months = [str(m.start_time.date()) for m in pd.period_range(first, periods=3, freq="M")]

    def set_rows(rows, keys):
        def change(content):
            frame = pd.concat([pd.read_csv(io.BytesIO(content)), pd.DataFrame(rows)])
            return frame.drop_duplicates(keys, keep="last").to_csv(index=False).encode()
        return change

    date = u.date_column(u.read_csv(data / "raw" / "MCOILBRENTEU.csv"))
    change = {
        "gdp_qtr_real.csv": set_rows(
            [{"series": "growth_yoy", "date": first, "value": 5.0}], ["series", "date"]),
        "lfs_qtr.csv": set_rows([{"date": first, "u_rate": last["unemployment_pct"]}], ["date"]),
        "cpi_2d_inflation.csv": set_rows(
            [{"date": m, "division": "overall", "inflation_yoy": last["cpi_yoy_pct"]} for m in months],
            ["date", "division"]),
        "exchange_rates_monthly.csv": set_rows(
            [{"date": m, "indicator": "avg", "USD": last["usd_myr_avg"]} for m in months],
            ["date", "indicator"]),
        "MCOILBRENTEU.csv": set_rows(
            [{date: m, "MCOILBRENTEU": last["brent_usd_bbl"]} for m in months], [date]),
    }
    problems, _ = u.run(data, fetcher(data, change), accept_unusual=True)
    assert problems == []
    main = u.read_csv(data / "clean" / "Malaysia_Quarterly.csv").set_index("quarter")
    assert main.index[-1] == str(following)
    assert main.at[str(following), "gdp_yoy_pct"] == 5.0
    assert (data / "status.json").read_text().count(str(following)) >= 1
