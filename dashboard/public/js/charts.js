// Chart.js defaults + factories in the dashboard palette.
import { C } from "./theme.js";

export function setupCharts() {
  const d = window.Chart.defaults;
  d.color = C.muted;
  d.borderColor = C.border;
  d.font.family = '"Segoe UI", system-ui, sans-serif';
  d.font.size = 11;
  d.animation.duration = 250;
  d.plugins.legend.labels.boxWidth = 10;
  d.plugins.tooltip.backgroundColor = "#0b0d11";
  d.plugins.tooltip.borderColor = C.border2;
  d.plugins.tooltip.borderWidth = 1;
  d.elements.point.radius = 0;
  d.elements.line.tension = 0.25;
  d.maintainAspectRatio = false;
}

export function lineChart(canvas, datasets, opts = {}) {
  return new window.Chart(canvas, {
    type: "line",
    plugins: opts.plugins || [],
    data: { labels: [], datasets: datasets.map((ds) => ({ borderWidth: 1.8, fill: false, ...ds })) },
    options: {
      interaction: { mode: "index", intersect: false },
      scales: {
        x: { grid: { display: false }, ticks: { maxTicksLimit: 8 } },
        y: { grid: { color: C.border }, ...(opts.y || {}) },
        ...(opts.y2 ? { y2: { position: "right", grid: { display: false }, ...opts.y2 } } : {}),
      },
      plugins: { legend: { display: opts.legend ?? datasets.length > 1 }, ...(opts.extra?.plugins || {}) },
    },
  });
}

export function barChart(canvas, labels, datasets, opts = {}) {
  return new window.Chart(canvas, {
    type: "bar",
    data: { labels, datasets: datasets.map((d) => ({ borderRadius: 4, ...d })) },
    options: { scales: { x: { grid: { display: false } }, y: { grid: { color: C.border }, ...(opts.y || {}) } },
      plugins: { legend: { display: datasets.length > 1 } }, ...(opts.extra || {}) },
  });
}

export function scatterChart(canvas, datasets, opts = {}) {
  return new window.Chart(canvas, {
    type: "scatter",
    data: { datasets: datasets.map((d) => ({ pointRadius: 3, ...d })) },
    options: { scales: { x: { grid: { color: C.border }, title: { display: !!opts.x, text: opts.x } },
      y: { grid: { color: C.border }, title: { display: !!opts.y, text: opts.y } } } },
  });
}

// Fill a line chart from an array of readings
export function feed(chart, readings, labelFn, valueFns, max = 120) {
  const rs = readings.slice(-max);
  chart.data.labels = rs.map(labelFn);
  valueFns.forEach((fn, i) => { chart.data.datasets[i].data = rs.map(fn); });
  chart.update("none");
}

// Shade load-ON samples behind a chart (plugin)
export const loadBands = {
  id: "loadBands",
  beforeDatasetsDraw(chart, _args, opts) {
    const flags = opts.flags?.();
    if (!flags || !flags.length) return;
    const { ctx, chartArea: a, scales: { x } } = chart;
    ctx.save();
    flags.forEach((f, i) => {
      if (!f) return;
      const x0 = x.getPixelForValue(i - 0.5), x1 = x.getPixelForValue(i + 0.5);
      ctx.fillStyle = f === 2 ? "rgba(200,76,71,.16)" : "rgba(35,128,79,.10)";
      ctx.fillRect(Math.max(x0, a.left), a.top, Math.min(x1, a.right) - Math.max(x0, a.left), a.bottom - a.top);
    });
    ctx.restore();
  },
};
