// Dashboard charts. Colours are read from the active theme's CSS variables, so
// the charts are rebuilt whenever the theme dropdown changes.
(function () {
  const data = JSON.parse(document.getElementById("chart-data").textContent);
  let charts = [];

  function draw() {
    charts.forEach(chart => chart.destroy());
    charts = [];

    const styles = getComputedStyle(document.documentElement);
    const css = name => styles.getPropertyValue(name).trim();
    const series = [css("--chart-1"), css("--chart-2"), css("--chart-3")];
    const muted = css("--muted");
    const surface = css("--card-bg");

    Chart.defaults.color = muted;
    Chart.defaults.borderColor = css("--border");
    Chart.defaults.font.family = css("--sans");

    function add(id, config) {
      const canvas = document.getElementById(id);
      if (!canvas) return;
      config.options = Object.assign({ responsive: true, maintainAspectRatio: false, animation: false }, config.options);
      charts.push(new Chart(canvas, config));
    }

    const countAxis = { beginAtZero: true, ticks: { precision: 0 } };
    const plainAxis = { grid: { display: false } };

    add("monthlyChart", {
      type: "line",
      data: {
        labels: data.monthly.labels,
        datasets: [["Patients", "patients", "circle"], ["UA", "ua", "rect"], ["X-ray", "xray", "triangle"]]
          .map(([label, key, pointStyle], i) => ({
            label, data: data.monthly[key], pointStyle,
            borderColor: series[i], backgroundColor: series[i], borderWidth: 2, pointRadius: 4,
          })),
      },
      options: {
        interaction: { mode: "index", intersect: false },
        scales: { x: plainAxis, y: countAxis },
        plugins: { legend: { labels: { usePointStyle: true } } },
      },
    });

    // Pie/doughnut legends carry the counts, so identity never relies on colour alone.
    function doughnut(id, set, colors) {
      add(id, {
        type: "doughnut",
        data: {
          labels: set.labels.map((label, i) => `${label}: ${set.values[i]}`),
          datasets: [{ data: set.values, backgroundColor: colors, borderColor: surface, borderWidth: 2 }],
        },
        options: {
          plugins: {
            legend: { position: "right" },
            tooltip: { callbacks: { label: item => ` ${item.label}` , title: () => "" } },
          },
        },
      });
    }
    doughnut("sexChart", data.sex, [series[0], series[2], muted]);
    doughnut("reportChart", data.reports, [series[1], series[2]]);

    function bar(id, set, label, horizontal) {
      add(id, {
        type: "bar",
        data: {
          labels: set.labels,
          datasets: [{ label, data: set.values, backgroundColor: series[0], borderRadius: 4, maxBarThickness: 36 }],
        },
        options: {
          indexAxis: horizontal ? "y" : "x",
          scales: horizontal ? { x: countAxis, y: plainAxis } : { x: plainAxis, y: countAxis },
          plugins: { legend: { display: false } },
        },
      });
    }
    bar("ageChart", data.ages, "Patients", false);
    bar("doctorChart", data.doctors, "UA results", true);
  }

  draw();
  document.addEventListener("themechange", draw);
})();
