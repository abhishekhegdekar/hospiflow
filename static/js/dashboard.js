(function () {
  "use strict";
  var el = document.getElementById("chart-data");
  if (!el || !window.Chart) return;
  var data = JSON.parse(el.textContent);

  var C = {
    teal: "#0f766e", tealSoft: "rgba(15,118,110,.12)", blue: "#0369a1", amber: "#d97706",
    rose: "#dc2626", green: "#16a34a", slate: "#94a3b8", grid: "#e9eef3"
  };
  function isDark() { return document.documentElement.getAttribute("data-bs-theme") === "dark"; }
  function themeColors() {
    return isDark()
      ? { text: "#94a3b8", grid: "#1f2a3d", teal: "#2dd4bf", tealSoft: "rgba(45,212,191,.14)" }
      : { text: "#5b6b7f", grid: "#e9eef3", teal: "#0f766e", tealSoft: "rgba(15,118,110,.12)" };
  }
  var T = themeColors();
  C.grid = T.grid; C.teal = T.teal; C.tealSoft = T.tealSoft;
  Chart.defaults.font.family = getComputedStyle(document.body).fontFamily;
  Chart.defaults.color = T.text;
  Chart.defaults.animation.duration = window.matchMedia("(prefers-reduced-motion: reduce)").matches ? 0 : 700;
  Chart.defaults.plugins.legend.labels.usePointStyle = true;
  Chart.defaults.plugins.legend.labels.boxWidth = 8;
  Chart.defaults.maintainAspectRatio = false;

  var rupee = new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", maximumFractionDigits: 0 });
  var axis = { grid: { color: C.grid }, border: { display: false }, ticks: { precision: 0 } };

  var charts = [];
  charts.push(new Chart(document.getElementById("chart-opd"), {
    type: "line",
    data: {
      labels: data.opd.labels,
      datasets: [{
        label: "Visits", data: data.opd.values, borderColor: C.teal, backgroundColor: C.tealSoft,
        fill: true, cubicInterpolationMode: "monotone", pointRadius: 3, pointBackgroundColor: C.teal
      }]
    },
    options: { plugins: { legend: { display: false } }, scales: { x: { grid: { display: false } }, y: axis } }
  }));

  charts.push(new Chart(document.getElementById("chart-revenue"), {
    type: "doughnut",
    data: {
      labels: data.revenue.labels,
      datasets: [{ data: data.revenue.values, backgroundColor: [C.teal, C.blue, C.amber, C.rose, C.green, C.slate], borderWidth: 0 }]
    },
    options: {
      cutout: "65%",
      plugins: {
        legend: { position: "bottom" },
        tooltip: { callbacks: { label: function (c) { return " " + c.label + ": " + rupee.format(c.parsed); } } }
      }
    }
  }));

  charts.push(new Chart(document.getElementById("chart-wards"), {
    type: "bar",
    data: {
      labels: data.wards.labels,
      datasets: [
        { label: "Occupied", data: data.wards.occupied, backgroundColor: C.rose, borderRadius: 6 },
        { label: "Cleaning", data: data.wards.cleaning, backgroundColor: C.amber, borderRadius: 6 },
        { label: "Available", data: data.wards.available, backgroundColor: C.green, borderRadius: 6 }
      ]
    },
    options: { plugins: { legend: { position: "bottom" } }, scales: { x: { stacked: true, grid: { display: false } }, y: Object.assign({ stacked: true }, axis) } }
  }));

  charts.push(new Chart(document.getElementById("chart-dept"), {
    type: "bar",
    data: { labels: data.dept.labels, datasets: [{ label: "Visits", data: data.dept.values, backgroundColor: C.blue, borderRadius: 6 }] },
    options: { indexAxis: "y", plugins: { legend: { display: false } }, scales: { x: axis, y: { grid: { display: false } } } }
  }));

  // Recolour the charts when the user switches between light and dark.
  document.addEventListener("hf:theme", function () {
    var t = themeColors();
    Chart.defaults.color = t.text;
    charts.forEach(function (chart) {
      Object.keys(chart.options.scales || {}).forEach(function (k) {
        var sc = chart.options.scales[k];
        if (sc.grid && sc.grid.display !== false) sc.grid.color = t.grid;
        if (sc.ticks) sc.ticks.color = t.text;
      });
      if (chart.options.plugins.legend && chart.options.plugins.legend.labels) chart.options.plugins.legend.labels.color = t.text;
      if (chart.config.type === "line") {
        var ds = chart.data.datasets[0];
        ds.borderColor = t.teal; ds.backgroundColor = t.tealSoft; ds.pointBackgroundColor = t.teal;
      }
      chart.update("none");
    });
  });
})();
