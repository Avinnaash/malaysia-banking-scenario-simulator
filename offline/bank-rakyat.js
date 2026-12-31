// The Bank Rakyat page. scripts/build_offline.py adds this to the site's own
// code to make the offline version. It is not part of the published site.

let rakyatScale = 1;

function renderRakyat() {
  const { start, history } = EMBEDDED.bank_rakyat;
  const r = run(start, { scale: rakyatScale });
  $("rk-headline").textContent = headline(r, start, "Bank Rakyat’s impaired financing").replace("stay ", "stays ").replace(" climb ", " climbs ").replace(" ease ", " eases ");
  $("rk-scenario").innerHTML = ORDER.map((k) => `<dt>${CONTROLS[k].label}</dt><dd>${signed(state.shocks[k], CONTROLS[k].d)}${CONTROLS[k].unit}</dd>`).join("")
    + `<dt>Lasts</dt><dd>${state.lasts === 4 ? "One year" : "Two years"}</dd>`;
  $("rk-scale-out").textContent = `${rakyatScale.toFixed(1)}×`;
  const from = history.quarters.indexOf("2023Q4");
  const past = { pastX: history.quarters.slice(from), past: history.impaired_pct.slice(from) };
  projection("c-rk-npl", { ...past, base: Array(HORIZON).fill(start.npl_pct), shock: r.npl_pct, span: 1 });
  projection("c-rk-car", { ...past, past: history.capital_pct.slice(from), base: r.base_car_pct, shock: r.car_pct, span: 4 });
  table("t-rakyat", RESULT_HEAD, resultRows(r, start, { ratio: "Impaired financing, % of all financing", bad: "Impaired financing", growth: "Financing growth on a year earlier" }));
  if (drawn.has("rakyat")) return;
  const x = history.quarters.map(quarterDate);
  const tip = "%{y:.2f}%";
  const end = x.length - 1;
  const tag = (y, text) => ({ x: x[end], y, text, xanchor: "left", xshift: 9, showarrow: false, font: { size: 13, color: css("--ink") } });
  const mark = (color) => ({ size: 8, color, line: { width: 2, color: css("--page") } });
  Plotly.react("c-rk-history", [
    { x, y: history.national_pct, name: "All banks", mode: "lines+markers", line: line(css("--base")), marker: mark(css("--base")), hovertemplate: tip },
    { x, y: history.impaired_pct, name: "Bank Rakyat", mode: "lines+markers", line: line(css("--past")), marker: mark(css("--past")), hovertemplate: tip },
  ], layout({ margin: { l: 38, r: 100, t: 10, b: 30 }, xaxis: { type: "date", hoverformat: "%B %Y", tickvals: ["2018-12-30", "2020-12-30", "2022-12-30", "2024-12-30"], ticktext: ["End 2018", "End 2020", "End 2022", "End 2024"] }, yaxis: { rangemode: "tozero" }, annotations: [tag(history.national_pct[end], "All banks"), tag(history.impaired_pct[end], "Bank Rakyat")] }), CONFIG);
  table("t-rk-sources", ["Quarter", "Bank Rakyat, %", "All banks, %", "Source for Bank Rakyat"],
    history.quarters.map((q, i) => [pretty(q), history.impaired_pct[i].toFixed(2), history.national_pct[i].toFixed(2), `<a href="${history.urls[i]}">${history.sources[i]}</a>`]), [3]);
}

PAGES.rakyat = renderRakyat;
FOLLOWS_SCENARIO.add("rakyat");
$("rk-scale").addEventListener("input", (e) => { rakyatScale = Number(e.target.value); renderRakyat(); });
