// The browser engine must give the same answers as scripts/engine.py.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { DRIVERS, range, simulate } from "../site/engine.js";

const models = JSON.parse(readFileSync(new URL("../site/data/models.json", import.meta.url)));
const rakyat = JSON.parse(readFileSync(new URL("../offline/bank_rakyat.json", import.meta.url)));
const start = models.start;

for (const check of [...models.checks, { ...rakyat.check, rakyat: true }]) {
  test(`${check.rakyat ? "Bank Rakyat, " : ""}${check.preset}, ${check.lens}`, () => {
    const p = models.presets.find((x) => x.id === check.preset);
    const r = simulate(check.rakyat ? rakyat.start : start, models.npl[check.lens].coef, models.loans.coef, p.shocks,
      { lasts: p.lasts, lossRate: check.loss_rate, profitUsed: check.profit_used, scale: check.scale ?? 1 });
    for (const key of ["npl_pct", "loan_growth_yoy", "car_pct", "npl_bn"]) {
      check[key].forEach((v, t) => assert.ok(Math.abs(v - r[key][t]) < 1e-8, `${key} quarter ${t + 1}`));
    }
  });
}

test("no shock leaves everything on the baseline", () => {
  const none = Object.fromEntries(DRIVERS.map((k) => [k, 0]));
  const r = simulate(start, models.npl.research.coef, models.loans.coef, none);
  r.npl_pct.forEach((v) => assert.ok(Math.abs(v - start.npl_pct) < 1e-9));
  r.car_pct.forEach((v, t) => assert.ok(Math.abs(v - r.base_car_pct[t]) < 1e-9));
});

test("the range brackets the central result", () => {
  const p = models.presets[0];
  const r = simulate(start, models.npl.research.coef, models.loans.coef, p.shocks);
  const b = range(start, models.npl.research.draws, models.loans.draws, models.order, p.shocks, {});
  r.npl_pct.slice(1).forEach((v, i) => assert.ok(b.npl_pct.low[i + 1] < v && v < b.npl_pct.high[i + 1]));
});
