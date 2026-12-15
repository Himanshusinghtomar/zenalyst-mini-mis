/**
 * Present immutable server-calculated snapshots.
 * JavaScript formats values and draws trends; it does not calculate MIS figures.
 */
(() => {
  "use strict";

  const data = JSON.parse(document.getElementById("mis-data").textContent);
  const monthSelect = document.getElementById("month");
  const months = Object.keys(data.months).sort();
  const rupees = new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: 2,
  });
  const fields = [
    ["revenue", "Revenue", "SAP sales, before GST"],
    ["expenses", "Expenses", "SAP purchases, before GST"],
    ["net_cash_flow", "Net cash flow", "Bank credits less debits"],
    ["closing_bank_balance", "Closing bank", "Last statement balance"],
    ["receivables_outstanding", "Receivables outstanding", "Full gross until fully received"],
    ["payables_outstanding", "Payables outstanding", "Full gross until fully paid"],
    ["unreconciled_amount", "Unreconciled bank amount", "Absolute value of unlinked lines"],
    ["unreconciled_count", "Unreconciled bank lines", "No book link by month end"],
  ];

  function element(tag, text, className) {
    const node = document.createElement(tag);
    if (text !== undefined) node.textContent = text;
    if (className) node.className = className;
    return node;
  }

  function matchingRows(rows, inputId) {
    const term = document.getElementById(inputId).value.toLowerCase();
    return rows.filter((row) => Object.values(row).join(" ").toLowerCase().includes(term));
  }

  function renderExceptions(report) {
    const rows = matchingRows(report.exceptions, "exception-search");
    const body = document.getElementById("exceptions");
    body.replaceChildren();
    for (const row of rows) {
      const tableRow = element("tr");
      for (const field of ["source", "record_id", "exception_type", "note"]) {
        tableRow.append(element("td", row[field]));
      }
      body.append(tableRow);
    }
    document.getElementById("exception-count").textContent =
      `${rows.length} of ${report.exceptions.length} exceptions`;
    document.getElementById("no-exceptions").hidden = rows.length !== 0;
  }

  function renderMatches() {
    const rows = matchingRows(data.matches, "match-search");
    const body = document.getElementById("matches");
    body.replaceChildren();
    for (const row of rows.slice(0, 100)) {
      const tableRow = element("tr");
      const values = [
        row.match_id,
        `${row.left_source}: ${row.left_id}`,
        `${row.right_source}: ${row.right_id}`,
        `${row.match_type} (${row.confidence})`,
        row.reason,
      ];
      for (const text of values) tableRow.append(element("td", text));
      body.append(tableRow);
    }
    document.getElementById("match-count").textContent =
      `${rows.length} exported links across the run · independent of the month selector`;
  }

  function renderMetricCards(summary) {
    const cards = document.getElementById("metrics");
    cards.replaceChildren();
    for (const [field, label, hint] of fields) {
      const card = element("div", undefined, "card");
      const value = summary[field];
      const displayed = field === "unreconciled_count" ? String(value) : rupees.format(value);
      card.append(
        element("div", label, "label"),
        element("div", displayed, "value" + (value < 0 ? " negative" : "")),
        element("div", hint, "hint"),
      );
      cards.append(card);
    }
  }

  function renderVendors(vendors) {
    const list = document.getElementById("vendors");
    list.replaceChildren();
    for (const vendor of vendors) {
      const item = element("li");
      item.append(element("span", vendor.vendor), element("strong", rupees.format(vendor.net_amount)));
      list.append(item);
    }
    if (!list.childElementCount) list.append(element("li", "No purchases in this month"));
  }

  function renderSelectedMonth() {
    const report = data.months[monthSelect.value];
    renderMetricCards(report.summary);
    renderVendors(report.summary.top_5_vendors);
    renderExceptions(report);
    document.getElementById("status").textContent =
      `${report.exceptions.length} exceptions · ${monthSelect.value}`;
  }

  function svgNode(tag, attributes, text) {
    const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
    for (const [key, value] of Object.entries(attributes)) node.setAttribute(key, value);
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function renderTrend() {
    const chart = document.getElementById("trend");
    chart.setAttribute("viewBox", "0 0 580 230");
    const series = [
      ["revenue", "#087e75"],
      ["expenses", "#cf9c45"],
      ["net_cash_flow", "#6985ad"],
    ];
    const values = months.flatMap((month) =>
      series.map(([field]) => data.months[month].summary[field]),
    );
    const low = Math.min(0, ...values);
    const high = Math.max(1, ...values);
    const y = (value) => 190 - ((value - low) / (high - low)) * 160;
    const x = (index) => 55 + (index * 480) / Math.max(months.length - 1, 1);
    chart.append(svgNode("line", {
      x1: 40, y1: y(0), x2: 550, y2: y(0), stroke: "#c5d7d1", "stroke-dasharray": "4",
    }));
    for (const [field, color] of series) {
      chart.append(svgNode("polyline", {
        points: months.map((month, index) =>
          `${x(index)},${y(data.months[month].summary[field])}`).join(" "),
        fill: "none", stroke: color, "stroke-width": 3,
      }));
      months.forEach((month, index) => {
        const amount = data.months[month].summary[field];
        const point = svgNode("circle", { cx: x(index), cy: y(amount), r: 4, fill: color });
        point.append(svgNode("title", {}, `${month} ${field}: ${rupees.format(amount)}`));
        chart.append(point);
      });
    }
    months.forEach((month, index) => chart.append(svgNode("text", {
      x: x(index), y: 218, "text-anchor": "middle", fill: "#5a7175", "font-size": 11,
    }, month)));
    chart.append(svgNode("text", { x: 8, y: 15, fill: "#5a7175", "font-size": 10 },
      "INR · hover points for exact values"));
  }

  for (const month of months) {
    const label = new Date(`${month}-01T12:00:00`).toLocaleDateString("en-IN", {
      month: "long", year: "numeric",
    });
    const option = element("option", label);
    option.value = month;
    monthSelect.append(option);
  }
  monthSelect.value = months.at(-1);
  document.getElementById("run-id").textContent = data.run_id;
  document.getElementById("coverage").textContent =
    `Coverage ${months[0]} to ${months.at(-1)} · Offline report`;
  monthSelect.addEventListener("change", renderSelectedMonth);
  document.getElementById("exception-search").addEventListener("input", () =>
    renderExceptions(data.months[monthSelect.value]),
  );
  document.getElementById("match-search").addEventListener("input", renderMatches);
  renderSelectedMonth();
  renderMatches();
  renderTrend();
})();
