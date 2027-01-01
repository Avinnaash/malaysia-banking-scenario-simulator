import { DRIVERS, HORIZON, range, simulate } from "./engine.js";

const $ = (id) => document.getElementById(id);
const css = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();
const fixed = (v, d = 1) => (Object.is(Number(v.toFixed(d)), -0) ? (0).toFixed(d) : v.toFixed(d)).replace("-", "−");
const signed = (v, d = 1) => (Number(v.toFixed(d)) > 0 ? "+" : "") + fixed(v, d);
const tidy = (v, d) => String(Number(Math.abs(v).toFixed(d)));
const pretty = (q) => q.replace("Q", " Q");
const longDate = (iso) => new Date(`${iso}T00:00:00Z`).toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric", timeZone: "UTC" });
const quarterDate = (q) => `${q.slice(0, 4)}-${String(3 * Number(q[5])).padStart(2, "0")}-30`;
const REPO = "https://github.com/Avinnaash/malaysia-banking-scenario-simulator";
const MINIMUM = 10.5;

const CONTROLS = {
  gdp: { label: "Economic Growth", min: -15, max: 5, step: 0.1, d: 1, unit: " pts", now: (v, s) => `${fixed(v)}% now, ${fixed(v + s)}% in the shock` },
  unemployment: { label: "Unemployment", min: -1, max: 5, step: 0.1, d: 1, unit: " pts", now: (v, s) => `${fixed(v)}% now, ${fixed(v + s)}% in the shock` },
  cpi: { label: "Inflation", min: -4, max: 8, step: 0.1, d: 1, unit: " pts", now: (v, s) => `${fixed(v)}% now, ${fixed(v + s)}% in the shock` },
  opr: { label: "Overnight Policy Rate", min: -2, max: 3, step: 0.25, d: 2, unit: " pts", now: (v, s) => `${fixed(v, 2)}% now, ${fixed(v + s, 2)}% in the shock` },
  usd_myr: { label: "Exchange rate (RM per US$)", min: -15, max: 40, step: 1, d: 0, unit: "%", now: (v, s) => `RM${v.toFixed(2)} now, RM${(v * (1 + s / 100)).toFixed(2)} in the shock` },
  oil: { label: "Brent Oil Price (US$ per barrel)", min: -70, max: 100, step: 1, d: 0, unit: "%", now: (v, s) => `US$${v.toFixed(0)} now, US$${(v * (1 + s / 100)).toFixed(0)} in the shock` },
};
const ORDER = Object.keys(CONTROLS);

let M, H, S, STATUS;
const state = { shocks: {}, lasts: 4, lens: "research", clearing: true, loss: 40, profit: 0, preset: "worked" };
const drawn = new Set();

// ---------- words

function phrase(key, v) {
  const n = tidy(v, CONTROLS[key].d);
  const points = `${n}\u00a0${n === "1" ? "point" : "points"}`;
  return {
    gdp: v < 0 ? `growth falls ${points}` : `growth rises ${points}`,
    unemployment: v > 0 ? `unemployment rises ${points}` : `unemployment falls ${points}`,
    cpi: v > 0 ? `inflation rises ${points}` : `inflation falls ${points}`,
    opr: v > 0 ? `the OPR rises ${points}` : `the OPR falls ${points}`,
    usd_myr: v > 0 ? `the dollar gains ${n}% on the ringgit` : `the dollar loses ${n}% against the ringgit`,
    oil: v > 0 ? `oil rises ${n}%` : `oil falls ${n}%`,
  }[key];
}

function condition() {
  const live = ORDER.filter((k) => Math.abs(state.shocks[k]) > 1e-9);
  if (!live.length) return "";
  const main = live.filter((k) => k === "gdp" || k === "unemployment");
  const named = (main.length ? main : live).slice(0, 2);
  const rest = live.length - named.length;
  let text = named.map((k) => phrase(k, state.shocks[k])).join(" and ");
  if (rest) text += rest === 1 ? `, with one other shock` : `, with ${["", "", "two", "three", "four"][rest]} other shocks`;
  return text;
}

function headline(result, start, who) {
  const when = condition();
  const peak = Math.max(...result.npl_pct);
  const low = Math.min(...result.npl_pct);
  const now = fixed(start.npl_pct);
  if (!when) return `With no shock, ${who} stay at ${now}%.`;
  if (fixed(peak) === now && fixed(low) === now) return `If ${when}, ${who} stay close to ${now}%.`;
  if (peak - start.npl_pct >= start.npl_pct - low) return `If ${when}, ${who} climb from ${now}% to a peak of ${fixed(peak)}%.`;
  return `If ${when}, ${who} ease from ${now}% to ${fixed(low)}%.`;
}

// ---------- calculation

function coefficients(lens = state.lens) {
  const npl = { ...M.npl[lens].coef };
  if (!state.clearing) npl.own = 0;
  return npl;
}
const options = (more = {}) => ({ lasts: state.lasts, lossRate: state.loss / 100, profitUsed: state.profit / 100, noClearing: !state.clearing, ...more });
const run = (start = M.start, more = {}, lens) => simulate(start, coefficients(lens), M.loans.coef, state.shocks, options(more));

function nextQuarters(from, count) {
  let [y, q] = from.split("Q").map(Number);
  return Array.from({ length: count }, () => { q += 1; if (q > 4) { q = 1; y += 1; } return `${y}Q${q}`; });
}

// ---------- charts

const FONT = '"Public Sans", system-ui, sans-serif';
function layout(more = {}) {
  const axis = { gridcolor: css("--line"), zeroline: false, linecolor: css("--line"), tickfont: { color: css("--soft") }, fixedrange: true };
  const { xaxis = {}, yaxis = {}, ...rest } = more;
  return {
    margin: { l: 38, r: 58, t: 10, b: 26 }, paper_bgcolor: "rgba(0,0,0,0)", plot_bgcolor: "rgba(0,0,0,0)",
    font: { family: FONT, size: 13, color: css("--ink") }, showlegend: false, hovermode: "x unified",
    hoverlabel: { bgcolor: css("--page"), bordercolor: css("--soft"), font: { family: FONT, color: css("--ink") } },
    xaxis: { ...axis, showgrid: false, type: "category", nticks: 8, ...xaxis }, yaxis: { ...axis, nticks: 5, ...yaxis }, ...rest,
  };
}
const CONFIG = { displayModeBar: false, responsive: true };
const line = (color, more = {}) => ({ color, width: 2.5, shape: "linear", ...more });

// One tick per year, at its first quarter.
function yearTicks(quarters, every = 1) {
  const firsts = quarters.filter((q) => q.endsWith("Q1") && Number(q.slice(0, 4)) % every === 0);
  return { categoryorder: "array", categoryarray: quarters.map(pretty), range: [-0.3, quarters.length - 0.7], tickangle: 0, tickvals: firsts.map(pretty), ticktext: firsts.map((q) => q.slice(0, 4)) };
}

function projection(id, { past, pastX, base, shock, band, minimum, span, digits = 1 }) {
  const last = pastX[pastX.length - 1];
  const nextX = nextQuarters(last, HORIZON);
  const joinX = [last, ...nextX].map(pretty);
  const end = past[past.length - 1];
  const tip = `%{y:.${digits + 1}f}%`;
  const traces = [];
  if (band) {
    traces.push({ x: joinX, y: [end, ...band.low], mode: "lines", line: { width: 0 }, hoverinfo: "skip" },
      { x: joinX, y: [end, ...band.high], mode: "lines", line: { width: 0 }, fill: "tonexty", fillcolor: css("--band"), hoverinfo: "skip" });
  }
  traces.push({ x: pastX.map(pretty), y: past, name: "Actual", mode: "lines", line: line(css("--past")), hovertemplate: tip },
    { x: joinX, y: [null, ...base].map((v, i) => (i ? v : end)), name: "No shock", mode: "lines", line: line(css("--base"), { dash: "dot" }), hovertemplate: tip },
    { x: joinX, y: [end, ...shock], name: "Your scenario", mode: "lines", line: line(css("--shock"), { width: 3 }), hovertemplate: tip });
  const everything = [...past, ...base, ...shock, ...(band ? [...band.low, ...band.high] : []), ...(minimum ? [minimum] : [])].filter((v) => v != null);
  let lo = Math.min(...everything), hi = Math.max(...everything);
  // Keep a small change looking small.
  if (hi - lo < span) { const middle = (hi + lo) / 2; lo = middle - span / 2; hi = middle + span / 2; }
  const pad = (hi - lo) * 0.1;
  const finals = { base: base[HORIZON - 1], shock: shock[HORIZON - 1] };
  const apart = Math.abs(finals.base - finals.shock) > (hi - lo + 2 * pad) * 0.09;
  const label = (y, bold) => ({ x: joinX[HORIZON], y, text: bold ? `<b>${fixed(y, digits)}%</b>` : `${fixed(y, digits)}%`, xanchor: "left", xshift: 6, showarrow: false, font: { color: css("--ink"), size: 13 } });
  const annotations = [label(finals.shock, true)];
  if (apart) annotations.push(label(finals.base, false));
  const shapes = [{ type: "line", xref: "x", yref: "paper", x0: pretty(last), x1: pretty(last), y0: 0, y1: 1, line: { color: css("--line"), width: 1 } }];
  if (minimum) {
    shapes.push({ type: "line", xref: "paper", x0: 0, x1: 1, y0: minimum, y1: minimum, line: { color: css("--soft"), width: 1.5, dash: "6px,4px" } });
    annotations.push({ xref: "paper", x: 0, y: minimum, text: `Required minimum ${minimum}%`, xanchor: "left", yanchor: "bottom", showarrow: false, font: { color: css("--soft"), size: 12.5 } });
  }
  Plotly.react(id, traces, layout({ xaxis: yearTicks([...pastX, ...nextX]), yaxis: { range: [lo - pad, hi + pad] }, annotations, shapes }), CONFIG);
}

function recent(series, count = 20) {
  const values = H.series[series];
  let end = values.length;
  while (end && values[end - 1] == null) end--;
  return { past: values.slice(Math.max(0, end - count), end), pastX: H.quarters.slice(Math.max(0, end - count), end) };
}

// ---------- pages

function table(id, head, rows, textColumns = [], caption = "") {
  const cell = (v, i, tag) => `<${tag}${textColumns.includes(i) ? ' class="text"' : ""}${tag === "th" && i === 0 ? ' scope="row"' : ""}>${v}</${tag}>`;
  $(id).innerHTML = `${caption ? `<caption>${caption}</caption>` : ""}<thead><tr>${head.map((h, i) => `<th scope="col"${textColumns.includes(i) ? ' class="text"' : ""}>${h}</th>`).join("")}</tr></thead><tbody>${
    rows.map((r) => `<tr>${r.map((v, i) => cell(v, i, i ? "td" : "th")).join("")}</tr>`).join("")}</tbody>`;
}

function resultRows(r, start, words) {
  const at = [3, 7, 11];
  const sum = (n) => r.loss_bn.slice(0, n + 1).reduce((a, b) => a + b, 0);
  const money = (v) => (v >= 100 ? v.toLocaleString("en-MY", { maximumFractionDigits: 0 }) : v.toFixed(1));
  return [
    [words.ratio, fixed(start.npl_pct, 2), ...at.flatMap((t) => [fixed(start.npl_pct, 2), `<b>${fixed(r.npl_pct[t], 2)}</b>`])],
    [`${words.bad}, RM billion`, money((start.npl_pct / 100) * start.loans_bn), ...at.flatMap((t) => [money(r.base_npl_bn[t]), `<b>${money(r.npl_bn[t])}</b>`])],
    [`${words.growth}, %`, start.loan_growth_yoy == null ? "" : fixed(start.loan_growth_yoy, 2), ...at.flatMap((t) => [fixed(r.base_loan_growth_yoy[t], 2), `<b>${fixed(r.loan_growth_yoy[t], 2)}</b>`])],
    ["Capital ratio, %", fixed(start.car_pct, 2), ...at.flatMap((t) => [fixed(r.base_car_pct[t], 2), `<b>${fixed(r.car_pct[t], 2)}</b>`])],
    ["Extra credit losses so far, RM billion", "", ...at.flatMap((t) => ["0", `<b>${money(sum(t))}</b>`])],
  ];
}
const RESULT_HEAD = ["", "Now", "1 year, no shock", "1 year, scenario", "2 years, no shock", "2 years, scenario", "3 years, no shock", "3 years, scenario"];

let latest;
function renderSimulator() {
  const start = M.start;
  const r = (latest = run());
  const band = range(start, M.npl[state.lens].draws, M.loans.draws, M.order, state.shocks, options());
  $("headline").textContent = headline(r, start, "Malaysia’s bad loans").replace(/%\.$/, "% of lending.");
  const other = state.lens === "research" ? "history" : "research";
  const alt = Math.max(...run(start, {}, other).npl_pct);
  const cap = r.car_pct[HORIZON - 1];
  const room = cap < MINIMUM ? `below the ${MINIMUM}% banks must hold` : `above the ${MINIMUM}% banks must hold`;
  $("subline").textContent = condition()
    ? `After three years, bank capital is ${fixed(cap)}% of risk-weighted assets, ${room}. ${other === "history"
      ? `If bad loans reacted only as they have in Malaysia since 2007, they would peak at ${fixed(alt)}%.`
      : `If they reacted as IMF research finds, the peak would be ${fixed(alt)}%.`}`
    : "Pick a scenario or move a slider to see what could change.";
  projection("c-npl", { ...recent("npl_pct"), base: Array(HORIZON).fill(start.npl_pct), shock: r.npl_pct, band: band.npl_pct, span: 1 });
  projection("c-loans", { ...recent("loan_growth_yoy_pct"), base: r.base_loan_growth_yoy, shock: r.loan_growth_yoy, band: band.loan_growth_yoy, span: 4 });
  projection("c-car", { ...recent("car_pct"), base: r.base_car_pct, shock: r.car_pct, band: band.car_pct, minimum: MINIMUM, span: 4 });
  table("t-results", RESULT_HEAD, resultRows(r, start, { ratio: "Bad loans, % of all loans", bad: "Bad loans", growth: "Loan growth on a year earlier" }));
}

const CRISIS_PERIOD = ["2008Q4", "2009Q3"], COVID_PERIOD = ["2020Q2", "2021Q4"];
// Shading from the start of the first quarter to the end of the last. x: the chart's quarters, as shown.
const period = (x, from, to, colour) => ({ type: "rect", xref: "x", yref: "paper", x0: x.indexOf(pretty(from)) - 0.5, x1: x.indexOf(pretty(to)) + 0.5, y0: 0, y1: 1, fillcolor: css(colour), line: { width: 0 }, layer: "below" });

// Named as on the Simulator tab, with the unit.
const SERIES = [
  ["gdp_yoy_pct", "Economic Growth (% on a year earlier)", 1], ["unemployment_pct", "Unemployment (%)", 1], ["cpi_yoy_pct", "Inflation (% on a year earlier)", 1],
  ["opr_eoq_pct", "Overnight Policy Rate (%)", 2], ["usd_myr_avg", "Exchange rate (RM per US$)", 2], ["brent_usd_bbl", "Brent Oil Price (US$ per barrel)", 0],
  ["npl_pct", "Bad loans, % of all loans", 2], ["loan_growth_yoy_pct", "Loan growth on a year earlier, %", 1], ["car_pct", "Bank capital, % of risk-weighted assets", 1],
];
function renderHistory() {
  $("history").innerHTML = SERIES.map(([k, name]) => `<figure><figcaption>${name}</figcaption><div class="chart" id="h-${k}"></div></figure>`).join("");
  const x = H.quarters.map(pretty);
  for (const [k, name, d] of SERIES) {
    const y = H.series[k];
    let end = y.length - 1;
    while (y[end] == null) end--;
    Plotly.react(`h-${k}`, [{ x, y, name: "", mode: "lines", line: line(css("--past"), { width: 2 }), hovertemplate: `%{y:.${d}f}<extra></extra>` }],
      layout({ margin: { l: 38, r: 46, t: 8, b: 26 }, shapes: [period(x, ...CRISIS_PERIOD, "--gfc"), period(x, ...COVID_PERIOD, "--covid")],
        xaxis: yearTicks(H.quarters, 5),
        annotations: [{ x: x[end], y: y[end], text: `<b>${fixed(y[end], d)}</b>`, xanchor: "left", xshift: 5, showarrow: false, font: { size: 13 } }] }), CONFIG);
  }
}

const NAMES = {
  agriculture: "Agriculture", mining: "Mining", manufacturing: "Manufacturing", electricity_gas: "Electricity and gas", water_waste: "Water and waste",
  construction: "Construction", wholesale_retail: "Wholesale and retail", accommodation_food: "Hotels and restaurants", transport_storage: "Transport and storage",
  information_communication: "Information and communication", finance_insurance: "Finance and insurance", real_estate: "Real estate", professional_technical: "Professional services",
  administrative_support: "Administrative services", education_health_others: "Education, health and others", household: "Households", other_sectors: "Other",
  securities: "Buying securities", fixed_assets: "Vehicles and other fixed assets", residential_property: "Homes", non_residential_property: "Commercial property",
  personal_uses: "Personal use", credit_card: "Credit cards", working_capital: "Working capital", other_purposes: "Other", total: "All loans",
};
function renderSectors() {
  const by = document.querySelector("input[name=by]:checked").value;
  const { quarters, rows } = S[by];
  const last = quarters.length - 1;
  const items = rows.map((r) => ({ name: NAMES[r.id] || r.id, now: r.ratio[last], year: r.ratio[last] - r.ratio[last - 4], loans: r.loans_bn, bad: r.bad_bn, id: r.id }));
  const groups = items.filter((r) => r.id !== "total").sort((a, b) => a.now - b.now);
  const all = items.find((r) => r.id === "total");
  const worst = groups[groups.length - 1];
  $("sector-headline").textContent = by === "sector"
    ? `${worst.name} has the highest share of bad loans, at ${fixed(worst.now)}%, against ${fixed(all.now)}% for all lending.`
    : `By purpose, ${worst.name.toLowerCase()} has the highest share of bad loans, at ${fixed(worst.now)}%.`;
  $("c-sectors").style.height = `${groups.length * 30 + 50}px`;
  Plotly.react("c-sectors", [{ type: "bar", orientation: "h", x: groups.map((r) => r.now), y: groups.map((r) => r.name), marker: { color: css("--bar"), cornerradius: 4 },
    width: 0.62, text: groups.map((r) => `${fixed(r.now, 1)}%`), textposition: "outside", cliponaxis: false, textfont: { color: css("--ink") }, hovertemplate: "%{y}: %{x:.2f}%<extra></extra>" }],
  layout({ hovermode: "closest", margin: { l: 10, r: 50, t: 22, b: 10 }, xaxis: { type: "linear", showticklabels: false, showgrid: false, rangemode: "tozero" }, yaxis: { type: "category", automargin: true, showgrid: false, nticks: 0, dtick: 1, tickfont: { color: css("--ink"), size: 13 } },
    shapes: [{ type: "line", yref: "paper", x0: all.now, x1: all.now, y0: 0, y1: 1, layer: "below", line: { color: css("--soft"), width: 1.5, dash: "6px,4px" } }],
    annotations: [{ yref: "paper", x: all.now, y: 1, yanchor: "bottom", text: `All loans ${fixed(all.now, 1)}%`, showarrow: false, font: { color: css("--soft"), size: 12.5 } }] }), CONFIG);
  table("t-sectors", ["", "Loans, RM billion", "Bad loans, RM billion", `Bad loans, %, ${pretty(quarters[last])}`, "Change in a year, points"],
    [...groups].reverse().concat(all).map((r) => [r.name, r.loans.toLocaleString("en-MY", { minimumFractionDigits: 1 }), r.bad.toFixed(1), r.now.toFixed(2), signed(r.year, 2)]));
}

function renderAccuracy() {
  const score = (v, h) => M.backtest.scores.find((s) => s.variable === v && s.quarters_ahead === h);
  const n4 = score("npl", 4), l4 = score("loans", 4);
  const against = (error, simple) => {
    const gap = error / simple - 1;
    if (Math.abs(gap) <= 0.05) return "About as accurate as";
    const word = gap < 0 ? "more accurate than" : "less accurate than";
    return Math.abs(gap) <= 0.1 ? `Slightly ${word}` : word[0].toUpperCase() + word.slice(1);
  };
  const missed = (error, simple) => `(typical error ${error.toFixed(2)} points, against ${simple.toFixed(2)})`;
  const t = M.backtest.one_year;
  const during = t.target.map((q, i) => (q >= COVID_PERIOD[0] && q <= COVID_PERIOD[1] ? i : -1)).filter((i) => i >= 0);
  const highest = (k) => fixed(Math.max(...during.map((i) => t[k][i])));
  const [a, b] = M.bnm;
  const milder = [a, b].every((s) => s.end < s.bnm) ? "Milder" : [a, b].every((s) => s.end > s.bnm) ? "Harsher" : "Mixed";
  const effects = [["gdp", "1 point"], ["unemployment", "1 point"], ["opr", "1 point"], ["cpi", "1 point"], ["usd_myr", "10%"], ["oil", "10%"]];
  // Effect over a year on the bad loan ratio, in points, from today's ratio.
  const p = M.start.npl_pct / 100;
  const yearly = (k, c) => { const x = { usd_myr: 100 * Math.log(1.1), oil: 100 * Math.log(1.1) }[k] || 1; return 100 / (1 + Math.exp(-(Math.log(p / (1 - p)) + (4 * c * x) / 100))) - 100 * p; };
  const show = (k, set) => { const s = set[k]; const ends = [yearly(k, s.low), yearly(k, s.high)]; return s.low === s.high ? "Not used" : `${signed(yearly(k, s.mean), 2)} <span>(${signed(ends[0], 2)} to ${signed(ends[1], 2)})</span>`; };
  $("accuracy").innerHTML = `
  <p>Don’t use the simulator to predict an exact figure.</p>
  <h2>Key Findings</h2>
  <div class="scroll"><table id="t-summary" class="answers"></table></div>
  <h2>Would It Have Predicted the Past?</h2>
  <p>We replayed every quarter since the end of 2013, using only the data up to that point, to see how close the simulator would have come. To be useful, it should beat a simple guess: that bad loans stay the same and lending keeps growing at its recent pace.</p>
  <p>We tested bad loans in two ways: using IMF research on other countries, which is the simulator’s normal setting, and using Malaysia’s own record since 2007. This choice doesn’t affect loan growth, so its results are the same for both.</p>
  <div class="scroll"><table id="t-scores" class="centred"></table></div>
  <p><strong>${n4.research > 1.05 * n4.simple ? "The default setting is the less accurate one for everyday forecasts of bad loans." : "The default setting holds up well for everyday forecasts of bad loans."}</strong> During COVID-19 it pointed to bad loans of up to ${highest("npl_research")}%, while the actual ratio went no higher than ${highest("npl_actual")}%, helped by repayment holidays. It is still the default because it is the more cautious choice for testing a severe recession. Malaysia’s own record since 2007 would suggest that recessions barely matter.</p>
  <p class="key"><span>Actual</span><span class="k-shock">Forecast made a year earlier</span><span class="k-base">Simple guess</span><span class="k-covid">COVID-19 period, left out of the scores</span></p>
  <figure><figcaption>Bad loans, % of all loans (Default setting, published IMF research)</figcaption><div id="c-research" class="chart"></div></figure>
  <figure><figcaption>Bad loans, % of all loans (Malaysia’s record since 2007)</figcaption><div id="c-record" class="chart"></div></figure>
  <figure><figcaption>Loan growth on a year earlier, %</figcaption><div id="c-growth" class="chart"></div></figure>
  <h2>How Does It Compare With Bank Negara’s Stress Test?</h2>
  <p>Bank Negara publishes two severe scenarios running to the end of 2028. Both are under “Scenario Selection” on the Simulator tab. The effects on bad loans were not adjusted to match its results.</p>
  <figure><figcaption>Bad loans, % of all loans</figcaption><div id="c-bnm" class="chart"></div></figure>
  <div class="scroll"><table id="t-bnm" class="centred"></table></div>
  <p>${milder === "Milder" ? "The simulator is milder than Bank Negara, mainly because bad loans clear over time." : "The simulator lets bad loans clear over time."} If they never cleared, the figures would be ${fixed(a.end_no_clearing)}% and ${fixed(b.end_no_clearing)}%. Bank Negara publishes only each scenario’s worst points and covers risks left out here, so the two are only roughly comparable.</p>
  <h2>What Makes Bad Loans Rise or Fall?</h2>
  <p>Malaysia’s own record shows almost no link between the economy and bad loans since 2007. Old bad loans were being cleared through the 2008–09 crisis, and repayment holidays covered COVID-19. Assuming the next recession will be as painless would be unwise, so the simulator starts from published IMF research on 26 advanced economies. You can switch to Malaysia’s record under “Change the assumptions”.</p>
  <div class="scroll"><table id="t-effects" class="centred"></table></div>
  <p class="note">Each figure shows how much bad loans would change, in percentage points, if the change on the left lasted a year. The brackets show the likely range: eight in ten of our estimates fall inside it. The IMF research numbers come from a 2011 study of 26 advanced economies (<a href="https://www.imf.org/external/pubs/ft/wp/2011/wp11161.pdf">Nkusu, 2011, Table 2</a>), scaled to Malaysia’s usual level of bad loans, about 1.8%.</p>
  <h2>Limitations</h2>
  <ul class="limits">
    <li><strong>Bank capital has not been tested on the past.</strong> Only bad loans and loan growth have. The capital results depend on those two, plus assumptions about losses and profits that you can change on the Simulator tab.</li>
    <li><strong>The past test is easier than real forecasting.</strong> The simulator was told what the economy did next. The test checks how well it links the economy to banks, not whether it can predict the economy.</li>
    <li><strong>The default setting comes from other countries.</strong> The IMF study covers 26 advanced economies, and Malaysia was not one of them. Malaysian borrowers and banks may react more strongly or less strongly.</li>
    <li><strong>Malaysia’s own record holds few crises.</strong> Since 2007 there have been two: 2008–09, when old bad loans were still being cleared, and COVID-19, when repayment holidays hid the strain. Neither shows clearly what a severe recession would do today.</li>
    <li><strong>Severe shocks may do more damage than the simulator shows.</strong> Its effects are averages over mostly ordinary years. In a deep recession, job losses, falling prices and tighter lending can feed on each other.</li>
    <li><strong>The exchange rate’s effect on loan growth is uncertain.</strong> The ringgit weakened over many of the years in which loan growth slowed. The two may simply have happened together, without one causing the other.</li>
    <li><strong>Some gains, losses and rescues are left out.</strong> Gains and losses on bonds and shares, bank failures and government support, such as new repayment holidays, are not modelled.</li>
    <li><strong>Slower lending never makes banks look safer.</strong> Risk-weighted assets follow the “no shock” path, so banks get no capital relief from lending less. In a real recession, loans can also become riskier, which would lower the capital ratio further.</li>
    <li><strong>All shocks arrive at once and at full size.</strong> Real ones usually build up over several quarters and may not come together, so the timing of the results is only a rough guide.</li>
    <li><strong>Results are for the whole banking system.</strong> They are national averages. A single bank could do much better or worse, depending on who it lends to.</li>
  </ul>`;
  table("t-summary", ["What We Tested?", "What We Found?"], [
    ["Bad loans, 1 year ahead: default setting", `<b>${against(n4.research, n4.simple)}</b> assuming no change ${missed(n4.research, n4.simple)}`],
    ["Bad loans, 1 year ahead: Malaysia’s record", `<b>${against(n4.model, n4.simple)}</b> assuming no change ${missed(n4.model, n4.simple)}`],
    ["Loan growth, 1 year ahead", `<b>${against(l4.model, l4.simple)}</b> a simple guess ${missed(l4.model, l4.simple)}`],
    ["Severe recessions, compared with Bank Negara", `<b>${milder}</b> (bad loans of ${fixed(a.end)}% against ${fixed(a.bnm)}%, and ${fixed(b.end)}% against ${fixed(b.bnm)}%)`],
    ["Bank capital", "<b>Not tested</b> on the past"],
  ], [1], "Table 1: Summary of the findings");
  const ahead = (h) => `${h === 1 ? "1 quarter" : `${h / 4} year${h > 4 ? "s" : ""}`} ahead`;
  // Everything within 5% of the smallest error counts as equally close.
  const closest = (options) => { const best = Math.min(...options.map(([, e]) => e)); return options.filter(([, e]) => e <= 1.05 * best).map(([n]) => n).join(" and "); };
  table("t-scores", ["Typical Error (Percentage Points)", "Default setting", "Malaysia’s record", "Simple guess", "Closest"], ["npl", "loans"].flatMap((v) => [1, 4, 8].map((h) => {
    const s = score(v, h);
    return [`${v === "npl" ? "Bad loans" : "Total loan growth"}, ${ahead(h)}`, (s.research ?? s.model).toFixed(2), s.model.toFixed(2), s.simple.toFixed(2),
      closest(v === "npl" ? [["Default setting", s.research], ["Malaysia’s record", s.model], ["Simple guess", s.simple]] : [["Simulator", s.model], ["Simple guess", s.simple]])];
  })), [], "Table 2: How far forecasts were from what happened (smaller is better)");
  table("t-bnm", ["Bad loans, % of all loans", "Bank Negara, end of 2028", "Simulator, after three years", "Simulator, peak"],
    [["AS1, sharp recession", a.bnm.toFixed(1), a.end.toFixed(1), a.peak.toFixed(1)], ["AS2, long recession", b.bnm.toFixed(1), b.end.toFixed(1), b.peak.toFixed(1)]], [], "Table 3: Bad loans in Bank Negara’s two severe scenarios");
  table("t-effects", ["", "Default setting", "Malaysia’s record"], effects.map(([k, size]) => [`${CONTROLS[k].label}, ${size} higher`, show(k, M.npl.research.summary), show(k, M.npl.history.summary)]), [], "Table 4: How bad loans change when the economy changes");
  const x = t.target.map(pretty);
  const pastTest = (id, model, simple, actual, d) => Plotly.react(id, [
    { x, y: t[simple], name: "Simple guess", mode: "lines", line: line(css("--base"), { dash: "dot" }), hovertemplate: `%{y:.${d}f}%` },
    { x, y: t[model], name: "Forecast", mode: "lines", line: line(css("--shock")), hovertemplate: `%{y:.${d}f}%` },
    { x, y: t[actual], name: "Actual", mode: "lines", line: line(css("--past")), hovertemplate: `%{y:.${d}f}%` },
  ], layout({ xaxis: yearTicks(t.target, 2), margin: { l: 38, r: 14, t: 8, b: 28 }, shapes: [period(x, ...COVID_PERIOD, "--covid")] }), CONFIG);
  pastTest("c-research", "npl_research", "npl_simple", "npl_actual", 2);
  pastTest("c-record", "npl_model", "npl_simple", "npl_actual", 2);
  pastTest("c-growth", "loans_model", "loans_simple", "loans_actual", 1);
  const bars = (name, key, color) => ({ type: "bar", name, x: ["AS1, sharp recession", "AS2, long recession"], y: [a[key], b[key]], marker: { color, cornerradius: 4 }, width: 0.22,
    text: [a[key], b[key]].map((v) => `${fixed(v)}%`), textposition: "outside", cliponaxis: false, textfont: { color: css("--ink") }, hovertemplate: `${name}: %{y:.1f}%<extra></extra>` });
  Plotly.react("c-bnm", [bars("Bank Negara, end of 2028", "bnm", css("--past")), bars("Simulator, after three years", "end", css("--shock")), bars("Simulator, peak", "peak", css("--peak"))],
    layout({ hovermode: "closest", barmode: "group", margin: { l: 38, r: 14, t: 44, b: 28 }, showlegend: true, legend: { orientation: "h", x: 0, y: 1.06, yanchor: "bottom" },
      xaxis: { tickfont: { color: css("--ink"), size: 13 } }, yaxis: { rangemode: "tozero", ticksuffix: "%" } }), CONFIG);
}

function renderMethod() {
  const u = M.quarters_used;
  $("method").innerHTML = `
  <p>A weekly job downloads the latest official figures, checks them, updates the models and rebuilds this site. Data now run to <strong>${pretty(STATUS.latest_quarter)}</strong>. The last successful check was on <strong>${longDate(STATUS.last_successful_check)}</strong>.</p>
  <h2>How a scenario is worked out</h2>
  <ol>
    <li><strong>Bad loans.</strong> Growth, unemployment and the OPR push the bad loan ratio up or down each quarter. The gap from today then closes by about ${fixed(-100 * M.npl.research.coef.own, 0)}% a quarter, Malaysia’s own pace since 2007.</li>
    <li><strong>Loan growth.</strong> Starts from the average of the last two years and responds to all six inputs, using effects estimated from Malaysian data.</li>
    <li><strong>Losses.</strong> A share of the extra bad loans is lost, 40% unless you change it. Bank Negara’s own stress test implies roughly that for lending in Malaysia.</li>
    <li><strong>Capital.</strong> Those losses come off bank capital, which otherwise grows at its average pace over the last five years (RM${M.start.capital_added_q_bn.toFixed(1)} billion a quarter). The ${MINIMUM}% line is the 8% minimum plus the 2.5% conservation buffer.</li>
  </ol>
  <h2>How the effects were estimated</h2>
  <p>The Malaysian effects come from Bayesian regressions in PyMC, fitted to ${u.npl} quarters for bad loans and ${u.loans} for loan growth. They start from the research values, or from small effects where no research was available, and let the data revise them. Errors follow a Student-t distribution so odd quarters count for less. Ordinary regressions in statsmodels are run alongside as a check. The ranges come from ${M.npl.research.draws.length} draws of the estimates.</p>
  <h2>Data</h2>
  <ul>
    <li>Department of Statistics Malaysia: growth, inflation, unemployment</li>
    <li>Bank Negara Malaysia: OPR, exchange rate, bank capital, loans by sector and purpose</li>
    <li>International Monetary Fund: loans, bad loans, bank profits, early unemployment and capital</li>
    <li>U.S. Energy Information Administration, through FRED: Brent oil</li>
    <li>Asian Development Bank: growth before 2016</li>
  </ul>
  <p>“Bad loans” means gross impaired or non-performing loans. <a href="glossary.pdf" download="Glossary - Malaysia Banking Scenario Simulator.pdf">Glossary (PDF)</a>, <a href="${REPO}/blob/main/data/README.md">Definitions and known issues</a>, <a href="${REPO}/blob/main/data/ATTRIBUTION.md">credits and reuse terms</a>, <a href="${REPO}/tree/main/data/clean">download the data</a>.</p>`;
}

const PAGES = { simulator: renderSimulator, history: renderHistory, sectors: renderSectors, accuracy: renderAccuracy, method: renderMethod };
const FOLLOWS_SCENARIO = new Set(["simulator"]); // redrawn on each visit, since the sliders change them

// ---------- controls and links

function encode() {
  const q = new URLSearchParams();
  for (const k of ORDER) if (state.shocks[k]) q.set(k, state.shocks[k]);
  q.set("lasts", state.lasts);
  if (state.lens !== "research") q.set("lens", state.lens);
  if (!state.clearing) q.set("clearing", "0");
  if (state.loss !== 40) q.set("loss", state.loss);
  if (state.profit) q.set("profit", state.profit);
  return `${location.href.split("#")[0]}#simulator?${q}`;
}
const clamp = (v, lo, hi, or) => (Number.isFinite(v) ? Math.min(hi, Math.max(lo, v)) : or);
function decode(text) {
  const q = new URLSearchParams(text);
  for (const k of ORDER) state.shocks[k] = clamp(parseFloat(q.get(k)), CONTROLS[k].min, CONTROLS[k].max, 0);
  state.lasts = q.get("lasts") === "8" ? 8 : 4;
  state.lens = q.get("lens") === "history" ? "history" : "research";
  state.clearing = q.get("clearing") !== "0";
  state.loss = clamp(parseFloat(q.get("loss")), 10, 90, 40);
  state.profit = clamp(parseFloat(q.get("profit")), 0, 100, 0);
  state.preset = "";
}

function showControls() {
  for (const k of ORDER) {
    const c = CONTROLS[k], v = state.shocks[k];
    $(`s-${k}`).value = v;
    $(`o-${k}`).textContent = signed(v, c.d) + c.unit;
    $(`n-${k}`).textContent = v ? c.now(M.start.macro[k], v) : c.now(M.start.macro[k], v).split(",")[0];
  }
  document.querySelector(`input[name=lasts][value="${state.lasts}"]`).checked = true;
  document.querySelector(`input[name=lens][value="${state.lens}"]`).checked = true;
  $("clearing").checked = state.clearing;
  $("loss").value = state.loss; $("loss-out").textContent = `${state.loss}%`;
  $("profit").value = state.profit; $("profit-out").textContent = `${state.profit}%`;
  const preset = M.presets.find((p) => p.id === state.preset);
  $("preset").value = preset ? preset.id : "";
  $("preset-note").textContent = preset ? preset.note : 'Move a slider to ask "what if?"';
}

function usePreset(id) {
  const p = M.presets.find((x) => x.id === id);
  if (!p) return;
  state.preset = id;
  for (const k of ORDER) state.shocks[k] = clamp(p.shocks[k], CONTROLS[k].min, CONTROLS[k].max, 0);
  state.lasts = p.lasts;
}

let queued = false;
function update() {
  showControls();
  if (queued) return;
  queued = true;
  requestAnimationFrame(() => { queued = false; renderSimulator(); });
}

function buildControls() {
  $("preset").innerHTML = `<option value="">Custom</option>${M.presets.map((p) => `<option value="${p.id}">${p.name}</option>`).join("")}`;
  $("sliders").innerHTML = ORDER.map((k) => { const c = CONTROLS[k]; return `<div class="slider"><label for="s-${k}">${c.label}</label><output id="o-${k}" for="s-${k}"></output><input type="range" id="s-${k}" min="${c.min}" max="${c.max}" step="${c.step}" aria-describedby="n-${k}"><span class="was" id="n-${k}"></span></div>`; }).join("");
  for (const k of ORDER) $(`s-${k}`).addEventListener("input", (e) => { state.shocks[k] = Number(e.target.value); state.preset = ""; update(); });
  $("preset").addEventListener("change", (e) => { usePreset(e.target.value); update(); });
  for (const r of document.querySelectorAll("input[name=lasts]")) r.addEventListener("change", () => { state.lasts = Number(r.value); state.preset = ""; update(); });
  for (const r of document.querySelectorAll("input[name=lens]")) r.addEventListener("change", () => { state.lens = r.value; update(); });
  $("clearing").addEventListener("change", (e) => { state.clearing = e.target.checked; update(); });
  $("loss").addEventListener("input", (e) => { state.loss = Number(e.target.value); update(); });
  $("profit").addEventListener("input", (e) => { state.profit = Number(e.target.value); update(); });
  $("controls").addEventListener("submit", (e) => e.preventDefault());
  $("reset").addEventListener("click", () => { for (const k of ORDER) state.shocks[k] = 0; state.preset = ""; update(); });
  $("share").addEventListener("click", async () => {
    const link = encode();
    try { await navigator.clipboard.writeText(link); $("share").textContent = "Link copied"; }
    catch { history.replaceState(null, "", link); $("share").textContent = "Link is in the address bar"; }
    setTimeout(() => { $("share").textContent = "Copy link to this scenario"; }, 2500);
  });
  for (const r of document.querySelectorAll("input[name=by]")) r.addEventListener("change", renderSectors);
  $("download").addEventListener("click", () => {
    const quarters = nextQuarters(M.start.quarter, HORIZON);
    const cols = ["npl_pct", "npl_bn", "loans_bn", "loan_growth_yoy", "car_pct", "loss_bn", "base_npl_bn", "base_loans_bn", "base_loan_growth_yoy", "base_car_pct"];
    const lines = [["quarter", ...cols].join(","), ...quarters.map((q, t) => [q, ...cols.map((c) => latest[c][t].toFixed(4))].join(","))];
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([lines.join("\n") + "\n"], { type: "text/csv" }));
    a.download = "scenario.csv";
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  });
}

function route(first = false) {
  const [name, query] = location.hash.slice(1).split("?");
  const page = PAGES[name] ? name : "simulator";
  if (query && page === "simulator") { decode(query); showControls(); }
  for (const key of Object.keys(PAGES)) $(`page-${key}`).hidden = key !== page;
  for (const a of document.querySelectorAll(".top nav a")) { if (a.hash === `#${page}`) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current"); }
  if (FOLLOWS_SCENARIO.has(page) || !drawn.has(page)) PAGES[page]();
  drawn.add(page);
  if (!first) { window.scrollTo(0, 0); $("main").focus({ preventScroll: true }); }
}

// The offline copy carries its figures inside the page.
async function load(name) {
  if (globalThis.EMBEDDED) return EMBEDDED[name];
  const reply = await fetch(`data/${name}.json`, { cache: "no-cache" });
  if (!reply.ok) throw new Error(`${name}: ${reply.status}`);
  return reply.json();
}

try {
  [M, H, S, STATUS] = await Promise.all(["models", "history", "sectors", "status"].map(load));
  usePreset("worked");
  buildControls();
  showControls();
  $("asof").textContent = `Data updated as of ${longDate(STATUS.last_successful_check)}`;
  await document.fonts.ready;
  route(true);
  window.addEventListener("hashchange", () => { if (location.hash !== "#main") route(); });
  matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => { drawn.clear(); route(true); });
} catch (error) {
  $("headline").textContent = "The figures did not load.";
  $("problem").hidden = false;
  $("problem").textContent = "Check your connection and reload the page. If it keeps happening, the data files may be missing from the site.";
  console.error(error);
}
