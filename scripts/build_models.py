"""Estimate the models, backtest them, and write the JSON files the website reads.

    python scripts/build_models.py                  re-estimate if the data or code changed
    python scripts/build_models.py --force          re-estimate anyway
    python scripts/build_models.py --accept-change  publish results that were held for review

If the results move sharply from the published ones, nothing is written and the
script stops with an explanation, so a person can look first.
"""
import argparse
import hashlib
import json
import shutil
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pandera.pandas as pa
import statsmodels.api as sm

sys.path.insert(0, str(Path(__file__).resolve().parent))
from engine import DRIVERS, simulate  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
CLEAN, OUT = ROOT / "data" / "clean", ROOT / "site" / "data"
RAKYAT = ROOT / "data" / "manual" / "bank_rakyat.csv"  # for the offline version only
OFFLINE = ROOT / "offline" / "bank_rakyat.json"
FIRST = "2007Q2"
# Repayment holidays hid bad loans in these quarters, so no model is fitted to them.
COVID = ("2020Q2", "2021Q4")
DRAWS = 300
SEED = 20261231

# Published panel estimates: Nkusu (2011), IMF Working Paper 11/161, Table 2.
# Change in the NPL ratio, in points a year, for one point on each driver.
NKUSU = {"gdp": (-0.168, 0.039), "unemployment": (0.245, 0.081),
         "opr": ((0.071 + 0.256) / 2, 0.121)}
NPL_LEVEL = 1.8  # Malaysia's average NPL ratio since 2011, used to convert to log-odds

# Bank Negara Malaysia, Financial Stability Review, Second Half 2025, Table 2.1 and text.
BNM = {
    "AS1": {"gdp": -6.0, "unemployment": 5.4, "cpi": 7.5, "opr": 1.0, "usd_myr": 30, "lasts": 4, "npl": 7.7},
    "AS2": {"gdp": -3.5, "unemployment": 6.0, "cpi": 5.4, "opr": 1.0, "usd_myr": 20, "lasts": 8, "npl": 8.7},
}

SCHEMA = pa.DataFrameSchema({
    "gdp_yoy_pct": pa.Column(float, pa.Check.in_range(-25, 25)),
    "cpi_yoy_pct": pa.Column(float, pa.Check.in_range(-5, 15)),
    "unemployment_pct": pa.Column(float, pa.Check.in_range(1, 12)),
    "opr_eoq_pct": pa.Column(float, pa.Check.in_range(0, 10)),
    "usd_myr_avg": pa.Column(float, pa.Check.in_range(2, 8)),
    "brent_usd_bbl": pa.Column(float, pa.Check.in_range(5, 250)),
    "npl_pct": pa.Column(float, pa.Check.in_range(0.3, 20), nullable=True),
    "gross_loans_rm_mn": pa.Column(float, pa.Check.gt(0), nullable=True),
    "car_pct": pa.Column(float, pa.Check.in_range(8, 30), nullable=True),
    "reg_capital_rm_mn": pa.Column(float, pa.Check.gt(0), nullable=True),
    "rwa_rm_mn": pa.Column(float, pa.Check.gt(0), nullable=True),
}, coerce=True)


class NeedsReview(Exception):
    """Results moved too far to publish without a person looking."""


# ---------------------------------------------------------------- data

def load():
    main = pd.read_csv(CLEAN / "Malaysia_Quarterly.csv", encoding="utf-8-sig").set_index("quarter")
    main = SCHEMA.validate(main)
    extra = pd.read_csv(CLEAN / "Banking_Additional.csv", encoding="utf-8-sig").set_index("quarter")
    main.index = extra.index = pd.PeriodIndex(main.index, freq="Q")
    return main, extra


def covid(index):
    return (index >= COVID[0]) & (index <= COVID[1])


def design(main):
    """Drivers in the units the engine uses, one quarter behind the outcome."""
    x = pd.DataFrame({
        "gdp": main["gdp_yoy_pct"] - 5,
        "unemployment": main["unemployment_pct"].diff(4),
        "opr": main["opr_eoq_pct"].diff(4),
        "cpi": main["cpi_yoy_pct"] - 2,
        "usd_myr": 100 * np.log(main["usd_myr_avg"]).diff(4),
        "oil": 100 * np.log(main["brent_usd_bbl"]).diff(4),
    })[DRIVERS].shift(1)
    z = 100 * np.log(main["npl_pct"] / (100 - main["npl_pct"]))
    growth = 100 * np.log(main["gross_loans_rm_mn"]).diff()
    trend = growth.rolling(8).mean().shift(1)
    q4 = pd.Series((main.index.quarter == 4).astype(float), main.index)
    npl = pd.concat([(z.diff()).rename("y"), x, (z.shift(1) + 400).rename("own")], axis=1)
    loans = pd.concat([(growth - trend).rename("y"), x, (growth.shift(1) - trend).rename("own")], axis=1)
    out = {}
    for name, frame in (("npl", npl), ("loans", loans)):
        frame["q4"], frame["const"] = q4, 1.0
        out[name] = frame.loc[FIRST:]
    return out, z, growth, x


def research():
    """Nkusu's estimates per quarter, in 100 x log-odds."""
    scale = 100 / (NPL_LEVEL * (1 - NPL_LEVEL / 100)) / 4
    return {k: (m * scale, s * scale) for k, (m, s) in NKUSU.items()}


def priors():
    r = research()
    # Twice the published standard error, because Malaysia may differ from the panel.
    npl = {k: (m, 2 * s) for k, (m, s) in r.items()}
    npl |= {"cpi": (0, 1), "usd_myr": (0, 0.15), "oil": (0, 0.05), "own": (-0.05, 0.05),
            "q4": (0, 5), "const": (0, 30)}
    # No published estimates to lean on: small effects, signs left to the data.
    loans = {"gdp": (0.05, 0.05), "unemployment": (-0.1, 0.2), "opr": (-0.1, 0.2), "cpi": (0, 0.1),
             "usd_myr": (0, 0.02), "oil": (0, 0.01), "own": (0, 0.3), "q4": (0, 1), "const": (0, 0.3)}
    return {"npl": npl, "loans": loans}


# ---------------------------------------------------------------- estimation

def fit_quick(frame, prior):
    """The same Bayesian regression with normal errors, solved directly. Used for backtests."""
    y, x = frame["y"], frame.drop(columns="y")
    mean = np.array([prior[c][0] for c in x])
    precision = np.diag([1 / prior[c][1] ** 2 for c in x])
    variance = float(y.var())
    for _ in range(50):
        cov = np.linalg.inv(precision + x.values.T @ x.values / variance)
        beta = cov @ (precision @ mean + x.values.T @ y.values / variance)
        variance = float(((y - x.values @ beta) ** 2).mean())
    return pd.Series(beta, x.columns)


def fit_pymc(frame, prior, error_scale):
    """Student-t errors, so single odd quarters carry less weight."""
    import pymc as pm
    y, x = frame["y"].to_numpy(), frame.drop(columns="y")
    with pm.Model():
        beta = pm.Normal("beta", [prior[c][0] for c in x], [prior[c][1] for c in x], shape=x.shape[1])
        sigma = pm.HalfNormal("sigma", error_scale)
        nu = pm.Gamma("nu", 2, 0.1)
        pm.StudentT("y", nu=nu, mu=pm.math.dot(x.to_numpy(), beta), sigma=sigma, observed=y)
        trace = pm.sample(1000, tune=1500, chains=4, cores=2, random_seed=SEED,
                          target_accept=0.95, progressbar=False)
    draws = trace.posterior["beta"].to_numpy()  # chain, draw, coefficient
    chains = draws.shape[0]
    within = draws.var(axis=1, ddof=1).mean(axis=0)
    between = draws.mean(axis=1).var(axis=0, ddof=1)
    rhat = float(np.sqrt((within * (draws.shape[1] - 1) / draws.shape[1] + between) / within).max())
    if rhat > 1.02:
        raise NeedsReview(f"the estimation did not settle (R-hat {rhat:.3f} across {chains} chains)")
    return pd.DataFrame(draws.reshape(-1, draws.shape[2]), columns=x.columns), rhat


def fit_plain(frame):
    """Ordinary least squares with autocorrelation-robust errors, for comparison."""
    return sm.OLS(frame["y"], frame.drop(columns="y")).fit(cov_type="HAC", cov_kwds={"maxlags": 4})


# ---------------------------------------------------------------- backtest

def backtest(main, frames, z, growth, x, prior):
    """Refit at each past quarter, then forecast given what the economy went on to do.

    Bad loans are forecast twice: with effects estimated from Malaysia's record ("model"), and with
    the published effects that the simulator uses by default ("research"). For the second, only the
    clearing pace, seasonal effect and trend are fitted to Malaysian data.
    """
    published = pd.Series({c: 0.0 for c in DRIVERS} | {k: m for k, (m, _) in research().items()})
    last = main["npl_pct"].last_valid_index()
    rows = []
    for origin in pd.period_range("2013Q4", last - 1, freq="Q"):
        beta = {}
        for name, frame in frames.items():
            past = frame.loc[:origin].dropna()
            past = past[~covid(past.index)]
            beta[name] = fit_quick(past, prior[name])
            if name == "npl":
                rest = past.drop(columns=DRIVERS).assign(y=past["y"] - past[DRIVERS] @ published[DRIVERS])
                beta["research"] = pd.concat([published, fit_quick(rest, prior["npl"])])
        level = {"npl": z[origin], "research": z[origin]}
        recent = list(growth.loc[origin - 7:origin])
        average, total = float(np.mean(recent)), 0.0
        for h in range(1, 9):
            t = origin + h
            if t > last:
                break
            fourth = float(t.quarter == 4)
            for name in level:
                b = beta[name]
                level[name] += (x.loc[t] * b[DRIVERS]).sum() + b["own"] * (level[name] + 400) + b["q4"] * fourth + b["const"]
            b, trend = beta["loans"], float(np.mean(recent[-8:]))
            step = trend + (x.loc[t] * b[DRIVERS]).sum() + b["own"] * (recent[-1] - trend) + b["q4"] * fourth + b["const"]
            recent.append(step)
            total += step
            if h in (1, 4, 8):
                actual = growth.loc[origin + 1:t].sum()
                rows.append({"origin": str(origin), "target": str(t), "h": h,
                             "npl_model": 100 / (1 + np.exp(-level["npl"] / 100)),
                             "npl_research": 100 / (1 + np.exp(-level["research"] / 100)), "npl_simple": main["npl_pct"][origin],
                             "npl_actual": main["npl_pct"][t], "loans_model": 100 * np.expm1(total / 100),
                             "loans_simple": 100 * np.expm1(h * average / 100),
                             "loans_actual": 100 * np.expm1(actual / 100)})
    table = pd.DataFrame(rows)
    outside = ~covid(pd.PeriodIndex(table["target"], freq="Q"))
    score = []
    for name in ("npl", "loans"):
        for h in (1, 4, 8):
            part = table[(table["h"] == h) & outside]
            rmse = {k: float(np.sqrt(((part[f"{name}_{k}"] - part[f"{name}_actual"]) ** 2).mean()))
                    for k in ("model", "simple", *(["research"] if name == "npl" else []))}
            score.append({"variable": name, "quarters_ahead": h, "forecasts": len(part), **rmse})
    return table, score


# ---------------------------------------------------------------- scenarios

def starting_point(main, extra, growth):
    last = main["car_pct"].dropna().index.intersection(main["npl_pct"].dropna().index)[-1]
    capital = main["reg_capital_rm_mn"] / 1e3
    income = extra["net_income_after_tax_reported_rm_mn"].dropna() / 1e3  # year-to-date totals
    flow = income.where(income.index.quarter == 1, income - income.shift(1))
    decade = 40
    per_loan = (np.log(main["rwa_rm_mn"][last] / main["rwa_rm_mn"][last - decade])
                / np.log(main["gross_loans_rm_mn"][last] / main["gross_loans_rm_mn"][last - decade]))
    return last, {
        "quarter": str(last),
        "npl_pct": float(main["npl_pct"][last]),
        "loans_bn": float(main["gross_loans_rm_mn"][last] / 1e3),
        "loans_last4_bn": [float(v) / 1e3 for v in main["gross_loans_rm_mn"].loc[last - 3:last]],
        "loan_growth_yoy": float(main["loan_growth_yoy_pct"][last]),
        "loan_growth_q": float(growth.loc[last - 7:last].mean()),
        "car_pct": float(main["car_pct"][last]),
        "capital_bn": float(capital[last]),
        "rwa_bn": float(main["rwa_rm_mn"][last] / 1e3),
        "capital_added_q_bn": float((capital[last] - capital[last - 20]) / 20),
        "profit_q_bn": float(flow.iloc[-4:].mean()),
        "rwa_per_loan": float(per_loan),
        "macro": {"gdp": float(main["gdp_yoy_pct"][last]), "unemployment": float(main["unemployment_pct"][last]),
                  "cpi": float(main["cpi_yoy_pct"][last]), "opr": float(main["opr_eoq_pct"][last]),
                  "usd_myr": float(main["usd_myr_avg"][last]), "oil": float(main["brent_usd_bbl"][last])},
    }


def bank_rakyat(main, growth_q):
    """Bank Rakyat's starting point. Its baseline grows with the national trend."""
    frame = pd.read_csv(RAKYAT).set_index("quarter")
    last = frame["group_gross_financing_rm_mn"].dropna().index[-1]
    full = frame.dropna(subset=["bank_capital_base_rm_mn", "group_net_financing_rm_mn"]).iloc[-1]
    # Risk-weighted assets are not in the latest report, so scale them with financing.
    # Gross financing was 2.5% above net at the end of 2024.
    rwa_then = full["bank_capital_base_rm_mn"] / full["bank_rwcr_pct"] * 100
    financing = frame.at[last, "group_gross_financing_rm_mn"] / 1e3
    rwa = rwa_then / (full["group_net_financing_rm_mn"] * 1.025) * financing
    capital = rwa * frame.at[last, "bank_rwcr_pct"] / 100
    index = pd.PeriodIndex(frame.index, freq="Q")
    return {
        "start": {
            "quarter": last, "npl_pct": float(frame.at[last, "group_impaired_pct"]), "loans_bn": float(financing),
            "loans_last4_bn": [float(financing * np.exp(-growth_q * k / 100)) for k in (3, 2, 1, 0)],
            "loan_growth_q": growth_q, "car_pct": float(frame.at[last, "bank_rwcr_pct"]),
            "capital_bn": float(capital), "rwa_bn": float(rwa), "rwa_per_loan": 1.0,
            # Capital keeps pace with financing, so the baseline capital ratio stays level.
            "capital_added_q_bn": float(capital * np.expm1(12 * growth_q / 100) / 12),
            "profit_q_bn": 1.9 * 0.887 / 4,  # RM1.9bn before tax in 2025; 88.7% was kept after tax in the first nine months
        },
        "history": {"quarters": list(frame.index), "impaired_pct": clean_list(frame["group_impaired_pct"], 2),
                    "capital_pct": clean_list(frame["bank_rwcr_pct"], 2),
                    "national_pct": clean_list(main["npl_pct"].reindex(index), 2),
                    "sources": list(frame["source"]), "urls": list(frame["url"])},
    }


def episode(main, start):
    """Average of an episode's first year against the year before it."""
    start = pd.Period(start, freq="Q")
    during, before = (main.loc[a:a + 3].mean(numeric_only=True) for a in (start, start - 4))
    diff = during - before
    pct = 100 * (during / before - 1)
    return {"gdp": round(diff["gdp_yoy_pct"], 1), "unemployment": round(diff["unemployment_pct"], 1),
            "cpi": round(diff["cpi_yoy_pct"], 1), "opr": round(4 * diff["opr_eoq_pct"]) / 4,
            "usd_myr": round(pct["usd_myr_avg"]), "oil": round(pct["brent_usd_bbl"])}


def presets(main, last):
    year = main.loc[last - 3:last].mean(numeric_only=True)
    now = main.loc[last]

    def bnm(name):
        s = BNM[name]
        return {"gdp": round(s["gdp"] - year["gdp_yoy_pct"], 1),
                "unemployment": round(s["unemployment"] - now["unemployment_pct"], 1),
                "cpi": round(s["cpi"] - now["cpi_yoy_pct"], 1), "opr": s["opr"],
                "usd_myr": s["usd_myr"], "oil": 0}

    none = dict.fromkeys(DRIVERS, 0)
    return [
        {"id": "worked", "name": "Slowdown with rising prices", "lasts": 4,
         "note": "Growth slows while inflation, rates and oil prices rise.",
         "shocks": {"gdp": -2, "unemployment": 1, "cpi": 1.5, "opr": 0.75, "usd_myr": 8, "oil": 20}},
        {"id": "mild", "name": "Mild slowdown", "lasts": 4, "note": "Growth dips and the OPR is cut in response.",
         "shocks": {**none, "gdp": -1.5, "unemployment": 0.3, "cpi": -0.5, "opr": -0.25}},
        {"id": "gfc", "name": "Global financial crisis, 2008–09", "lasts": 4,
         "note": "2008Q4 to 2009Q3 compared with the year before.", "shocks": episode(main, "2008Q4")},
        {"id": "covid", "name": "COVID-19, 2020–21", "lasts": 4,
         "note": "2020Q2 to 2021Q1 compared with the year before.", "shocks": episode(main, "2020Q2")},
        {"id": "oil", "name": "Oil price collapse", "lasts": 4,
         "note": "Oil halves, the ringgit weakens and growth slows.",
         "shocks": {**none, "gdp": -1.5, "unemployment": 0.3, "cpi": -1, "usd_myr": 15, "oil": -50}},
        {"id": "opr", "name": "OPR up 100 basis points", "lasts": 8, "note": "A rate rise alone, held for two years.",
         "shocks": {**none, "opr": 1}},
        {"id": "as1", "name": "BNM stress test 1: sharp recession", "lasts": 4,
         "note": "Bank Negara Malaysia's published worst points for scenario AS1.", "shocks": bnm("AS1")},
        {"id": "as2", "name": "BNM stress test 2: long recession", "lasts": 8,
         "note": "Bank Negara Malaysia's published worst points for scenario AS2.", "shocks": bnm("AS2")},
    ]


# ---------------------------------------------------------------- output

def summary(draws):
    return {c: {"mean": float(draws[c].mean()), "low": float(draws[c].quantile(0.1)),
                "high": float(draws[c].quantile(0.9))} for c in draws if c in DRIVERS + ["own"]}


def compact(draws, rng):
    pick = draws.iloc[rng.choice(len(draws), DRAWS, replace=False)]
    return [[float(f"{v:.5g}") for v in row] for row in pick[DRIVERS + ["own"]].to_numpy()]


def write(path, content):
    path.write_text(json.dumps(content, separators=(",", ":"), allow_nan=False) + "\n", encoding="utf-8")


def clean_list(series, digits):
    return [None if pd.isna(v) else round(float(v), digits) for v in series]


def write_history(main):
    write(OUT / "history.json", {
        "quarters": [str(q) for q in main.index],
        "series": {c: clean_list(main[c], 3) for c in
                   ["gdp_yoy_pct", "unemployment_pct", "cpi_yoy_pct", "opr_eoq_pct", "usd_myr_avg",
                    "brent_usd_bbl", "npl_pct", "loan_growth_yoy_pct", "car_pct"]}})


def write_sectors():
    out = {}
    for name in ("sector", "purpose"):
        frame = pd.read_csv(CLEAN / f"BNM_by_{name}.csv", encoding="utf-8-sig")
        frame = frame[frame[f"{name}_level"].isin([0, 1])]
        quarters = sorted(frame["quarter"].unique())
        rows = []
        for item, part in frame.groupby(name):
            part = part.set_index("quarter").reindex(quarters)
            rows.append({"id": item, "loans_bn": round(part["outstanding"].iloc[-1] / 1e9, 1),
                         "bad_bn": round(part["impaired"].iloc[-1] / 1e9, 2),
                         "ratio": clean_list(part["impaired_ratio_pct"], 3)})
        out[name] = {"quarters": quarters, "rows": sorted(rows, key=lambda r: -r["loans_bn"])}
    write(OUT / "sectors.json", out)


def headline(models):
    """Results of the worked example, used to spot a sharp change between updates."""
    case = models["presets"][0]
    result = simulate(models["start"], models["npl"]["research"]["coef"], models["loans"]["coef"],
                      case["shocks"], case["lasts"])
    return {"rise in NPL ratio": max(result["npl_pct"]) - models["start"]["npl_pct"],
            "fall in loan growth": result["base_loan_growth_yoy"][3] - result["loan_growth_yoy"][3],
            "fall in capital ratio": result["base_car_pct"][-1] - result["car_pct"][-1]}


def check_against_published(new, old):
    limits = {"rise in NPL ratio": 0.2, "fall in loan growth": 0.6, "fall in capital ratio": 0.2}
    before, after = headline(old), headline(new)
    moved = [f"{k}: was {before[k]:.2f} points, now {after[k]:.2f}" for k in limits
             if abs(after[k] - before[k]) > limits[k]]
    for a, b in zip(old["backtest"]["scores"], new["backtest"]["scores"]):
        for k in ("model", "research"):
            if k in a and b[k] > 1.25 * a[k]:
                moved.append(f"{b['variable']} forecast error {b['quarters_ahead']} quarters ahead ({k}): "
                             f"was {a[k]:.2f}, now {b[k]:.2f}")
    if moved:
        raise NeedsReview("the worked example or accuracy changed sharply. " + "; ".join(moved))


def write_bank_rakyat(main, models):
    out = bank_rakyat(main, models["start"]["loan_growth_q"])
    case = models["presets"][0]
    result = simulate(out["start"], models["npl"]["research"]["coef"], models["loans"]["coef"],
                      case["shocks"], case["lasts"], 0.4, 0, 0.7)
    out["check"] = {"preset": case["id"], "lens": "research", "loss_rate": 0.4, "profit_used": 0, "scale": 0.7,
                    **{k: result[k] for k in ("npl_pct", "loan_growth_yoy", "car_pct", "npl_bn")}}
    write(OFFLINE, out)


def fingerprint():
    digest = hashlib.sha256()
    for path in (CLEAN / "Malaysia_Quarterly.csv", CLEAN / "Banking_Additional.csv",
                 Path(__file__), Path(__file__).with_name("engine.py")):
        digest.update(path.read_bytes().replace(b"\r\n", b"\n"))
    return digest.hexdigest()


def build(main, extra):
    frames, z, growth, x = design(main)
    prior = priors()
    fitted, plain, rhats, used = {}, {}, {}, {}
    for name, scale in (("npl", 5), ("loans", 1)):
        frame = frames[name].dropna()
        frame = frame[~covid(frame.index)]
        fitted[name], rhats[name] = fit_pymc(frame, prior[name], scale)
        ols = fit_plain(frame)
        plain[name] = {c: {"mean": float(ols.params[c]), "t": float(ols.tvalues[c])} for c in DRIVERS + ["own"]}
        used[name] = len(frame)

    rng = np.random.default_rng(SEED)
    # Stress setting: published effects, with bad loans clearing at Malaysia's own pace.
    stress = pd.DataFrame(0.0, index=range(len(fitted["npl"])), columns=DRIVERS + ["own"])
    for name, (mean, error) in research().items():
        stress[name] = rng.normal(mean, error, len(stress))
    stress["own"] = fitted["npl"]["own"].to_numpy()
    stress_coef = {c: 0.0 for c in DRIVERS} | {k: m for k, (m, _) in research().items()}
    stress_coef["own"] = float(fitted["npl"]["own"].mean())

    table, scores = backtest(main, frames, z, growth, x, prior)
    last, start = starting_point(main, extra, growth)
    models = {
        "data_quarter": str(last), "fingerprint": fingerprint(), "start": start,
        "order": DRIVERS + ["own"],
        "npl": {"research": {"coef": stress_coef, "summary": summary(stress), "draws": compact(stress, rng)},
                "history": {"coef": {c: float(fitted["npl"][c].mean()) for c in DRIVERS + ["own"]},
                            "summary": summary(fitted["npl"]), "draws": compact(fitted["npl"], rng)}},
        "loans": {"coef": {c: float(fitted["loans"][c].mean()) for c in DRIVERS + ["own"]},
                  "summary": summary(fitted["loans"]), "draws": compact(fitted["loans"], rng)},
        "plain": plain, "quarters_used": used, "rhat": rhats,
        "presets": presets(main, last),
        "backtest": {"scores": scores, "one_year": {
            c: [r if isinstance(r, str) else round(r, 3) for r in table[table["h"] == 4][c]]
            for c in table.columns if c not in ("origin", "h")}},
    }
    models["bnm"] = []
    for name, case in (("AS1", "as1"), ("AS2", "as2")):
        p = next(p for p in models["presets"] if p["id"] == case)
        path = simulate(start, stress_coef, models["loans"]["coef"], p["shocks"], p["lasts"])["npl_pct"]
        no_clear = simulate(start, {**stress_coef, "own": 0.0}, models["loans"]["coef"], p["shocks"], p["lasts"])["npl_pct"]
        models["bnm"].append({"name": name, "bnm": BNM[name]["npl"], "end": path[-1], "peak": max(path),
                              "end_no_clearing": no_clear[-1]})
    # Reference answers, so a test can confirm the browser gives the same results.
    models["checks"] = []
    for p in models["presets"]:
        for lens in ("research", "history"):
            result = simulate(start, models["npl"][lens]["coef"], models["loans"]["coef"], p["shocks"], p["lasts"], 0.6, 0.25)
            models["checks"].append({"preset": p["id"], "lens": lens, "loss_rate": 0.6, "profit_used": 0.25,
                                     "npl_pct": result["npl_pct"], "loan_growth_yoy": result["loan_growth_yoy"],
                                     "car_pct": result["car_pct"], "npl_bn": result["npl_bn"]})
    return models


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--accept-change", action="store_true")
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / "models.json"
    old = json.loads(path.read_text(encoding="utf-8")) if path.exists() else None
    try:
        data, extra = load()
        if old is None or args.force or old["fingerprint"] != fingerprint():
            models = build(data, extra)
            if old and not args.accept_change:
                check_against_published(models, old)
            write(path, models)
            print(f"Models re-estimated with data to {models['data_quarter']}.")
        else:
            models = old
            print("Data and code unchanged, so the models were kept.")
        write_history(data)
        write_sectors()
        write_bank_rakyat(data, models)
        shutil.copy(ROOT / "data" / "status.json", OUT / "status.json")
    except (NeedsReview, pa.errors.SchemaError) as error:
        message = f"- needs review: models: {error}"
        print(message)
        if args.report:
            with open(args.report, "a", encoding="utf-8") as f:
                f.write(message + "\n")
        sys.exit(1)


if __name__ == "__main__":
    main()
