// The scenario engine. scripts/engine.py is the same calculation in Python,
// and tests/engine.test.mjs checks that the two agree.

export const HORIZON = 12;
const FADE = 4;
export const DRIVERS = ["gdp", "unemployment", "opr", "cpi", "usd_myr", "oil"];

export function drivers(shocks, lasts) {
  const hold = [];
  for (let t = 0; t < HORIZON; t++) hold.push(t < lasts ? 1 : Math.max(0, 1 - (t - lasts + 1) / (FADE + 1)));
  const yearChange = hold.map((v, t) => v - (t >= 4 ? hold[t - 4] : 0));
  const firstYear = hold.map((_, t) => (t < 4 ? 1 : 0));
  const times = (list, by) => list.map((v) => v * by);
  return {
    gdp: times(hold, shocks.gdp),
    cpi: times(hold, shocks.cpi),
    unemployment: times(yearChange, shocks.unemployment),
    opr: times(yearChange, shocks.opr),
    usd_myr: times(firstYear, 100 * Math.log1p(shocks.usd_myr / 100)),
    oil: times(firstYear, 100 * Math.log1p(shocks.oil / 100)),
  };
}

const mean = (list) => list.reduce((a, b) => a + b, 0) / list.length;

export function simulate(start, npl, loans, shocks, { lasts = 4, lossRate = 0.4, profitUsed = 0, scale = 1 } = {}) {
  const path = drivers(shocks, lasts);
  const logit0 = Math.log(start.npl_pct / (100 - start.npl_pct));
  let z = 0;
  let past = Array(8).fill(0);
  let level = start.loans_bn;
  let baseLevel = start.loans_bn;
  let capital = start.capital_bn;
  let baseCapital = start.capital_bn;
  let rwa = start.rwa_bn;
  let extraBefore = 0;
  const trend = start.loan_growth_q;
  const levels = [...start.loans_last4_bn];
  const baseLevels = [...start.loans_last4_bn];
  const out = { npl_pct: [], npl_bn: [], loans_bn: [], loan_growth_yoy: [], car_pct: [], loss_bn: [],
    base_npl_bn: [], base_loans_bn: [], base_loan_growth_yoy: [], base_car_pct: [] };
  for (let t = 0; t < HORIZON; t++) {
    const push = (c) => (t ? DRIVERS.reduce((sum, k) => sum + c[k] * path[k][t - 1], 0) : 0);
    z = z * (1 + npl.own) + push(npl);
    const recent = mean(past);
    const g = push(loans) + loans.own * (past[7] - recent) + recent;
    past = [...past.slice(1), g];
    const ratio = 100 / (1 + Math.exp(-(logit0 + (scale * z) / 100)));
    level *= Math.exp((trend + g) / 100);
    baseLevel *= Math.exp(trend / 100);
    levels.push(level);
    baseLevels.push(baseLevel);
    const extra = Math.max(0, ((ratio - start.npl_pct) / 100) * level);
    const loss = lossRate * Math.max(0, extra - extraBefore);
    extraBefore = Math.max(extra, extraBefore);
    baseCapital += start.capital_added_q_bn;
    capital += start.capital_added_q_bn - Math.max(0, loss - profitUsed * start.profit_q_bn);
    rwa *= Math.exp((start.rwa_per_loan * trend) / 100);
    out.npl_pct.push(ratio);
    out.npl_bn.push((ratio / 100) * level);
    out.loans_bn.push(level);
    out.loan_growth_yoy.push(100 * (level / levels[levels.length - 5] - 1));
    out.car_pct.push((100 * capital) / rwa);
    out.loss_bn.push(loss);
    out.base_npl_bn.push((start.npl_pct / 100) * baseLevel);
    out.base_loans_bn.push(baseLevel);
    out.base_loan_growth_yoy.push(100 * (baseLevel / baseLevels[baseLevels.length - 5] - 1));
    out.base_car_pct.push((100 * baseCapital) / rwa);
  }
  return out;
}

// The middle 80% of results across the plausible values of each estimate.
export function range(start, nplDraws, loanDraws, order, shocks, options) {
  const named = (row) => Object.fromEntries(order.map((k, i) => [k, row[i]]));
  const keys = ["npl_pct", "loan_growth_yoy", "car_pct"];
  const runs = nplDraws.map((row, i) => {
    const npl = named(row);
    if (options.noClearing) npl.own = 0;
    return simulate(start, npl, named(loanDraws[i]), shocks, options);
  });
  const at = (sorted, p) => sorted[Math.round(p * (sorted.length - 1))];
  const out = {};
  for (const key of keys) {
    out[key] = { low: [], high: [] };
    for (let t = 0; t < HORIZON; t++) {
      const sorted = runs.map((r) => r[key][t]).sort((a, b) => a - b);
      out[key].low.push(at(sorted, 0.1));
      out[key].high.push(at(sorted, 0.9));
    }
  }
  return out;
}
