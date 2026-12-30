"""The scenario engine. site/engine.js is the same calculation in the browser.

A scenario is six shocks and how long they last. All paths are differences from
the baseline, so the engine needs no forecast of the economy.
"""
import numpy as np

HORIZON = 12
FADE = 4  # quarters a shock takes to die away once it ends
DRIVERS = ["gdp", "unemployment", "opr", "cpi", "usd_myr", "oil"]


def drivers(shocks, lasts):
    """Quarter-by-quarter path of each model driver, as a difference from baseline."""
    hold = np.array([1.0 if t < lasts else max(0.0, 1 - (t - lasts + 1) / (FADE + 1))
                     for t in range(HORIZON)])
    year_change = hold - np.concatenate([np.zeros(4), hold[:-4]])  # change over 4 quarters
    first_year = (np.arange(HORIZON) < 4).astype(float)
    return {
        "gdp": shocks["gdp"] * hold,
        "cpi": shocks["cpi"] * hold,
        "unemployment": shocks["unemployment"] * year_change,
        "opr": shocks["opr"] * year_change,
        # A currency or oil move is permanent, so its four-quarter change ends after a year.
        "usd_myr": 100 * np.log1p(shocks["usd_myr"] / 100) * first_year,
        "oil": 100 * np.log1p(shocks["oil"] / 100) * first_year,
    }


def simulate(start, npl, loans, shocks, lasts=4, loss_rate=0.4, profit_used=0.0, scale=1.0):
    """start: latest values and baseline trends. npl, loans: coefficient dicts.

    scale: how strongly this lender's bad loans react, with 1 the national average.
    """
    path = drivers(shocks, lasts)
    logit0 = np.log(start["npl_pct"] / (100 - start["npl_pct"]))
    z = g = 0.0  # deviations: NPL (100 x log-odds) and quarterly loan growth (100 x log)
    past = [0.0] * 8
    level = base_level = start["loans_bn"]
    capital = base_capital = start["capital_bn"]
    rwa = start["rwa_bn"]
    trend = start["loan_growth_q"]
    extra_before = 0.0
    out = {k: [] for k in ("npl_pct", "npl_bn", "loans_bn", "loan_growth_yoy", "car_pct", "loss_bn",
                           "base_npl_bn", "base_loans_bn", "base_loan_growth_yoy", "base_car_pct")}
    levels, base_levels = list(start["loans_last4_bn"]), list(start["loans_last4_bn"])
    for t in range(HORIZON):
        push = lambda c: sum(c[k] * path[k][t - 1] for k in DRIVERS) if t else 0.0
        z = z * (1 + npl["own"]) + push(npl)
        g = push(loans) + loans["own"] * (past[-1] - np.mean(past)) + np.mean(past)
        past = past[1:] + [g]
        ratio = 100 / (1 + np.exp(-(logit0 + scale * z / 100)))
        level *= np.exp((trend + g) / 100)
        base_level *= np.exp(trend / 100)
        levels.append(level)
        base_levels.append(base_level)
        bad, base_bad = ratio / 100 * level, start["npl_pct"] / 100 * base_level
        # Losses are charged on bad loans above what the baseline ratio implies.
        extra = max(0.0, (ratio - start["npl_pct"]) / 100 * level)
        loss = loss_rate * max(0.0, extra - extra_before)
        extra_before = max(extra, extra_before)
        base_capital += start["capital_added_q_bn"]
        capital += start["capital_added_q_bn"] - max(0.0, loss - profit_used * start["profit_q_bn"])
        # Risk-weighted assets follow the baseline: slower lending earns no capital relief.
        rwa *= np.exp(start["rwa_per_loan"] * trend / 100)
        out["npl_pct"].append(ratio)
        out["npl_bn"].append(bad)
        out["loans_bn"].append(level)
        out["loan_growth_yoy"].append(100 * (level / levels[-5] - 1))
        out["car_pct"].append(100 * capital / rwa)
        out["loss_bn"].append(loss)
        out["base_npl_bn"].append(base_bad)
        out["base_loans_bn"].append(base_level)
        out["base_loan_growth_yoy"].append(100 * (base_level / base_levels[-5] - 1))
        out["base_car_pct"].append(100 * base_capital / rwa)
    return {k: [float(v) for v in vals] for k, vals in out.items()}
