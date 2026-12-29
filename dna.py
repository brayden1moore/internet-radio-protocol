import io
import csv
import sqlite3
import colorsys
import threading
import datetime
from pathlib import Path
from flask import Flask, jsonify, request, Response

import genres
import station_stats
import match as radio_match
import time as _time

DB_PATH = Path("/var/www/internet-radio-protocol/plays.db")
app = Flask(__name__)

TABLE_COLS = ("ts, station, show, source, artist, title, acr_label, acr_genres, mb_genre, "
              "lf_tags, acr_release, mb_year, lf_playcount, matched, category, categories")

DEFAULT_ROW_LIMIT = 500

STYLE = """
<style>
@font-face{font-family:"Archivo Light";src:url("https://one.radio/assets/Archivo-Light.ttf") format("truetype");}
@font-face{font-family:"Archivo Bold";src:url("https://one.radio/assets/Archivo-Bold.ttf") format("truetype");}
@font-face{font-family:"Archivo SemiBold";src:url("https://one.radio/assets/Archivo-SemiBold.ttf") format("truetype");}
  body{
  letter-spacing: -0.05em;
  font:14px/1.4 "Archivo Light",system-ui,sans-serif;margin:0px;color:#111}
  h1{

        margin-left: 0px;
        letter-spacing: -0.05em;
        padding-bottom: 15px;
        font-family: "Archivo Bold";
        font-size: 34pt;
        color: black;
  }
  h2 {
      font-size: 1rem;
      margin: 0;
      border-bottom: 0px;
      padding: 3px 10px;
      font-family: "Archivo SemiBold";
      font-weight: normal !important;
   }
  table{border-collapse:collapse;width:100%;table-layout:fixed}
  th,td{text-align:left;padding:4px 10px;border-bottom:1px solid #eee;
        overflow:hidden;text-overflow:ellipsis}
  th{position:sticky;top:0;background:#fff;border-bottom:2px solid #ccc;
     cursor:pointer;user-select:none}
  th:hover{background:#f3f3f3}
  th.sorted-asc::after{content:" \\2191";color:#888}
  th.sorted-desc::after{content:" \\2193";color:#888}
  td.num{text-align:right;font-variant-numeric:tabular-nums}
  tr:hover{background:#fafafa}
  .miss{color:#999}

  table.summary td, table.summary th{white-space:nowrap}
  table.summary td.txt{white-space:normal}

  table.plays{table-layout:fixed}
  table.plays .c-time{width:11%}
  table.plays .c-station{width:9%}
  table.plays .c-source{width:7%}
  table.plays .c-artist{width:15%}
  table.plays .c-title{width:19%}
  table.plays .c-label{width:11%}
  table.plays .c-genre{width:14%}
  table.plays .c-year{width:5%}
  table.plays .c-plays{width:9%}
  table.plays td{white-space:nowrap}
  table.plays td.wrap{white-space:normal}

  .scroll{max-height:500px;overflow-y:auto;border:1px solid black}
  .scroll-x{overflow-x:auto}

  /* The stations table is wide (one column per genre), so it scrolls
     sideways instead of being squeezed to fit. */
  table.stations{table-layout:auto;width:max-content;min-width:100%}
  table.stations th,table.stations td{white-space:nowrap}
  table.stations td.txt{max-width:220px;overflow:hidden;text-overflow:ellipsis}
  table.stations .g{border-left:1px solid rgba(0,0,0,.05);text-align:center}
  table.stations th.g{font-size:10px;letter-spacing:0;padding-top:6px}
  table.stations td.g{border-bottom:1px solid #fff}
  table.stations td.z{color:#ddd}
  table.stations .sep{border-left:1px solid #bbb}
  /* Row hover must not repaint the shaded cells, or the heat map flickers. */
  table.stations tr:hover td:not(.g){background:#fafafa}
  table.stations tr:hover{background:none}

  .dna {
    margin-left: 5px;
    padding: 4px 12px;
    background-color: yellow;
    font-family: "Archivo Light";
    color: black;
  }

  a.dl {
    float: right;
    margin: -1px 0 0 8px;
    padding: 2px 10px;
    border: 1px solid black;
    background: yellow;
    color: black;
    font-family: "Archivo Light";
    font-size: 9pt;
    text-decoration: none;
    letter-spacing: -0.03em;
  }
  a.dl:hover{background:#000;color:yellow}

  #radar-chart {
    display: block;
    box-sizing: border-box;
    height: 522px;
    width: 522px;

  }

  #plays-chart, #year-chart {
    padding: 5px;
    height: 168px !important;
    display: flex;
    align-items: center;
    justify-content: center;
    margin: auto;
  }

  #plays-chart {
    display: block;
    box-sizing: border-box;
    height: 178px;
    width: 356px;
}

  #chart-div {
    width: 560px;
    display: block;
    border: 1px solid black;
  }

  #spectra-div {
    border-left: none;
    width: 100%;
  }

  #left-div {
    border-bottom: 1px solid black;
  }

  #radar-similar {
    white-space: nowrap;
    border-bottom: 1px solid black;
    height: 86px !important;
    display: flex;
    color: black;
    gap: .5rem;
    text-wrap: var();
    flex-wrap: wrap;
    overflow: scroll;
    padding: 10px;
  }

  @media (min-width: 916px)  {
    #chart-div {
        width: fit-content;
        display:flex;
    }
    #spectra-div {
        margin-left: -1px;
        border-left: 1px solid black;
        width: 356px;
    }
    #left-div {
        width: 560px;
        border-bottom: none !important;
    }
  }
</style>"""


# embeddable core
DNA_PANEL = """
<div style="margin:.5rem 0 1rem" {{ 'hidden' if pin_station else '' }}>
  <select id="radar-station" style="font:inherit;padding:4px 8px;background-color:black;height:33px!important;outline:none!important;border-radius:0px!important;"></select>
  <span id="radar-n" style="margin-left:.75rem;color:#888"></span>
</div>

<div id="chart-div">

    <div id="left-div">
        <div style="max-width:560px;  height:551px;">
        <h2 style="margin-top: 0px;">Genre Makeup{{' (n = ' + radar_totals[pin_station]|string + ')' if pin_station else ''}}</h2>
        <canvas id="radar-chart" role="img" aria-label="Radar chart of category frequency for the selected station"></canvas>
        </div>
    </div>

    <div id="spectra-div">
        <h2 style="margin-top: 0px;">Most Similar</h2>
        <div id="radar-similar"></div>

        <h2>Era <small>(release year, median &plusmn;1 SD)</small></h2>
        <div style="max-width:560px;">
        <canvas id="year-chart" role="img" aria-label="Median release year with spread for the selected station"></canvas>
        </div>

        <h2 style="border-top:1px solid black;">Obscurity <small>(0 = most played, 100 = most obscure)</small></h2>
        <div style="max-width:560px;">
        <canvas id="plays-chart" role="img" aria-label="Relative obscurity with spread for the selected station"></canvas>
        </div>
    </div>
</div>

<script src="https://cdnjs.cloudflare.com/ajax/libs/Chart.js/4.4.1/chart.umd.js"></script>
<script>

  var SPECTRA = {{ spectra|tojson }};

  // Minimal horizontal error-bar plugin: draws a whisker from lo->hi with a
  // center mean dot, for a single-point dataset carrying {lo, hi, mean}.
  var whiskerPlugin = {
    id: "whisker",
    afterDatasetsDraw: function(chart){
      var meta = chart.getDatasetMeta(0);
      var pt = meta.data && meta.data[0];
      if (!pt) return;
      var list = chart.$whiskers || [];
      var xs = chart.scales.x;
      var ctx = chart.ctx;
      list.forEach(function(w, i){
        if (w.lo == null) return;
        // stack overlays on slightly different y offsets so they don't overprint
        var yc = pt.y + i * 16;
        var xlo = xs.getPixelForValue(w.lo);
        var xhi = xs.getPixelForValue(w.hi);
        var xm  = xs.getPixelForValue(w.mean);
        ctx.save();
        ctx.strokeStyle = w.color || "#000"; ctx.lineWidth = 1;
        ctx.beginPath(); ctx.moveTo(xlo, yc); ctx.lineTo(xhi, yc); ctx.stroke();
        ctx.beginPath(); ctx.moveTo(xlo, yc-8); ctx.lineTo(xlo, yc+8); ctx.stroke();
        ctx.beginPath(); ctx.moveTo(xhi, yc-8); ctx.lineTo(xhi, yc+8); ctx.stroke();
        ctx.fillStyle = w.fill || "#FFFF00"; ctx.strokeStyle = w.color || "#000";
        ctx.beginPath(); ctx.arc(xm, yc, 6, 0, 2*Math.PI); ctx.fill(); ctx.stroke();
        if (w.label != null){
          ctx.fillStyle = w.color || "#000";
          ctx.font = "12px 'Archivo Light', sans-serif";
          ctx.textAlign = "center"; ctx.textBaseline = "top";
          ctx.fillText(w.label, xm, yc + 12);
        }
        ctx.restore();
      });
    }
  };

  function makeSpectrum(canvasId, opts){
    return new Chart(document.getElementById(canvasId), {
      type: "scatter",
      data: { datasets: [{ data: [{x: 0, y: 0}], pointRadius: 0 }] },
      options: {
        responsive: true,
        scales: {
          x: Object.assign({ position: "bottom" }, opts.x),
          y: { display: false, min: -1, max: 1 }
        },
        plugins: { legend: { display: false }, tooltip: { enabled: false } }
      },
      plugins: [whiskerPlugin]
    });
  }

  var YEAR_MIN = {{ year_min|tojson }};
  var YEAR_MAX = {{ year_max|tojson }};
  var yearChart = makeSpectrum("year-chart", {
    x: {
      type: "linear", min: YEAR_MIN, max: YEAR_MAX,
      ticks: { callback: function(v){ return String(v); } }
    }
  });
  var playsChart = makeSpectrum("plays-chart", {
    x: { type: "linear", min: 0, max: 100 }
  });

  function spectrumWhiskers(station){
    // returns {year:[...], plays:[...]} base whisker arrays for a station
    var s = SPECTRA[station] || {};
    var year = (s.year_mean != null)
      ? [{ lo: s.year_lo, hi: s.year_hi, mean: s.year_mean,
           label: String(s.year_mean), color: "#000", fill: "#FFFF00" }]
      : [];
    var plays = (s.obsc_mean != null)
      ? [{ lo: s.obsc_lo, hi: s.obsc_hi, mean: s.obsc_mean,
           label: s.obsc_mean, color: "#000", fill: "#FFFF00" }]
      : [];
    return { year: year, plays: plays };
  }

  function updateSpectra(station){
    var w = spectrumWhiskers(station);
    yearChart.$whiskers = w.year;
    yearChart.data.datasets[0].data = w.year.length ? [{x: w.year[0].mean, y: 0}] : [];
    yearChart.update();
    playsChart.$whiskers = w.plays;
    playsChart.data.datasets[0].data = w.plays.length ? [{x: w.plays[0].mean, y: 0}] : [];
    playsChart.update();
  }

  function addSpectrumOverlay(station, color){
    var s = SPECTRA[station] || {};
    if (s.year_mean != null){
      yearChart.$whiskers.push({ station: station, lo: s.year_lo, hi: s.year_hi,
        mean: s.year_mean, label: String(s.year_mean), color: color, fill: color });
      yearChart.update();
    }
    if (s.obsc_mean != null){
       playsChart.$whiskers.push({ station: station, lo: s.obsc_lo, hi: s.obsc_hi,
        mean: s.obsc_mean, label: s.obsc_mean , color: color, fill: color });
      playsChart.update();
    }
  }

  function removeSpectrumOverlay(station){
    function drop(chart){
      chart.$whiskers = chart.$whiskers.filter(function(w){ return w.station !== station; });
      chart.update();
    }
    drop(yearChart); drop(playsChart);
  }

  var RADAR_AXIS = {{ radar_axis|tojson }};
  var RADAR_DATA = {{ radar_data|tojson }};
  var RADAR_TOTALS = {{ radar_totals|tojson }};
  var PIN_STATION = {{ pin_station|tojson }};

  var OVERLAY_COLORS = ["#00acff", "#ff0000", "#00d186","#FF8F00"];

  (function(){
    var sel = document.getElementById("radar-station");
    var nLabel = document.getElementById("radar-n");
    var simBox = document.getElementById("radar-similar");

    var eligible = Object.keys(RADAR_DATA)
      .filter(function(s){ return (RADAR_TOTALS[s] || 0) >= 5; });

    if (!PIN_STATION) {
      eligible.forEach(function(s){
        var o = document.createElement("option");
        o.value = s; o.textContent = s + " (" + RADAR_TOTALS[s] + ")";
        sel.appendChild(o);
      });
    }

    function dist(a, b){
      var s = 0;
      for (var i = 0; i < a.length; i++){ var d = a[i] - b[i]; s += d * d; }
      return Math.sqrt(s);
    }

    // The 4 eligible stations whose proportion vectors are nearest `station`.
    var MAX_DIST = 100 * Math.SQRT2;   // ~141.4, two disjoint proportion vectors

    function nearest(station){
      var base = RADAR_DATA[station] || [];
      return eligible
        .filter(function(s){ return s !== station; })
        .map(function(s){
          var d = dist(base, RADAR_DATA[s]);
          return { s: s, d: d, sim: Math.round(100 * (1 - d / MAX_DIST)) };
        })
        .sort(function(a, b){ return a.d - b.d; })
        .slice(0, 4);
    }

    function setN(s){
      nLabel.textContent = "n = " + (RADAR_TOTALS[s] || 0).toLocaleString();
    }

    function baseDataset(station){
      return {
        label: station,
        data: RADAR_DATA[station] || [],
        backgroundColor: "rgba(0,0,0,1)",
        borderColor: "#000000",
        borderWidth: 1,
        pointBackgroundColor: "#000000",
        pointRadius: 1,
        order: 2   // draw the main (filled yellow) polygon behind overlays
      };
    }
    function rgba(hex, a){
        var n = parseInt(hex.slice(1), 16);
        return "rgba(" + (n >> 16 & 255) + "," + (n >> 8 & 255) + "," + (n & 255) + "," + a + ")";
        }

    function overlayDataset(station, color){
      return {
        label: station,
        data: RADAR_DATA[station] || [],
        backgroundColor: rgba(color, 0.3),
        borderColor: color,
        borderWidth: 1,
        pointBackgroundColor: color,
        pointRadius: 1,
        order: 1
      };
    }

    var chart = new Chart(document.getElementById("radar-chart"), {
      type: "radar",
      data: { labels: RADAR_AXIS, datasets: [baseDataset(eligible[0] || "")] },
      options: {
        responsive: true,
        scales: { r: {
          beginAtZero: true,
          ticks: { display: false },
          grid: { display: false },
          pointLabels: { font: { size: 11 } }
        }},
        plugins: { legend: { display: false } }
      }
    });

    // Rebuild the similar-station buttons for the current selection.
    function renderSimilar(station){
      simBox.innerHTML = "";
      nearest(station).forEach(function(item, i){
        var other = item.s;
        var color = OVERLAY_COLORS[i];
        var btn = document.createElement("button");
        btn.textContent = other + " (" + item.sim + "%, n=" + RADAR_TOTALS[other] + ")";
        btn.dataset.station = other;
        btn.dataset.color = color;
        btn.dataset.on = "0";
        btn.style.cssText =
          "font:inherit;font-size:10pt;padding:4px 10px;cursor:pointer;border:1px solid" + color + ";" +
          "background:#fff;border-top:6px solid " + color + ";";
        btn.addEventListener("click", function(){
          var on = btn.dataset.on === "1";
          if (on){
            chart.data.datasets = chart.data.datasets.filter(function(d){
              return !(d.order === 1 && d.label === other);
            });
            removeSpectrumOverlay(other);
            btn.dataset.on = "0";
            btn.style.background = "#fff";
            btn.style.color = "#000";
          } else {
            chart.data.datasets.push(overlayDataset(other, color));
            addSpectrumOverlay(other, color);
            btn.dataset.on = "1";
            btn.style.background = color;
            btn.style.color = "#fff";
          }
          chart.update();
        });
        simBox.appendChild(btn);
      });
    }

    function selectStation(station){
      chart.data.datasets = [baseDataset(station)];
      chart.update();
      setN(station);
      renderSimilar(station);
      updateSpectra(station);
    }

    sel.addEventListener("change", function(){ selectStation(sel.value); });

    var start = PIN_STATION && RADAR_DATA[PIN_STATION] ? PIN_STATION : eligible[0];
    if (start) {
      if (!PIN_STATION) sel.value = start;
      selectStation(start);
    } else {
      nLabel.textContent = "";
    }
  })();
</script>
"""

PAGE_STYLE = """
<style>
@font-face{font-family:"Archivo Light";src:url("https://one.radio/assets/Archivo-Light.ttf") format("truetype");}
@font-face{font-family:"Archivo SemiBold";src:url("https://one.radio/assets/Archivo-SemiBold.ttf") format("truetype");}
@font-face{font-family:"Archivo Bold";src:url("https://one.radio/assets/Archivo-Bold.ttf") format("truetype");}
  :root{--gray:rgb(243,243,243);--line:#e6e6e6;--yellow:#FFFF00}
  *{box-sizing:border-box}
  body{margin:0;padding:20px;color:#111;letter-spacing:-0.04em;
       font:13px/1.4 "Archivo Light",system-ui,sans-serif}
  h1{margin:0 0 24px;padding-bottom:14px;
     font:normal 34pt/1 "Archivo Bold",sans-serif;letter-spacing:-0.05em}
  .dna{margin-left:5px;padding:4px 12px;background:var(--yellow);
       font:normal 34pt/1 "Archivo Light",sans-serif}

  section{margin-bottom:36px}
  .bar{display:flex;align-items:center;gap:10px;flex-wrap:wrap;
       border:1px solid #000;border-bottom:none;padding:6px 6px 6px 10px}
  .bar h2{margin:0;font:normal 15px/1.2 "Archivo SemiBold",sans-serif}
  .bar .meta{color:#888}
  .bar .tools{margin-left:auto;display:flex;gap:6px;align-items:center}
  .bar input[type=search]{font:inherit;letter-spacing:inherit;width:200px;padding:3px 8px;
       border:1px solid #000;border-radius:0;outline:none;background:#fff}
  .bar input[type=search]:focus{background:var(--yellow)}
  .bar .count{color:#888;font-variant-numeric:tabular-nums;white-space:nowrap}
  a.btn{padding:3px 10px;border:1px solid #000;background:var(--yellow);color:#000;
        text-decoration:none;white-space:nowrap}
  a.btn:hover{background:#000;color:var(--yellow)}
  a.btn.plain{background:#fff}
  a.btn.plain:hover{background:#000;color:#fff}

  /* platform stats */
  .stats{display:grid;grid-template-columns:repeat(4,1fr);
         border:1px solid #000;border-right:none;border-bottom:none}
  .stat{padding:12px 12px 10px;border-right:1px solid #000;border-bottom:1px solid #000}
  .stat .v{font:normal 26px/1.1 "Archivo SemiBold",sans-serif;letter-spacing:-0.05em;
           font-variant-numeric:tabular-nums}
  .stat .k{color:#888;margin-top:2px}

  /* tables */
  .scroll{max-height:520px;overflow:auto;border:1px solid #000}
  table{border-collapse:collapse;width:100%}
  th,td{text-align:left;padding:5px 10px;border-bottom:1px solid var(--line);
        white-space:nowrap;overflow:hidden;text-overflow:ellipsis;max-width:280px}
  th{position:sticky;top:0;z-index:1;background:#fff;border-bottom:1px solid #000;
     font:normal 12px/1.2 "Archivo SemiBold",sans-serif;cursor:pointer;user-select:none}
  th:hover{background:var(--gray)}
  th.sorted-asc::after{content:" \\2191"}
  th.sorted-desc::after{content:" \\2193"}
  .num{text-align:right;font-variant-numeric:tabular-nums}
  tbody tr:hover td{background:var(--gray)}
  tr.miss td{color:#aaa}
  tr[hidden]{display:none}
  .sep{border-left:1px solid #ccc}
  .empty{padding:14px 10px;color:#888;display:none}

  table.plays{table-layout:fixed;min-width:1250px}
  table.plays .c-time{width:160px}

  table.stations{width:max-content;min-width:100%}
  table.stations .g{border-left:1px solid rgba(0,0,0,.05);text-align:center;max-width:none}
  table.stations th.g{font-size:10px;letter-spacing:0;padding-top:6px}
  table.stations td.g{border-bottom:1px solid #fff}
  table.stations td.z{color:#ddd}
  /* hover must not repaint the heat-map cells */
  table.stations tbody tr:hover td.g{background:inherit}

  table.tags{max-width:600px}

  /* daily playlists */
  .days{border:1px solid #000;max-height:620px;overflow:auto}
  details.day{border-bottom:1px solid var(--line)}
  details.day:last-of-type{border-bottom:none}
  details.day summary{display:grid;grid-template-columns:150px 150px 110px 120px 1fr;gap:10px;
       padding:7px 10px;cursor:pointer;list-style:none;white-space:nowrap}
  details.day summary::-webkit-details-marker{display:none}
  details.day summary:hover{background:var(--gray)}
  details.day[open] summary{background:var(--yellow)}
  details.day[hidden]{display:none}
  .d-date{font-family:"Archivo SemiBold",sans-serif}
  .d-n,.d-stat{color:#555;font-variant-numeric:tabular-nums}
  .d-genres{color:#888;overflow:hidden;text-overflow:ellipsis}
  table.daytracks{table-layout:fixed;border-top:1px solid #000}
  table.daytracks th{position:static;cursor:default}
  table.daytracks th:nth-child(1){width:40px}
  table.daytracks th:nth-child(5){width:60px}
  table.daytracks th:nth-child(7){width:80px}
  table.daytracks th:nth-child(8){width:100px}
  table.daytracks a{color:#000}
  table.daytracks tr.hit td{background:var(--yellow)}
  @media (max-width:700px){
    body{padding:12px}
    .bar .tools{margin-left:0;width:100%;flex-wrap:wrap}
    .bar input[type=search]{flex:1 1 140px;width:auto;min-width:0}
    .stats{grid-template-columns:repeat(2,1fr)}
    details.day summary{grid-template-columns:1fr 1fr;white-space:normal}
    .d-genres{grid-column:1 / -1}
  }
</style>"""


PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>One Radio DNA</title>
""" + PAGE_STYLE + """
</head><body>
<h1>ONE RADIO <span class="dna">DNA</span></h1>

<section>
  <div class="bar"><h2>Platform</h2>
  </div>
  <div class="stats">
    <div class="stat"><div class="v">{{ '{:,}'.format(platform.polls) }}</div><div class="k">polls</div></div>
    <div class="stat"><div class="v">{{ '%.0f'|format(platform.id_rate) }}%</div><div class="k">identified ({{ '{:,}'.format(platform.identified) }})</div></div>
    <div class="stat"><div class="v">{{ '{:,}'.format(network.n_songs) }}</div><div class="k">distinct songs</div></div>
    <div class="stat"><div class="v">{{ '{:,}'.format(network.n_artists) }}</div><div class="k">distinct artists</div></div>
    <div class="stat"><div class="v">{{ platform.stations }}</div><div class="k">stations polled</div></div>
    <div class="stat"><div class="v">{{ network.year_median or '—' }}</div><div class="k">median release year</div></div>
    <div class="stat"><div class="v">{{ '%.0f'|format(100 * (network.n_songs - network.n_unknown) / network.n_songs) if network.n_songs else '—' }}%</div><div class="k">songs on Last.fm</div></div>
    <div class="stat"><div class="v">{{ network.top_genre or '—' }}</div><div class="k">top genre ({{ '%.0f'|format(network.top_genre_pct) }}% of tags)</div></div>
  </div>
</section>

<section>
  <div class="bar"><h2>Polls</h2>
    <span class="meta">latest {{ '{:,}'.format(rows|length) }} of {{ '{:,}'.format(total_rows) }}</span>
    <div class="tools">
      <span class="count"></span>
      <input type="search" class="filter" placeholder="Filter polls" data-table="t-plays">
      {% if rows|length < total_rows %}<a class="btn plain" href="?n={{ [rows|length * 10, 20000]|min }}">Load {{ '{:,}'.format([rows|length * 10, 20000, total_rows]|min) }}</a>{% endif %}
      <a class="btn" href="/dna/plays.csv">CSV &darr;</a>
    </div>
  </div>
  <div class="scroll">
  <table class="plays sortable" id="t-plays">
    <thead><tr>
      <th class=c-time>time (UTC)</th><th>station</th><th>show</th><th>source</th>
      <th>artist</th><th>title</th><th>label</th><th>genre</th>
      <th class=num data-type=num>year</th><th class=num data-type=num>last.fm plays</th>
      <th>category</th><th>categories</th>
    </tr></thead>
    <tbody>
    {% for r in rows %}
    <tr class="{{ 'miss' if not r['matched'] else '' }}">
      <td>{{ r['ts'][:19].replace('T',' ') }}</td>
      <td>{{ r['station'] }}</td>
      <td title="{{ r['show'] or '' }}">{{ r['show'] or '' }}</td>
      <td>{{ r['source'] or '' }}</td>
      <td title="{{ r['artist'] or '' }}">{{ r['artist'] or '' }}</td>
      <td title="{{ r['title'] or '' }}">{{ r['title'] or '' }}</td>
      <td title="{{ r['acr_label'] or '' }}">{{ r['acr_label'] or '' }}</td>
      {% set g = r['acr_genres'] or r['mb_genre'] or r['lf_tags'] or '' %}
      <td title="{{ g }}">{{ g }}</td>
      <td class=num>{{ r['acr_release'][:4] if r['acr_release'] else (r['mb_year'] or '') }}</td>
      <td class=num>{{ '{:,}'.format(r['lf_playcount']) if r['lf_playcount'] else '' }}</td>
      <td>{{ r['category'] or '' }}</td>
      <td title="{{ r['categories'] or '' }}">{{ r['categories'] or '' }}</td>
    </tr>
    {% endfor %}
    </tbody>
  </table>
  <div class="empty">No matching rows</div>
  </div>
</section>

<section>
  <div class="bar"><h2>Stations</h2>
    <div class="tools">
      <span class="count"></span>
      <input type="search" class="filter" placeholder="Filter stations" data-table="t-stations">
      <a class="btn" href="/dna/stations.csv">CSV &darr;</a>
    </div>
  </div>
  <div class="scroll">
  <table class="stations sortable" id="t-stations">
    <thead><tr>
      <th>station</th>
      <th class=num data-type=num>polled</th>
      <th class=num data-type=num>id'd</th>
      <th class=num data-type=num>id rate</th>
      <th class="num sep" data-type=num>avg yr</th>
      <th class=num data-type=num>yr sd</th>
      <th class="num sep" data-type=num>avg plays</th>
      <th class=num data-type=num>lf cover</th>
      <th class=num data-type=num>obscurity</th>
      <th class=sep>top artist</th>
      <th>top category</th>
      <th>most popular</th>
      <th>least popular</th>
      {% for c in axis %}<th class="num g{{ ' sep' if loop.first else '' }}" data-type=num
          style="border-top:5px solid {{ genre_hex[c] }}">{{ c }}</th>{% endfor %}
    </tr></thead>
    <tbody>
    {% for s in stations %}
    <tr>
      <td>{{ s.station }}</td>
      <td class=num>{{ '{:,}'.format(s.polled) }}</td>
      <td class=num>{{ '{:,}'.format(s.identified) }}</td>
      <td class=num>{{ '%.0f'|format(s.id_rate) }}%</td>
      <td class="num sep">{{ s.avg_year or '—' }}</td>
      <td class=num>{{ s.year_stdev or '—' }}</td>
      <td class="num sep">{{ '{:,}'.format(s.avg_playcount) if s.avg_playcount else '—' }}</td>
      <td class=num>{{ '%.0f'|format(s.coverage_pct) ~ '%' if s.coverage_pct is not none else '—' }}</td>
      <td class=num>{{ s.obscurity if s.obscurity is not none else '—' }}</td>
      <td class=sep>{{ s.top_artist or '—' }}{% if s.top_artist_n %} ({{ s.top_artist_n }}){% endif %}</td>
      <td>{{ s.top_category or '—' }}{% if s.top_category_n %} ({{ s.top_category_n }}){% endif %}</td>
      <td title="{{ s.most_popular or '' }}">{{ s.most_popular or '—' }}</td>
      <td title="{{ s.least_popular or '' }}">{{ s.least_popular or '—' }}</td>
      {% for c in axis %}
        {% set v = s.genres[c] %}
        <td class="num g{{ ' sep' if loop.first else '' }}{{ ' z' if not v else '' }}"
            style="{{ s.cells[c] }}">{{ '%.1f'|format(v) if v else '·' }}</td>
      {% endfor %}
    </tr>
    {% endfor %}
    </tbody>
  </table>
  <div class="empty">No matching stations</div>
  </div>
</section>

<section>
  <div class="bar"><h2>Daily playlists</h2>
    <div class="tools">
      <span class="count"></span>
      <input type="search" class="dayfilter" placeholder="Filter songs, stations">
      <a class="btn" href="/dna/taste.csv">CSV &darr;</a>
    </div>
  </div>
  <div class="days">
  {% for d in tastes %}
    <details class="day">
      <summary>
        <span class="d-date">{{ d.label }}</span>
        <span class="d-n">{{ d.n }} songs, {{ d.n_stations }} stations</span>
        <span class="d-stat">{{ d.obscurity if d.obscurity is not none else '—' }} obscurity</span>
        <span class="d-stat">{{ d.year_median or '—' }} median year</span>
        <span class="d-genres">{{ d.genres }}</span>
      </summary>
      <table class="daytracks">
        <thead><tr><th class=num>#</th><th>title</th><th>artist</th><th>station</th>
          <th class=num>year</th><th>category</th><th class=num>obscurity</th><th></th></tr></thead>
        <tbody>
        {% for t in d.tracks %}
          <tr><td class=num>{{ loop.index }}</td><td title="{{ t.title }}">{{ t.title }}</td>
            <td title="{{ t.artist }}">{{ t.artist }}</td><td>{{ t.station }}</td>
            <td class=num>{{ t.year or '' }}</td><td>{{ t.category or '' }}</td>
            <td class=num>{{ t.obscurity if t.obscurity is not none else '' }}</td>
            <td>{% if t.apple_music %}<a href="{{ t.apple_music }}" target="_blank" rel="noopener">Apple Music</a>{% endif %}</td></tr>
        {% endfor %}
        </tbody>
      </table>
    </details>
  {% else %}
    <div class="empty" style="display:block">No daily playlists yet</div>
  {% endfor %}
  <div class="empty dayempty">No matching days</div>
  </div>
</section>

<section>
  <div class="bar"><h2>Uncategorized tags</h2>
    <div class="tools">
      <span class="count"></span>
      <input type="search" class="filter" placeholder="Filter tags" data-table="t-tags">
      <a class="btn" href="/dna/tags.csv">CSV &darr;</a>
    </div>
  </div>
  <div class="scroll">
  <table class="tags sortable" id="t-tags">
    <thead><tr><th>tag</th><th class=num data-type=num>count</th></tr></thead>
    <tbody>
    {% for tag, n in misses %}
    <tr><td>{{ tag }}</td><td class=num>{{ n }}</td></tr>
    {% endfor %}
    </tbody>
  </table>
  <div class="empty">No matching tags</div>
  </div>
</section>

<script>
// sortable headers
document.querySelectorAll("table.sortable").forEach(function(table){
  var ths = table.tHead.rows[0].cells;
  Array.prototype.forEach.call(ths, function(th, col){
    th.addEventListener("click", function(){
      var tbody = table.tBodies[0];
      var rows = Array.prototype.slice.call(tbody.rows);
      var numeric = th.dataset.type === "num";
      var asc = !th.classList.contains("sorted-asc");
      Array.prototype.forEach.call(ths, function(h){ h.classList.remove("sorted-asc","sorted-desc"); });
      th.classList.add(asc ? "sorted-asc" : "sorted-desc");
      function val(row){
        var t = row.cells[col].textContent.trim();
        if (numeric){
          var n = parseFloat(t.replace(/[^0-9.\\-]/g,""));
          return isNaN(n) ? -Infinity : n;
        }
        return t.toLowerCase();
      }
      rows.sort(function(a,b){
        var x = val(a), y = val(b);
        return x < y ? (asc ? -1 : 1) : x > y ? (asc ? 1 : -1) : 0;
      });
      rows.forEach(function(r){ tbody.appendChild(r); });
    });
  });
});

// filters: every word must appear somewhere in the row
document.querySelectorAll("input.filter").forEach(function(input){
  var table = document.getElementById(input.dataset.table);
  var rows = Array.prototype.slice.call(table.tBodies[0].rows);
  var text = rows.map(function(r){ return r.textContent.toLowerCase(); });
  var count = input.parentNode.querySelector(".count");
  var empty = table.parentNode.querySelector(".empty");
  var t;
  function apply(){
    var words = input.value.toLowerCase().split(/\\s+/).filter(Boolean);
    var shown = 0;
    rows.forEach(function(r, i){
      var ok = words.every(function(w){ return text[i].indexOf(w) !== -1; });
      r.hidden = !ok;
      if (ok) shown++;
    });
    count.textContent = words.length ? shown.toLocaleString() + " / " + rows.length.toLocaleString() : "";
    empty.style.display = shown ? "none" : "block";
  }
  input.addEventListener("input", function(){ clearTimeout(t); t = setTimeout(apply, 120); });
});

// daily playlists: show days with a matching song/station, open them, mark the rows
(function(){
  var input = document.querySelector("input.dayfilter");
  if (!input) return;
  var days = Array.prototype.slice.call(document.querySelectorAll("details.day"));
  var count = input.parentNode.querySelector(".count");
  var empty = document.querySelector(".dayempty");
  var t;
  function apply(){
    var words = input.value.toLowerCase().split(/\s+/).filter(Boolean);
    var shown = 0;
    days.forEach(function(d){
      var any = !words.length;
      Array.prototype.forEach.call(d.querySelectorAll("tbody tr"), function(r){
        var txt = r.textContent.toLowerCase();
        var hit = words.length && words.every(function(w){ return txt.indexOf(w) !== -1; });
        r.classList.toggle("hit", !!hit);
        if (hit) any = true;
      });
      if (!any && words.length && words.every(function(w){ return d.querySelector("summary").textContent.toLowerCase().indexOf(w) !== -1; })) any = true;
      d.hidden = !any;
      d.open = !!(words.length && any);
      if (any) shown++;
    });
    count.textContent = words.length ? shown + " / " + days.length + " days" : "";
    if (empty) empty.style.display = (days.length && !shown) ? "block" : "none";
  }
  input.addEventListener("input", function(){ clearTimeout(t); t = setTimeout(apply, 150); });
})();
</script>
</body></html>
"""


EMBED = """<!doctype html><meta charset="utf-8"><title>One Radio DNA — {{ pin_station }}</title>
<head><meta name="viewport" content="width=device-width, initial-scale=1"></head>
""" + STYLE + DNA_PANEL

# Compile once at import instead of re-parsing on every request.
PAGE_T = app.jinja_env.from_string(PAGE)
EMBED_T = app.jinja_env.from_string(EMBED)


# ---------------------------------------------------------------- db access

def _conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def ensure_indexes():
    """Cheap no-op after the first run; makes the LIMIT query a range scan."""
    try:
        conn = _conn()
        conn.execute("CREATE INDEX IF NOT EXISTS idx_plays_ts_desc ON plays(ts DESC)")
        # poll.py adds this too; doing it here means the page works even before
        # the first poll run with the new code
        cols = {r[1] for r in conn.execute("PRAGMA table_info(plays)")}
        if "show" not in cols:
            conn.execute("ALTER TABLE plays ADD COLUMN show TEXT")
        conn.commit()
        conn.close()
    except sqlite3.Error:
        pass  # read-only db or missing table — not fatal


def load_recent_rows(conn, limit=DEFAULT_ROW_LIMIT):
    return conn.execute(
        f"SELECT {TABLE_COLS} FROM plays ORDER BY ts DESC LIMIT ?", (limit,)
    ).fetchall()


def total_rows(conn):
    return conn.execute("SELECT COUNT(*) FROM plays").fetchone()[0]


def platform_stats(conn):
    polls, identified, first_ts, last_ts, stations = conn.execute(
        "SELECT COUNT(*), COALESCE(SUM(matched), 0), MIN(ts), MAX(ts), COUNT(DISTINCT station)"
        "  FROM plays"
    ).fetchone()
    return {
        "polls": polls, "identified": identified,
        "id_rate": 100 * identified / polls if polls else 0,
        "first_ts": first_ts, "last_ts": last_ts, "stations": stations,
    }


# ----------------------------------------------------------- genre colouring

# GENRE_ORDER is already laid out as a spectrum, so walking the hue wheel in the
# same order means neighbouring genres get neighbouring colours — the palette
# carries the same adjacency the radar axis does. Stops short of a full wrap so
# the last category doesn't collide with the first.
HUE_SPAN = 0.86
FILL_SATURATION = 0.72

# Raw HSL at a fixed lightness is perceptually lopsided: yellow-green lands
# around 5x the relative luminance of blue, so an identical share would look
# far heavier in the House column than in the Jazz one. Hue should carry the
# category and alpha should carry the magnitude — hue must not also modulate
# apparent intensity. So each hue's lightness is tuned to hit one target
# luminance, which also flattens text contrast across the row.
TARGET_LUMINANCE = 0.42

# Cell shading. Alpha is normalised against the largest share in the table
# rather than against 100, or everything would be near-invisible: a station
# spread over 20 genres rarely puts more than 40% anywhere. GAMMA < 1 lifts the
# middle of the range so small-but-real shares stay legible.
ALPHA_FLOOR = 0.08
ALPHA_CEILING = 0.85
GAMMA = 0.65


def _rel_luminance(rgb01):
    """WCAG relative luminance from 0-1 floats."""
    def ch(v):
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = (ch(v) for v in rgb01)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _at_luminance(hue, target, sat=FILL_SATURATION):
    """Bisect HSL lightness until this hue hits the target luminance."""
    lo, hi = 0.0, 1.0
    rgb = (0.0, 0.0, 0.0)
    for _ in range(24):
        mid = (lo + hi) / 2
        rgb = colorsys.hls_to_rgb(hue, mid, sat)
        if _rel_luminance(rgb) < target:
            lo = mid
        else:
            hi = mid
    return rgb


def genre_palette(axis):
    """category -> (r, g, b), a luminance-flat hue ramp following the axis order."""
    n = max(len(axis), 1)
    out = {}
    for i, c in enumerate(axis):
        rgb = _at_luminance((i / n) * HUE_SPAN, TARGET_LUMINANCE)
        out[c] = tuple(round(v * 255) for v in rgb)
    return out


def _hex(rgb):
    return "#%02x%02x%02x" % rgb


def _shade(rgb, pct, gmax):
    """Inline background for one genre cell, or '' when the share is zero."""
    if not pct:
        return ""
    t = min(pct / gmax, 1.0) ** GAMMA if gmax else 0.0
    a = ALPHA_FLOOR + (ALPHA_CEILING - ALPHA_FLOOR) * t
    return f"background:rgba({rgb[0]},{rgb[1]},{rgb[2]},{a:.3f})"


def attach_shading(stations, axis):
    """
    Precompute each station's genre cell styles. Done once per rollup rather
    than per render, and kept out of the template so Jinja stays declarative.
    """
    palette = genre_palette(axis)
    gmax = max((v for s in stations for v in s["genres"].values()), default=0.0)
    for s in stations:
        s["cells"] = {c: _shade(palette[c], s["genres"][c], gmax) for c in axis}
    return {c: _hex(palette[c]) for c in axis}, gmax


# ------------------------------------------------------------ rollup cache
# The rollups are small, but they're read on every request. Cache them against
# station_stats.version(), which changes only when the poller recomputes.

_cache = {}
_cache_lock = threading.Lock()


def rollups(conn):
    ver = station_stats.version(conn)
    with _cache_lock:
        if _cache.get("ver") == ver:
            return _cache["val"]

    payload = station_stats.dna_payload(conn)
    stations = station_stats.station_table(conn)
    genre_hex, gmax = attach_shading(stations, payload["categories"])
    val = {
        "dna": payload,
        "stations": stations,
        "genre_hex": genre_hex,
        "genre_max": gmax,
        "misses": station_stats.uncategorized(conn, min_n=3),
        "network": {**station_stats.network_payload(conn),
                    "highlights": station_stats.highlights(conn)},
    }
    with _cache_lock:
        _cache.update(ver=ver, val=val)
    return val


# ------------------------------------------------------------------ render

def render_dna(template, dna, **extra):
    spectra = dna["spectra"]
    year_min = min((s["year_lo"] for s in spectra.values() if s["year_lo"] is not None),
                   default=1950)
    year_max = max((s["year_hi"] for s in spectra.values() if s["year_hi"] is not None),
                   default=2025)
    return template.render(
        radar_axis=dna["categories"], radar_data=dna["radar"],
        radar_totals=dna["totals"], spectra=spectra,
        year_min=year_min, year_max=year_max, **extra,
    )


def csv_response(header, row_iter, filename):
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(header)
    w.writerows(row_iter)
    return Response(
        buf.getvalue(), mimetype="text/csv",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )


# --------------------------------------------------------------------- routes

def load_tastes(conn):
    """Every saved daily playlist, newest first, shaped for the DNA page."""
    import json
    try:
        rows = conn.execute("SELECT date, payload FROM taste ORDER BY date DESC").fetchall()
    except sqlite3.OperationalError:
        return []
    out = []
    for date, payload in rows:
        try:
            p = json.loads(payload)
        except Exception:
            continue
        tracks = p.get("tracks") or []
        stats = p.get("stats") or {}
        try:
            d = datetime.date.fromisoformat(date)
            label = f"{d.strftime('%a %b')} {d.day}, {d.year}"
        except Exception:
            label = date
        out.append({
            "date": date, "label": label, "tracks": tracks, "n": len(tracks),
            "n_stations": len({t.get("station") for t in tracks}),
            "obscurity": stats.get("obscurity"), "year_median": stats.get("year_median"),
            "genres": ", ".join(f"{g['category']} {g['pct']}%" for g in (stats.get("genres") or [])[:4]),
        })
    return out


@app.route("/dna/taste.csv")
def dna_taste_csv():
    """Every song of every daily playlist."""
    conn = _conn()
    try:
        days = load_tastes(conn)
    finally:
        conn.close()
    rows = ((d["date"], i, t.get("station"), t.get("artist"), t.get("title"), t.get("year"),
             t.get("category"), t.get("obscurity"), t.get("playcount"), t.get("apple_music"))
            for d in days for i, t in enumerate(d["tracks"], 1))
    return csv_response(["date", "position", "station", "artist", "title", "year", "category",
                         "obscurity", "lastfm_plays", "apple_music"], rows, "daily-playlists.csv")


@app.route("/dna")
def dna():
    limit = max(1, min(request.args.get("n", DEFAULT_ROW_LIMIT, type=int), 20000))
    conn = _conn()
    try:
        r = rollups(conn)
        return render_dna(
            PAGE_T, r["dna"],
            platform=platform_stats(conn),
            network=r["network"],
            axis=r["dna"]["categories"],
            stations=r["stations"],
            genre_hex=r["genre_hex"],
            misses=r["misses"],
            rows=load_recent_rows(conn, limit),
            total_rows=total_rows(conn),
            tastes=load_tastes(conn),
            pin_station=None,
        )
    finally:
        conn.close()


@app.route("/dna/station/<station>")
def dna_station(station):
    conn = _conn()
    try:
        dna_ = rollups(conn)["dna"]
    finally:
        conn.close()
    if dna_["totals"].get(station, 0) < station_stats.MIN_CATEGORIZED:
        return "", 404
    resp = app.make_response(render_dna(EMBED_T, dna_, pin_station=station))
    # so it can be iframed / fetched cross-origin from the other page
    resp.headers["Access-Control-Allow-Origin"] = "*"
    resp.headers.pop("X-Frame-Options", None)  # or configure CSP frame-ancestors
    return resp


@app.route("/dna/data")
def dna_data():
    conn = _conn()
    try:
        resp = jsonify(rollups(conn)["dna"])
    finally:
        conn.close()
    resp.headers["Access-Control-Allow-Origin"] = "*"
    return resp


@app.route("/dna/network")
def dna_network():
    """Network-wide genre / era / playcount distributions for the About page."""
    conn = _conn()
    try:
        # Copy, don't mutate the cached rollup. n_polls / first_poll count every
        # poll (identified or not), for the app's footer.
        first_poll, n_polls = conn.execute("SELECT MIN(ts), COUNT(*) FROM plays").fetchone()
        resp = jsonify(dict(rollups(conn)["network"], n_polls=n_polls, first_poll=first_poll))
    finally:
        conn.close()
    resp.headers["Access-Control-Allow-Origin"] = "*"
    return resp


@app.route("/dna/songs/<station>")
def dna_songs(station):
    """A few random distinct songs identified on one station (station pop-up)."""
    n = max(1, min(request.args.get("n", 10, type=int), 20))
    want_links = bool(request.args.get("links"))
    conn = _conn()
    try:
        if want_links:
            # Songs whose artwork/links are already saved come first (still at
            # random), so the list rarely waits on live iTunes lookups.
            with _track_links_lock:
                _ensure_track_links(conn)
            rows = conn.execute(
                "SELECT p.artist, p.title, MAX(COALESCE(SUBSTR(p.acr_release, 1, 4), p.mb_year)) AS year,"
                "       MAX(p.category) AS category,"
                "       MAX(CASE WHEN TRIM(COALESCE(p.show, '')) != '' THEN p.ts || char(31) || p.show END) AS last_show,"
                "       MAX(tl.artwork IS NOT NULL AND COALESCE(tl.v, 1) >= ?) AS saved"
                "  FROM plays p"
                "  LEFT JOIN track_links tl ON tl.artist = LOWER(p.artist) AND tl.title = LOWER(p.title)"
                " WHERE p.station = ? AND p.matched = 1"
                "   AND TRIM(COALESCE(p.artist, '')) != '' AND TRIM(COALESCE(p.title, '')) != ''"
                " GROUP BY LOWER(TRIM(p.artist)), LOWER(TRIM(p.title))"
                " ORDER BY saved DESC, RANDOM() LIMIT ?",
                (LINKS_VERSION, station, n),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT artist, title, MAX(COALESCE(SUBSTR(acr_release, 1, 4), mb_year)) AS year,"
                "       MAX(category) AS category,"
                # most recent non-empty show for this song (ts sorts as text, so prefix it)
                "       MAX(CASE WHEN TRIM(COALESCE(show, '')) != '' THEN ts || char(31) || show END) AS last_show"
                "  FROM plays"
                " WHERE station = ? AND matched = 1"
                "   AND TRIM(COALESCE(artist, '')) != '' AND TRIM(COALESCE(title, '')) != ''"
                " GROUP BY LOWER(TRIM(artist)), LOWER(TRIM(title))"
                " ORDER BY RANDOM() LIMIT ?",
                (station, n),
            ).fetchall()
        # How many distinct songs we've identified there in all (for "+ N more").
        total = conn.execute(
            "SELECT COUNT(*) FROM (SELECT 1 FROM plays"
            " WHERE station = ? AND matched = 1"
            "   AND TRIM(COALESCE(artist, '')) != '' AND TRIM(COALESCE(title, '')) != ''"
            " GROUP BY LOWER(TRIM(artist)), LOWER(TRIM(title)))",
            (station,),
        ).fetchone()[0]
    finally:
        conn.close()
    fix = station_stats.fix_text   # in case old garbled rows haven't been repaired yet
    songs = [{"artist": fix(r["artist"]), "title": fix(r["title"]), "year": r["year"],
              "category": r["category"],
              "show": fix(r["last_show"].split(chr(31), 1)[1]) if r["last_show"] else None}
             for r in rows]
    # ?links=1 (the app): same random list, plus artwork / Apple Music /
    # Spotify for each song. Songs Apple doesn't have keep null artwork.
    if want_links:
        for song, links in zip(songs, _links_many([(x["artist"], x["title"]) for x in songs])):
            song.update(links)
    resp = jsonify(songs)
    # A header, not a field, so the list stays the same shape for the site.
    resp.headers["X-Total-Songs"] = str(total)
    resp.headers["Access-Control-Expose-Headers"] = "X-Total-Songs"
    resp.headers["Access-Control-Allow-Origin"] = "*"
    resp.headers["Cache-Control"] = "no-store"
    return resp


_recent_cache = {"at": 0.0, "n": 0, "songs": []}
RECENT_TTL = 60


@app.route("/dna/recent")
def dna_recent():
    """
    Songs we've heard lately, newest first, across every station: the site's
    "Songs we've heard" row. ?n=12 (max 30). &before=<ts> for the next,
    older page (the row's "More" button).
    Each: title, artist, year, category, station, ts (UTC ISO), artwork,
    apple_music, spotify.
    Only songs with artwork (so every tile has a cover); one row per song.
    Cached for a minute, since every visitor asks for the same thing.
    """
    n = max(1, min(request.args.get("n", 12, type=int), 30))
    before = (request.args.get("before") or "").strip()   # ts of the last song shown: "load more"
    now = _time.time()
    if not before and now - _recent_cache["at"] < RECENT_TTL and _recent_cache["n"] >= n:
        songs = _recent_cache["songs"][:n]
    else:
        conn = _conn()
        try:
            rows = conn.execute(
                "SELECT ts, station, artist, title, category,"
                "       COALESCE(SUBSTR(acr_release, 1, 4), mb_year) AS year FROM plays"
                " WHERE matched = 1"
                "   AND TRIM(COALESCE(artist, '')) != '' AND TRIM(COALESCE(title, '')) != ''"
                + ("   AND ts < ?" if before else "") +
                " ORDER BY ts DESC LIMIT ?", ((before,) if before else ()) + (n * 6,)).fetchall()
        finally:
            conn.close()
        fix = station_stats.fix_text
        not_artist = getattr(station_stats, "_NOT_AN_ARTIST", set())
        primary = getattr(station_stats, "_primary_artist", lambda a: a)
        picked, seen = [], set()
        for r in rows:
            artist, title = fix(r["artist"]), fix(r["title"])
            key = (artist.lower(), title.lower())
            if key in seen or primary(artist).lower() in not_artist:
                continue
            seen.add(key)
            year = str(r["year"])[:4] if r["year"] else None
            picked.append({"title": title, "artist": artist, "station": r["station"], "ts": r["ts"],
                           "year": int(year) if year and year.isdigit() else None,
                           "category": r["category"]})
            if len(picked) >= n * 2:
                break
        songs = []
        for song, links in zip(picked, _links_many([(x["artist"], x["title"]) for x in picked])):
            if links["artwork"]:
                songs.append(dict(song, **links))
            if len(songs) >= n:
                break
        if not before:
            _recent_cache.update(at=now, n=n, songs=songs)
    resp = jsonify(songs)
    resp.headers["Access-Control-Allow-Origin"] = "*"
    resp.headers["Cache-Control"] = "no-store"
    return resp


_match_cache = {}   # lowercased username -> (fetched_at, result)
MATCH_TTL = 3600


@app.route("/dna/daily")
def dna_daily():
    """
    Today's Daily Set. ?date=YYYY-MM-DD (the listener's local date)
    &anchor=<station they listen to most> (omit for new listeners)
    &exclude=<station> (repeatable: stations they already know)&n=6

    With &explain=<role>|<station> (repeatable) and the set's anchor, returns
    only {"explained": [...]}: fresh wording for picks the app already has.
    """
    date = (request.args.get("date") or "")[:10] or datetime.date.today().isoformat()
    anchor = request.args.get("anchor") or None
    exclude = request.args.getlist("exclude")
    explain = [e.split("|", 1) for e in request.args.getlist("explain") if "|" in e]
    n = max(1, min(request.args.get("n", 6, type=int), 12))
    conn = _conn()
    try: dna_ = rollups(conn)["dna"]
    finally: conn.close()
    if explain:
        resp = jsonify({"explained": station_stats.daily_explain(dna_, anchor, explain)})
        resp.headers["Access-Control-Allow-Origin"] = "*"
        resp.headers["Cache-Control"] = "no-store"
        return resp
    out = station_stats.daily_set(dna_, date, anchor, exclude, n)
    resp = jsonify(out or {})
    if out is None:
        resp.status_code = 404
    resp.headers["Access-Control-Allow-Origin"] = "*"
    resp.headers["Cache-Control"] = "no-store"
    return resp


# ---- song artwork + links (iTunes Search: free, no key), cached in the db

_track_links_lock = threading.Lock()

# Bump when the matching rules change: rows saved under an older version are
# looked up again (lazily, the next time they're asked for, or all at once
# with relink_all()).
LINKS_VERSION = 2

# Words that mark a different recording of the same song.
_VERSION_WORDS = ("remix", "mix", "live", "edit", "version", "instrumental",
                  "acapella", "a cappella", "dub", "karaoke", "cover", "tribute",
                  "demo", "rework", "re-edit", "reprise")


def _ensure_track_links(conn):
    conn.execute(
        "CREATE TABLE IF NOT EXISTS track_links ("
        "  artist TEXT, title TEXT, artwork TEXT, apple_url TEXT, ts REAL,"
        "  PRIMARY KEY (artist, title))")
    cols = {r[1] for r in conn.execute("PRAGMA table_info(track_links)")}
    # What Apple actually returned, so a bad match can be spotted later,
    # and which rules produced the row.
    for col, typ in (("matched_artist", "TEXT"), ("matched_title", "TEXT"), ("v", "INTEGER")):
        if col not in cols:
            conn.execute(f"ALTER TABLE track_links ADD COLUMN {col} {typ}")
    # Hand fixes: pin the right link for a song, or block it (apple_url NULL).
    conn.execute(
        "CREATE TABLE IF NOT EXISTS track_link_overrides ("
        "  artist TEXT, title TEXT, artwork TEXT, apple_url TEXT,"
        "  PRIMARY KEY (artist, title))")


# ---- matching

def _fold(s):
    """Lowercase, accents off, '&' as 'and', punctuation to spaces."""
    import re
    import unicodedata
    s = unicodedata.normalize("NFKD", s or "")
    s = "".join(c for c in s if not unicodedata.combining(c)).lower()
    s = s.replace("&", " and ").replace("+", " and ")
    # Dots and apostrophes close up rather than split a word:
    # "U.F.O" = "UFO", "Don't" = "Dont", "A.R. Kane" = "AR Kane".
    s = re.sub(r"[.'\u2019]", "", s)
    s = re.sub(r"[^\w\s]", " ", s)
    return " ".join(s.split())


def _artist_names(artist):
    """'A feat. B & C' -> {'a', 'b', 'c', 'a feat b and c'}: each credited
    name, folded, without a leading 'the'."""
    import re
    raw = artist or ""
    parts = re.split(r"\s*(?:,|&|\+|/|;|\bfeat\.?|\bft\.?|\bfeaturing\b|\bwith\b|\bvs\.?|\bx\b|\band\b)\s*",
                     raw, flags=re.I)
    names = {_fold(p) for p in parts + [raw]}
    names = {n[4:] if n.startswith("the ") else n for n in names}
    return {n for n in names if n}


def _artist_ok(ours, theirs):
    a, b = _artist_names(ours), _artist_names(theirs)
    if a & b:
        return True
    # 'ESG' vs 'ESG & Friends' style containment, whole words only,
    # and not on very short names.
    fa, fb = _fold(ours), _fold(theirs)
    for x, y in ((fa, fb), (fb, fa)):
        if len(x) >= 3 and f" {x} " in f" {y} ":
            return True
    return False


def _core_title(title):
    """Title without '(Remastered)', '[12" Version]', ' - Radio Edit', 'feat. X'."""
    import re
    t = title or ""
    t = re.sub(r"[\(\[].*?[\)\]]", " ", t)
    t = re.sub(r"\s+-\s+.*$", " ", t)
    t = re.sub(r"\b(feat\.?|ft\.?|featuring)\b.*$", " ", t, flags=re.I)
    return _fold(t)


def _title_ok(ours, theirs):
    import difflib
    a, b = _core_title(ours), _core_title(theirs)
    if not a or not b:
        return False
    if a.replace(" ", "") == b.replace(" ", ""):      # "Love 2" = "Love2"
        return True
    return a == b or difflib.SequenceMatcher(None, a, b).ratio() >= 0.92


def _is_other_version(ours, theirs):
    """Their title says remix / live / edit… and ours doesn't."""
    o, t = _fold(ours), _fold(theirs)
    return any(f" {w} " in f" {t} " and f" {w} " not in f" {o} " for w in _VERSION_WORDS)


def _pick(artist, title, results):
    """The best result that is really this song, or None. Never a guess."""
    ok = [r for r in results
          if _artist_ok(artist, r.get("artistName", "")) and _title_ok(title, r.get("trackName", ""))]
    if not ok:
        return None

    def rank(r):
        compilation = (r.get("collectionArtistName") or "").lower() == "various artists"
        return (
            _is_other_version(title, r.get("trackName", "")),        # the original first
            _fold(r.get("trackName", "")) != _fold(title),           # exact title next
            compilation,                                             # the artist's own release
            _fold(r.get("artistName", "")) != _fold(artist),         # exact artist credit
        )
    return min(ok, key=rank)


def _itunes_track(artist, title):
    """Apple's match for a song: dict(artwork, apple_url, matched_artist,
    matched_title), all None when Apple doesn't have it. None (no dict) when
    the lookup itself failed, so a timeout or rate limit isn't saved as a miss."""
    import requests
    try:
        r = requests.get("https://itunes.apple.com/search",
                         params={"term": f"{artist} {title}", "entity": "song",
                                 "media": "music", "limit": 25},
                         timeout=6)
        if not r.ok:
            return None
        results = r.json().get("results") or []
    except Exception:
        return None
    best = _pick(artist, title, results)
    if best is None:
        return {"artwork": None, "apple_url": None, "matched_artist": None, "matched_title": None}
    art = best.get("artworkUrl100")
    if art:
        art = art.replace("100x100bb", "600x600bb")
    return {"artwork": art, "apple_url": best.get("trackViewUrl"),
            "matched_artist": best.get("artistName"), "matched_title": best.get("trackName")}


# ---- cache

def _cached(conn, key):
    """(artwork, apple_url) if the saved row is still good, else None.
    An override always wins. Misses are kept a week; rows saved under older
    matching rules are redone."""
    o = conn.execute("SELECT artwork, apple_url FROM track_link_overrides WHERE artist = ? AND title = ?",
                     key).fetchone()
    if o is not None:
        return (o[0], o[1])
    row = conn.execute("SELECT artwork, apple_url, ts, v FROM track_links WHERE artist = ? AND title = ?",
                       key).fetchone()
    if row is None or (row[3] or 1) < LINKS_VERSION:
        return None
    if row[0] is None and _time.time() - (row[2] or 0) > 7 * 86400:
        return None
    return (row[0], row[1])


def _save(conn, key, m):
    conn.execute(
        "INSERT OR REPLACE INTO track_links "
        "(artist, title, artwork, apple_url, ts, matched_artist, matched_title, v) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (key[0], key[1], m["artwork"], m["apple_url"], _time.time(),
         m["matched_artist"], m["matched_title"], LINKS_VERSION))


def _links(art, apple, artist, title):
    from urllib.parse import quote
    return {
        "artwork": art,
        "apple_music": apple,
        # No Spotify key needed: a search link opens the Spotify app on the song.
        "spotify": "https://open.spotify.com/search/" + quote(f"{artist} {title}"),
    }


def _track_links(conn, artist, title):
    """Cached, checked iTunes lookup for one song."""
    key = (artist.lower(), title.lower())
    with _track_links_lock:
        _ensure_track_links(conn)
        hit = _cached(conn, key)
    if hit is None:
        m = _itunes_track(artist, title)
        if m is None:                       # lookup failed: no link this time, nothing saved
            return _links(None, None, artist, title)
        with _track_links_lock:
            _save(conn, key, m)
            conn.commit()
        hit = (m["artwork"], m["apple_url"])
    return _links(hit[0], hit[1], artist, title)


def _links_many(pairs):
    """[(artist, title)] -> [{artwork, apple_music, spotify}], same order.
    The uncached ones are looked up in parallel so a list of ten random songs
    doesn't take ten round trips."""
    from concurrent.futures import ThreadPoolExecutor
    keys = [(a.lower(), t.lower()) for a, t in pairs]
    found = {}
    conn = _conn()
    try:
        with _track_links_lock:
            _ensure_track_links(conn)
            for k in keys:
                hit = _cached(conn, k)
                if hit is not None:
                    found[k] = hit
        need = [(p, k) for p, k in zip(pairs, keys) if k not in found]
        if need:
            with ThreadPoolExecutor(max_workers=6) as ex:
                results = list(ex.map(lambda pk: _itunes_track(*pk[0]), need))
            with _track_links_lock:
                for (_, k), m in zip(need, results):
                    if m is None:
                        continue
                    _save(conn, k, m)
                    found[k] = (m["artwork"], m["apple_url"])
                conn.commit()
    finally:
        conn.close()
    return [_links(*found.get(k, (None, None)), a, t) for (a, t), k in zip(pairs, keys)]


def relink_all(pause=3.2):
    """Redo every saved link under the current rules, gently (Apple allows
    roughly 20 searches a minute). Prints what changed. Safe to stop and
    rerun: finished rows are skipped.
        python3 -c "import dna; dna.relink_all()"
    """
    conn = _conn()
    try:
        with _track_links_lock:
            _ensure_track_links(conn)
            conn.commit()
        rows = conn.execute("SELECT artist, title, apple_url FROM track_links "
                            "WHERE v IS NULL OR v < ?", (LINKS_VERSION,)).fetchall()
        print(f"{len(rows)} links to check")
        dropped = changed = kept = failed = 0
        for i, (artist, title, old) in enumerate(rows, 1):
            m = _itunes_track(artist, title)
            if m is None:
                failed += 1
                _time.sleep(pause * 3)
                continue
            with _track_links_lock:
                _save(conn, (artist, title), m)
                conn.commit()
            if old and not m["apple_url"]:
                dropped += 1
                print(f"  dropped  {artist} - {title}")
            elif old and m["apple_url"] != old:
                changed += 1
                print(f"  changed  {artist} - {title}  ->  {m['matched_artist']} - {m['matched_title']}")
            else:
                kept += 1
            if i % 50 == 0:
                print(f"  {i}/{len(rows)}")
            _time.sleep(pause)
        print(f"done: {kept} kept, {changed} changed, {dropped} dropped, {failed} failed (rerun to retry)")
    finally:
        conn.close()


@app.route("/dna/tracks/<station>")
def dna_tracks(station):
    """
    Three songs heard on a station for today's recs: popular, middle, deep.
    ?date=YYYY-MM-DD (listener's local date) keeps them steady all day.
    Each: tier, title, artist, year, category, playcount, artwork, apple_music, spotify.
    """
    date = (request.args.get("date") or "")[:10] or datetime.date.today().isoformat()
    conn = _conn()

    def on_apple_music(t):
        # Only songs Apple Music has, so every row gets real artwork.
        links = _track_links(conn, t["artist"], t["title"])
        if not (links["artwork"] and links["apple_music"]):
            return None
        return dict(t, **links)

    try:
        tracks = station_stats.daily_tracks(conn, station, date, accept=on_apple_music)
    finally:
        conn.close()
    resp = jsonify(tracks)
    if not tracks:
        resp.status_code = 404
    resp.headers["Access-Control-Allow-Origin"] = "*"
    return resp


@app.route("/dna/similar/<station>")
def dna_similar(station):
    """You Might Like for one station (shared by the site and the app). ?n= (default 30)."""
    n = max(1, min(request.args.get("n", 30, type=int), 100))
    conn = _conn()
    try:
        dna_ = rollups(conn)["dna"]
    finally:
        conn.close()
    if station not in dna_["radar"]:
        resp = jsonify([]); resp.status_code = 404
    else:
        resp = jsonify(station_stats.similar_stations(dna_, station, n))
    resp.headers["Access-Control-Allow-Origin"] = "*"
    return resp


@app.route("/dna/match")
def dna_match():
    """Find-your-station: ?user=<Last.fm username>."""
    user = (request.args.get("user") or "").strip()
    key = user.lower()
    hit = _match_cache.get(key)
    if hit and _time.time() - hit[0] < MATCH_TTL:
        resp = jsonify(hit[1])
    else:
        conn = _conn()
        try:
            profile = radio_match.listener_profile(conn, user)
            result = radio_match.match(conn, rollups(conn)["dna"], profile)
            _match_cache[key] = (_time.time(), result)
            resp = jsonify(result)
        except radio_match.MatchError as e:
            resp = jsonify({"error": str(e)}); resp.status_code = 400
        except radio_match.ConfigError:
            app.logger.exception("match not configured")
            resp = jsonify({"error": "Matching isn't switched on yet. Check back soon."}); resp.status_code = 503
        except Exception as e:   # Last.fm down, timeouts, ...
            app.logger.exception("match failed")
            resp = jsonify({"error": "Couldn't reach Last.fm right now. Try again in a minute."}); resp.status_code = 502
        finally:
            conn.close()
    resp.headers["Access-Control-Allow-Origin"] = "*"
    return resp


@app.route("/dna/stations.csv")
def dna_stations_csv():
    conn = _conn()
    try:
        stations = rollups(conn)["stations"]
        axis = rollups(conn)["dna"]["categories"]
    finally:
        conn.close()
    if not stations:
        return csv_response(["station"], [], "stations.csv")

    base = [k for k in stations[0] if k not in ("genres", "cells", "computed_at")]
    header = base + [f"pct_{c}" for c in axis]
    rows = ([s[k] for k in base] + [s["genres"][c] for c in axis] for s in stations)
    return csv_response(header, rows, "stations.csv")


@app.route("/dna/tags.csv")
def dna_tags_csv():
    """Uncategorized tags + a blank category column, ready to be filled in."""
    min_n = request.args.get("min", 1, type=int)
    conn = _conn()
    try:
        rows = [(tag, n, "") for tag, n in station_stats.uncategorized(conn, min_n)]
    finally:
        conn.close()
    return csv_response(["tag", "count", "category"], rows, "uncategorized-tags.csv")


@app.route("/dna/categories.csv")
def dna_categories_csv():
    """The existing category vocabulary, to check mappings against."""
    return csv_response(["category"], ((c,) for c in genres.all_categories()),
                        "categories.csv")


@app.route("/dna/plays.csv")
def dna_plays_csv():
    """Full poll export — not capped, unlike the on-page table."""
    conn = _conn()
    try:
        cur = conn.execute(f"SELECT {TABLE_COLS} FROM plays ORDER BY ts DESC")
        header = [d[0] for d in cur.description]
        rows = [tuple(r) for r in cur]
    finally:
        conn.close()
    return csv_response(header, rows, "plays.csv")


# ---- Spotify playlists, made on One Radio's own Spotify account ------------
#
# Listeners never sign in to Spotify. One Radio's account signs in once
# (/dna/spotify/login?key=...), the server keeps its refresh token, and every
# playlist is made on that account; the app just opens the link.
#
# Credentials live in spotify.json next to plays.db (not in git):
#   {"client_id": "...", "client_secret": "...", "admin_key": "..."}

SPOTIFY_CONFIG = DB_PATH.parent / "spotify.json"
SPOTIFY_COVER = Path(__file__).resolve().parent / "assets" / "spotify-cover.jpg"
SPOTIFY_REDIRECT = "https://www.one.radio/dna/spotify/callback"
SPOTIFY_SCOPES = "playlist-modify-public playlist-modify-private ugc-image-upload"
SPOTIFY_KEEP_DAYS = 7          # older playlists come off One Radio's profile

_spotify_lock = threading.Lock()          # token refresh
_spotify_make_lock = threading.Lock()     # one playlist build at a time


def _spotify_config():
    import json
    try:
        return json.loads(SPOTIFY_CONFIG.read_text())
    except Exception:
        return None


def _ensure_spotify_tables(conn):
    conn.execute("CREATE TABLE IF NOT EXISTS spotify_auth ("
                 "  id INTEGER PRIMARY KEY CHECK (id = 1),"
                 "  user_id TEXT, refresh_token TEXT, access_token TEXT, expires REAL)")
    conn.execute("CREATE TABLE IF NOT EXISTS spotify_links ("
                 "  artist TEXT, title TEXT, uri TEXT, url TEXT,"
                 "  matched_artist TEXT, matched_title TEXT, ts REAL,"
                 "  PRIMARY KEY (artist, title))")
    conn.execute("CREATE TABLE IF NOT EXISTS spotify_playlists ("
                 "  key TEXT PRIMARY KEY, playlist_id TEXT, url TEXT, ts REAL, removed INTEGER DEFAULT 0)")
    # the one daily playlist that gets each day's songs (never cleaned up)
    conn.execute("CREATE TABLE IF NOT EXISTS spotify_daily ("
                 "  id INTEGER PRIMARY KEY CHECK (id = 1), playlist_id TEXT, url TEXT, date TEXT, ts REAL)")


def _spotify_state(cfg, ts=None, nonce=None):
    """Signed login state (time.nonce.sig), so the callback can check it came
    from our login page whichever server worker handles it."""
    import hmac
    import hashlib
    import secrets
    ts = ts or str(int(_time.time()))
    nonce = nonce or secrets.token_urlsafe(8)
    sig = hmac.new(cfg["admin_key"].encode(), f"{ts}.{nonce}".encode(), hashlib.sha256).hexdigest()[:24]
    return f"{ts}.{nonce}.{sig}"


def _spotify_state_ok(cfg, state):
    import hmac
    try:
        ts, nonce, _ = state.split(".", 2)
    except ValueError:
        return False
    return (hmac.compare_digest(_spotify_state(cfg, ts, nonce), state)
            and _time.time() - int(ts) < 600)


def _spotify_token_request(data):
    import requests
    cfg = _spotify_config() or {}
    r = requests.post("https://accounts.spotify.com/api/token", data=data,
                      auth=(cfg.get("client_id", ""), cfg.get("client_secret", "")), timeout=10)
    r.raise_for_status()
    return r.json()


def _spotify_token(conn):
    """A live access token for One Radio's account, refreshed when stale."""
    with _spotify_lock:
        _ensure_spotify_tables(conn)
        row = conn.execute("SELECT refresh_token, access_token, expires FROM spotify_auth WHERE id = 1").fetchone()
        if row is None or not row[0]:
            raise RuntimeError("Spotify isn't connected: visit /dna/spotify/login")
        if row[1] and (row[2] or 0) > _time.time() + 60:
            return row[1]
        tok = _spotify_token_request({"grant_type": "refresh_token", "refresh_token": row[0]})
        conn.execute("UPDATE spotify_auth SET access_token = ?, expires = ?, refresh_token = ? WHERE id = 1",
                     (tok["access_token"], _time.time() + tok.get("expires_in", 3600),
                      tok.get("refresh_token") or row[0]))
        conn.commit()
        return tok["access_token"]


def _spotify(conn, method, path, **kw):
    """Web API call as One Radio. Waits out a rate limit once."""
    import requests
    extra = kw.pop("headers", {})
    for attempt in range(2):
        r = requests.request(method, "https://api.spotify.com/v1" + path, timeout=12,
                             headers={"Authorization": f"Bearer {_spotify_token(conn)}", **extra}, **kw)
        if r.status_code == 429 and attempt == 0:
            _time.sleep(min(int(r.headers.get("Retry-After", "2")), 10))
            continue
        return r
    return r


@app.route("/dna/spotify/login")
def spotify_login():
    """One-time: sign in as One Radio's Spotify account. ?key= is admin_key."""
    from urllib.parse import urlencode
    from flask import redirect
    cfg = _spotify_config()
    if not cfg or request.args.get("key") != cfg.get("admin_key"):
        return "Not allowed.", 403
    state = _spotify_state(cfg)
    return redirect("https://accounts.spotify.com/authorize?" + urlencode({
        "client_id": cfg["client_id"], "response_type": "code", "redirect_uri": SPOTIFY_REDIRECT,
        "scope": SPOTIFY_SCOPES, "state": state, "show_dialog": "true"}))


@app.route("/dna/spotify/callback")
def spotify_callback():
    import requests
    cfg = _spotify_config() or {}
    if not cfg.get("admin_key") or not _spotify_state_ok(cfg, request.args.get("state", "")):
        return "Sign-in expired or not started here. Start again at /dna/spotify/login.", 400
    if "code" not in request.args:
        return f"Spotify said: {request.args.get('error', 'no code')}", 400
    tok = _spotify_token_request({"grant_type": "authorization_code", "code": request.args["code"],
                                  "redirect_uri": SPOTIFY_REDIRECT})
    r = requests.get("https://api.spotify.com/v1/me", timeout=10,
                     headers={"Authorization": f"Bearer {tok['access_token']}"})
    if not r.ok:
        # Spotify answers in plain text here, e.g. 403 "Check settings on
        # developer.spotify.com/dashboard, the user may not be registered."
        return (f"Signed in, but Spotify refused the account ({r.status_code}): {r.text[:300]}\n\n"
                "In a development-mode app, this account must be the app's owner or be added "
                "under User Management in the Spotify developer dashboard."), 502, {"Content-Type": "text/plain"}
    me = r.json()
    conn = _conn()
    try:
        with _spotify_lock:
            _ensure_spotify_tables(conn)
            conn.execute("INSERT OR REPLACE INTO spotify_auth VALUES (1, ?, ?, ?, ?)",
                         (me.get("id"), tok["refresh_token"], tok["access_token"],
                          _time.time() + tok.get("expires_in", 3600)))
            conn.commit()
    finally:
        conn.close()
    return f"Connected as {me.get('display_name') or me.get('id')}. Playlists will be made on this account."


def _spotify_search(conn, artist, title):
    """Spotify's results for a song: field search first, then plain words.
    Raises on an error answer, so it's logged and not saved as a miss."""
    items = []
    for q in (f'track:"{_core_title(title) or title}" artist:"{artist}"', f"{artist} {_core_title(title) or title}"):
        r = _spotify(conn, "GET", "/search", params={"q": q, "type": "track", "limit": 10})
        if not r.ok:
            raise RuntimeError(f"search {r.status_code}: {r.text[:200]}")
        items = (r.json().get("tracks") or {}).get("items") or []
        if items:
            break
    return items


@app.route("/dna/spotify/test")
def spotify_test():
    """Debug: what Spotify returns for one song and which results pass.
    /dna/spotify/test?key=<admin_key>&artist=ESG&title=UFO"""
    cfg = _spotify_config()
    if not cfg or request.args.get("key") != cfg.get("admin_key"):
        return "Not allowed.", 403
    artist, title = request.args.get("artist", ""), request.args.get("title", "")
    conn = _conn()
    try:
        items = _spotify_search(conn, artist, title)
        return jsonify([{
            "name": t.get("name"),
            "artists": [a.get("name") for a in t.get("artists", [])],
            "artist_ok": any(_artist_ok(artist, a.get("name", "")) for a in t.get("artists", [])),
            "title_ok": _title_ok(title, t.get("name", "")),
            "uri": t.get("uri"),
        } for t in items])
    except Exception as e:
        return jsonify({"error": str(e)}), 502
    finally:
        conn.close()


def _spotify_match(conn, artist, title):
    """(uri, url) for a song on Spotify, checked like the Apple Music links;
    (None, None) when there's no real match. Misses kept a week; a failed
    search isn't saved."""
    key = (artist.lower(), title.lower())
    row = conn.execute("SELECT uri, url, ts FROM spotify_links WHERE artist = ? AND title = ?", key).fetchone()
    if row is not None and not (row[0] is None and _time.time() - (row[2] or 0) > 7 * 86400):
        return row[0], row[1]
    try:
        items = _spotify_search(conn, artist, title)
    except Exception as e:
        print(f"spotify search failed for {artist} - {title}: {e}", flush=True)
        return None, None

    ok = [t for t in items
          if any(_artist_ok(artist, a.get("name", "")) for a in t.get("artists", []))
          and _title_ok(title, t.get("name", ""))]
    best = None
    if ok:
        best = min(ok, key=lambda t: (
            _is_other_version(title, t.get("name", "")),
            _fold(t.get("name", "")) != _fold(title),
            (t.get("album") or {}).get("album_type") == "compilation",
            -(t.get("popularity") or 0)))
    uri = best and best.get("uri")
    url = best and (best.get("external_urls") or {}).get("spotify")
    conn.execute("INSERT OR REPLACE INTO spotify_links VALUES (?, ?, ?, ?, ?, ?, ?)",
                 (key[0], key[1], uri, url,
                  best and ", ".join(a.get("name", "") for a in best.get("artists", [])),
                  best and best.get("name"), _time.time()))
    conn.commit()
    return uri, url


def _spotify_add(conn, playlist_id, uris):
    """Add songs, 100 at a time. Spotify has been moving this from
    /tracks to /items, so try /items and fall back. Raises with Spotify's
    answer if neither takes them."""
    for i in range(0, len(uris), 100):
        chunk = {"uris": uris[i:i + 100]}
        r = _spotify(conn, "POST", f"/playlists/{playlist_id}/items", json=chunk)
        if not r.ok:
            first = f"items {r.status_code}: {r.text[:160]}"
            r = _spotify(conn, "POST", f"/playlists/{playlist_id}/tracks", json=chunk)
            if not r.ok:
                raise RuntimeError(f"{first}; tracks {r.status_code}: {r.text[:160]}")


def _spotify_still_followed(conn, playlist_id):
    """Is the playlist still on One Radio's account? Deleting a playlist in
    Spotify only unfollows it, and the old link still opens it, so ask.
    When Spotify can't say, assume yes rather than make duplicates."""
    try:
        # A playlist deleted for good answers 404 here.
        r = _spotify(conn, "GET", f"/playlists/{playlist_id}", params={"fields": "id"})
        if r.status_code == 404:
            return False
        me = conn.execute("SELECT user_id FROM spotify_auth WHERE id = 1").fetchone()
        r = _spotify(conn, "GET", f"/playlists/{playlist_id}/followers/contains",
                     params={"ids": me[0]} if me and me[0] else None)
        if r.status_code == 404:
            return False
        if r.ok:
            answer = r.json()
            return bool(answer[0]) if isinstance(answer, list) and answer else True
    except Exception as e:
        print(f"spotify follow check failed: {e}", flush=True)
    return True


def _spotify_cleanup(conn):
    """Take playlists older than SPOTIFY_KEEP_DAYS off One Radio's profile.
    (Spotify can't delete a playlist; unfollowing hides it. Anyone who saved
    it keeps it.)"""
    old = conn.execute("SELECT key, playlist_id FROM spotify_playlists WHERE removed = 0 AND ts < ?"
                       " AND playlist_id NOT IN (SELECT playlist_id FROM spotify_daily WHERE playlist_id IS NOT NULL)",
                       (_time.time() - SPOTIFY_KEEP_DAYS * 86400,)).fetchall()
    for key, pid in old:
        try:
            r = _spotify(conn, "DELETE", f"/playlists/{pid}/followers")
            if r.ok or r.status_code == 404:
                conn.execute("UPDATE spotify_playlists SET removed = 1 WHERE key = ?", (key,))
        except Exception:
            break
    conn.commit()


def _spotify_make(conn, date, name, stations, intro=None, description=None):
    """
    Build (or reuse) a Spotify playlist on One Radio's account.
    stations: [{"name": str, "tracks": [{"artist", "title"}, ...]}, ...]
    intro: optional first sentence of the description.
    description: use exactly this description instead (cut to 300 characters).
    Returns (dict, http_status): {"url", "count"} / {"url", "reused": True} / {"error"}.
    The same songs on the same date reuse one playlist (unless it's been
    deleted from One Radio's account, then a fresh one is made).
    """
    import hashlib
    import json
    import base64
    stations = [s for s in (stations or []) if s.get("name") and s.get("tracks")]
    if not stations:
        return {"error": "no tracks"}, 400
    key = hashlib.sha1(json.dumps([date, [[s["name"], [[t.get("artist", ""), t.get("title", "")]
                                                         for t in s["tracks"]]] for s in stations]],
                                  sort_keys=True).encode()).hexdigest()
    try:
        with _spotify_make_lock:
            _ensure_spotify_tables(conn)
            row = conn.execute("SELECT url, playlist_id FROM spotify_playlists WHERE key = ? AND removed = 0",
                               (key,)).fetchone()
            if row:
                if _spotify_still_followed(conn, row[1]):
                    return {"url": row[0], "reused": True}, 200
                # Deleted from One Radio's account (Spotify's "delete" is an
                # unfollow): build a fresh one below.
                conn.execute("UPDATE spotify_playlists SET removed = 1 WHERE key = ?", (key,))
                conn.commit()

            uris, lines = [], []
            for s in stations:
                mine = []
                for t in s["tracks"]:
                    uri, _ = _spotify_match(conn, t.get("artist", ""), t.get("title", ""))
                    if uri and uri not in uris:
                        uris.append(uri)
                        mine.append(t.get("title", ""))
                if mine:
                    lines.append(f'{s["name"]}, from "{mine[0]}" to "{mine[-1]}"' if len(mine) > 1
                                 else f'{s["name"]}, "{mine[0]}"')
            if not uris:
                return {"error": "none of today's tracks are on Spotify"}, 404

            # Spotify descriptions are one line (no line breaks), max 300 characters.
            lead = (intro + " ") if intro else ""
            desc = lead + "Featuring tracks heard on " + "; ".join(lines) + ". From One Radio."
            if len(desc) > 300:
                desc = lead + "Featuring tracks heard on " + ", ".join(s["name"] for s in stations) + "."
            desc = (description or desc)[:300]

            r = _spotify(conn, "POST", "/me/playlists",
                         json={"name": name[:100], "description": desc, "public": True})
            if not r.ok:
                return {"error": f"Spotify wouldn't create the playlist ({r.status_code})"}, 502
            pl = r.json()
            try:
                _spotify_add(conn, pl["id"], uris)
            except RuntimeError as e:
                # Don't leave (or hand out) an empty playlist.
                print(f"spotify add failed: {e}", flush=True)
                _spotify(conn, "DELETE", f"/playlists/{pl['id']}/followers")
                return {"error": f"Spotify wouldn't add the songs ({e})"}, 502
            if SPOTIFY_COVER.exists():
                try:
                    _spotify(conn, "PUT", f"/playlists/{pl['id']}/images",
                             data=base64.b64encode(SPOTIFY_COVER.read_bytes()),
                             headers={"Content-Type": "image/jpeg"})
                except Exception:
                    pass   # the playlist is fine without its cover

            url = (pl.get("external_urls") or {}).get("spotify") or f"https://open.spotify.com/playlist/{pl['id']}"
            conn.execute("INSERT OR REPLACE INTO spotify_playlists VALUES (?, ?, ?, ?, 0)",
                         (key, pl["id"], url, _time.time()))
            conn.commit()
            try:
                _spotify_cleanup(conn)
            except Exception:
                pass
            return {"url": url, "count": len(uris)}, 200
    except RuntimeError as e:       # not connected
        return {"error": str(e)}, 503


@app.route("/dna/playlist/spotify", methods=["POST"])
def spotify_playlist():
    """
    A Spotify playlist on One Radio's account for songs the app sends.
    Body: {"date": "YYYY-MM-DD", "name": "...",
           "stations": [{"name": "SWU", "tracks": [{"artist", "title"}, ...]}, ...]}
    -> {"url", "count"}. (The daily playlist's link now comes with /dna/taste.)
    """
    body = request.get_json(silent=True) or {}
    date = str(body.get("date") or datetime.date.today().isoformat())[:10]
    name = str(body.get("name") or "One Radio Recs")
    conn = _conn()
    try:
        out, status = _spotify_make(conn, date, name, body.get("stations"))
    finally:
        conn.close()
    return jsonify(out), status


# ---- A taste of One Radio: one daily playlist, the same for everyone ------

TASTE_SIZE = 20
TASTE_TIERS = ("popular", "middle", "deep")
_taste_lock = threading.Lock()


def _listed_stations():
    """Station names the site/app list (not hidden, not tuner-only), from the
    poller's info.json. None if it can't be read (then nothing is filtered)."""
    import json
    try:
        data = json.loads((DB_PATH.parent / "info.json").read_text())
    except Exception:
        return None
    return {k for k, v in data.items()
            if isinstance(v, dict) and not v.get("hidden") and not v.get("tuner_only")}


def _taste_song(conn, station, date, want, rng, max_tries=5):
    """One song heard on `station`, from the `want` popularity third if it can
    (else the others), that Apple Music has. Few lookups per station."""
    rows = conn.execute(
        "SELECT artist, title, category, acr_release, mb_year, lf_playcount FROM plays"
        " WHERE station = ? AND matched = 1"
        "   AND TRIM(COALESCE(title, '')) != '' AND TRIM(COALESCE(artist, '')) != ''",
        (station,)).fetchall()
    fix = station_stats.fix_text
    rows = [r for r in rows
            if station_stats._primary_artist(fix(r[0])).lower() not in station_stats._NOT_AN_ARTIST]
    if not rows:
        return None
    rows.sort(key=lambda r: -(r[5] or 0))
    n = len(rows)
    bands = dict(zip(TASTE_TIERS, (rows[:max(1, n // 3)], rows[n // 3:2 * n // 3], rows[2 * n // 3:])))
    order = [want] + [t for t in TASTE_TIERS if t != want]
    tries, seen = 0, set()
    for tier in order:
        band = list(bands[tier])
        rng.shuffle(band)
        for artist, title, category, acr_release, mb_year, playcount in band:
            artist, title = fix(artist).strip(), fix(title).strip()
            key = (artist.lower(), title.lower())
            if key in seen:
                continue
            seen.add(key)
            tries += 1
            links = _track_links(conn, artist, title)
            if links["artwork"] and links["apple_music"]:
                return {"station": station, "tier": tier, "title": title, "artist": artist,
                        "year": station_stats._plausible_year(acr_release, mb_year),
                        "category": category, "playcount": playcount, **links}
            if tries >= max_tries:
                return None
    return None


# Hand-picked days: assets/daily-lists/<date>.csv (artist,title,station) is
# used as that day's playlist, in that order, instead of the random pick.
DAILY_LISTS = Path(__file__).resolve().parent / "assets" / "daily-lists"


def _taste_from_list(conn, date):
    """The day's hand-picked songs, or None if there's no list for it.
    Each song gets its Apple Music link and artwork, and its year, category
    and Last.fm plays from the polls when we have it. Songs Apple Music
    can't find stay in (the Spotify playlist and the site still use them)."""
    import csv
    src = DAILY_LISTS / f"{date}.csv"
    if not src.exists():
        return None
    fix = station_stats.fix_text
    tracks = []
    with open(src, newline="", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            artist = (row.get("artist") or "").strip()
            title = (row.get("title") or "").strip()
            if not artist or not title:
                continue
            first = artist.split(",")[0].strip().lower()
            hit = conn.execute(
                "SELECT category, acr_release, mb_year, lf_playcount FROM plays"
                " WHERE matched = 1 AND LOWER(title) LIKE ? AND LOWER(artist) LIKE ?"
                " ORDER BY lf_playcount IS NULL, ts DESC LIMIT 1",
                (title.lower() + "%", first + "%")).fetchone()
            category, acr_release, mb_year, playcount = hit or (None, None, None, None)
            links = _track_links(conn, artist, title)
            if not links["apple_music"]:
                print(f"daily list {date}: no Apple Music match for {artist} - {title}", flush=True)
            tracks.append({"station": (row.get("station") or "").strip() or "One Radio",
                           "tier": "list", "title": fix(title), "artist": fix(artist),
                           "year": station_stats._plausible_year(acr_release, mb_year),
                           "category": category, "playcount": playcount, **links})
    return tracks


def _build_taste(conn, date):
    import random
    import statistics
    from collections import Counter
    dna_ = rollups(conn)["dna"]
    radar, totals, cats = dna_["radar"], dna_["totals"], dna_["categories"]

    tracks = _taste_from_list(conn, date)
    if tracks is None:
        listed = _listed_stations()
        eligible = sorted(s for s in radar
                          if (totals.get(s) or 0) >= station_stats.DAILY_MIN_TOTAL
                          and (listed is None or s in listed))
        rng = random.Random(f"taste|{date}")
        rng.shuffle(eligible)

        tracks = []
        for station in eligible:
            if len(tracks) >= TASTE_SIZE:
                break
            # take turns popular / middle / deep, so the mix spans the range
            want = TASTE_TIERS[len(tracks) % 3]
            song = _taste_song(conn, station, date, want, random.Random(f"taste|{date}|{station}"))
            if song:
                tracks.append(song)
        rng.shuffle(tracks)   # stations in no particular order

    # Stats for the playlist itself.
    ref = sorted(station_stats._play_score(r[0]) for r in conn.execute(
        "SELECT MAX(lf_playcount) FROM plays WHERE matched = 1"
        " GROUP BY LOWER(TRIM(artist)), LOWER(TRIM(title))"))
    for t in tracks:
        o = station_stats._track_obscurity(ref, station_stats._play_score(t.get("playcount")))
        t["obscurity"] = round(o) if o is not None else None
    obsc = [t["obscurity"] for t in tracks if t.get("obscurity") is not None]
    years = [t["year"] for t in tracks if t.get("year")]
    counts = Counter(t["category"] for t in tracks if t.get("category"))
    n_cat = sum(counts.values()) or 1
    return {
        "date": date,
        "title": "One Radio Daily",
        "tracks": tracks,
        "categories": cats,
        "stats": {
            "obscurity": round(sum(obsc) / len(obsc)) if obsc else None,
            "year_median": int(statistics.median(years)) if years else None,
            "genres": [{"category": c, "pct": round(100 * k / n_cat)} for c, k in counts.most_common()],
            "radar": [round(100 * counts.get(c, 0) / n_cat, 1) for c in cats],
        },
    }


_taste_spotify_tried = {}   # date -> last retry time


def _taste_description(payload, limit=300):
    """The playlists' wording: "Selections from across One Radio, including
    tracks heard on A, B, C, and D." Every station, Oxford comma. If that's
    over Spotify's 300 characters, as many as fit and "and N more"."""
    names = list(dict.fromkeys(t["station"] for t in payload.get("tracks", [])))
    head = "Selections from across One Radio, including tracks heard on "

    def join(xs):
        if len(xs) == 1:
            return xs[0]
        if len(xs) == 2:
            return f"{xs[0]} and {xs[1]}"
        return ", ".join(xs[:-1]) + ", and " + xs[-1]

    text = head + join(names) + "."
    k = len(names)
    while len(text) > limit and k > 1:
        k -= 1
        text = head + join(names[:k] + [f"{len(names) - k} more"]) + "."
    return text


SPOTIFY_DAILY_NAME = "One Radio Daily"
# A cover per day: assets/daily-covers/2026-12-16.jpg (or .jpeg / .png).
# Days without one get the standard cover.
DAILY_COVERS = Path(__file__).resolve().parent / "assets" / "daily-covers"


def _daily_cover(date):
    """JPEG bytes for the day's cover, sized for Spotify (base64 must stay
    under 256 KB), or the standard cover, or None."""
    import io
    from PIL import Image, ImageOps
    src = next((DAILY_COVERS / f"{date}{ext}" for ext in (".jpg", ".jpeg", ".png", ".JPG", ".PNG")
                if (DAILY_COVERS / f"{date}{ext}").exists()), None)
    if src is None:
        return SPOTIFY_COVER.read_bytes() if SPOTIFY_COVER.exists() else None
    try:
        im = ImageOps.exif_transpose(Image.open(src)).convert("RGB")
        side = min(im.size)
        left, top = (im.width - side) // 2, (im.height - side) // 2
        im = im.crop((left, top, left + side, top + side))
        for size, quality in ((800, 85), (640, 80), (640, 70), (500, 65)):
            buf = io.BytesIO()
            im.resize((size, size), Image.LANCZOS).save(buf, "JPEG", quality=quality, optimize=True)
            if len(buf.getvalue()) * 4 / 3 < 250_000:
                return buf.getvalue()
    except Exception as e:
        print(f"daily cover {src.name} failed: {e}", flush=True)
    return SPOTIFY_COVER.read_bytes() if SPOTIFY_COVER.exists() else None


def _spotify_set_cover(conn, playlist_id, date):
    import base64
    data = _daily_cover(date)
    if not data:
        return
    try:
        r = _spotify(conn, "PUT", f"/playlists/{playlist_id}/images",
                     data=base64.b64encode(data), headers={"Content-Type": "image/jpeg"})
        if not r.ok:
            print(f"taste spotify: cover {r.status_code} {r.text[:160]}", flush=True)
    except Exception as e:
        print(f"taste spotify: cover failed: {e}", flush=True)


def _near_day(a, b, days=1):
    """Are two YYYY-MM-DD dates within `days` of each other? Listeners ask
    for their own local date, so around midnight two dates are "today"."""
    try:
        return abs((datetime.date.fromisoformat(a) - datetime.date.fromisoformat(b)).days) <= days
    except Exception:
        return False


def _spotify_current(conn, playlist_id):
    """URIs in a playlist now. Spotify is moving playlist "tracks" to
    "items" (and each entry's "track" to "item"), so read either."""
    uris = []
    for path in (f"/playlists/{playlist_id}/items", f"/playlists/{playlist_id}/tracks"):
        r = _spotify(conn, "GET", path, params={"limit": 100})
        if not r.ok:
            continue
        for e in r.json().get("items") or []:
            t = e.get("item") or e.get("track") or {}
            if t.get("uri"):
                uris.append(t["uri"])
        return uris
    raise RuntimeError(f"couldn't read the playlist ({r.status_code}: {r.text[:160]})")


def _spotify_replace(conn, playlist_id, uris):
    """Swap a playlist's songs for these. One call (PUT) if Spotify allows
    it, else remove what's there and add the new ones."""
    body = {"uris": uris[:100]}
    errs = []
    for path in (f"/playlists/{playlist_id}/items", f"/playlists/{playlist_id}/tracks"):
        r = _spotify(conn, "PUT", path, json=body)
        if r.ok:
            if len(uris) > 100:
                _spotify_add(conn, playlist_id, uris[100:])
            return
        errs.append(f"PUT {path.rsplit('/', 1)[1]} {r.status_code}")

    old = list(dict.fromkeys(_spotify_current(conn, playlist_id)))
    if old:
        removed = False
        for path, key in ((f"/playlists/{playlist_id}/items", "items"),
                          (f"/playlists/{playlist_id}/tracks", "tracks")):
            r = _spotify(conn, "DELETE", path, json={key: [{"uri": u} for u in old]})
            if r.ok:
                removed = True
                break
            errs.append(f"DELETE {key} {r.status_code}: {r.text[:120]}")
        if not removed:
            raise RuntimeError("; ".join(errs))
    _spotify_add(conn, playlist_id, uris)


def _taste_spotify(conn, payload):
    """Keep ONE playlist, "One Radio Daily", on One Radio's Spotify account
    and swap in each day's songs, so its link never changes. Puts
    `spotify_url` in the payload. True if it worked."""
    import base64
    date = payload["date"]
    try:
        d = datetime.date.fromisoformat(date)
        updated = f"Updated {d.strftime('%b')} {d.day}. "
    except Exception:
        updated = ""
    description = updated + _taste_description(payload, limit=300 - len(updated))
    try:
        with _spotify_make_lock:
            _ensure_spotify_tables(conn)
            daily = conn.execute("SELECT playlist_id, url, date FROM spotify_daily WHERE id = 1").fetchone()
            pid, url, on = daily or (None, None, None)
            if pid and not _spotify_still_followed(conn, pid):
                pid = url = on = None              # deleted on Spotify: make a new one
            if pid and date <= (on or ""):
                # already on this day (or a newer one, for someone a timezone behind)
                if on == date or _near_day(date, on):
                    payload["spotify_url"] = url
                    return True
                return False

            uris = []
            for t in payload.get("tracks", []):
                uri, _ = _spotify_match(conn, t.get("artist", ""), t.get("title", ""))
                if uri and uri not in uris:
                    uris.append(uri)
            if not uris:
                print("taste spotify: none of the day's tracks are on Spotify", flush=True)
                return False

            if pid:
                _spotify_replace(conn, pid, uris)
                r = _spotify(conn, "PUT", f"/playlists/{pid}",
                             json={"name": SPOTIFY_DAILY_NAME, "description": description[:300]})
                if not r.ok:
                    print(f"taste spotify: description {r.status_code} {r.text[:160]}", flush=True)
                _spotify_set_cover(conn, pid, date)
            else:
                r = _spotify(conn, "POST", "/me/playlists",
                             json={"name": SPOTIFY_DAILY_NAME, "description": description[:300], "public": True})
                if not r.ok:
                    print(f"taste spotify: create {r.status_code} {r.text[:160]}", flush=True)
                    return False
                pl = r.json()
                pid = pl["id"]
                url = (pl.get("external_urls") or {}).get("spotify") or f"https://open.spotify.com/playlist/{pid}"
                try:
                    _spotify_add(conn, pid, uris)
                except RuntimeError as e:
                    print(f"taste spotify: add failed: {e}", flush=True)
                    _spotify(conn, "DELETE", f"/playlists/{pid}/followers")
                    return False
                _spotify_set_cover(conn, pid, date)
            conn.execute("INSERT OR REPLACE INTO spotify_daily VALUES (1, ?, ?, ?, ?)",
                         (pid, url, date, _time.time()))
            conn.commit()
            try:
                _spotify_cleanup(conn)             # old dated playlists come off the profile
            except Exception:
                pass
            payload["spotify_url"] = url
            return True
    except Exception as e:
        print(f"taste spotify failed: {e}", flush=True)
        return False


# ---- Apple Music playlists, made on One Radio's (Brayden's) Apple Music account
#
# Same idea as Spotify: the account signs in once at /dna/apple/login?key=...
# (MusicKit on the web hands back a Music User Token, good for about six
# months), and the server makes each day's playlist in that library.
#
# Apple's API can make a library playlist but can't make it public. If the
# account's profile shows new playlists, the public link turns up on its own
# (we look for it every few minutes); otherwise share it in the Music app and
# paste the link on the same admin page.
#
# Credentials live in apple.json next to plays.db (not in git):
#   {"team_id": "YK4ZD7P3RV", "key_id": "...", "key_file": "/path/AuthKey_XXXX.p8",
#    "storefront": "us"}
# The admin key is spotify.json's admin_key.

APPLE_CONFIG = DB_PATH.parent / "apple.json"
APPLE_API = "https://api.music.apple.com/v1"
_apple_lock = threading.Lock()
_apple_dev = {"token": None, "exp": 0}
_taste_apple_tried = {}   # date -> last time we made / looked for the playlist


def _apple_config():
    import json
    try:
        cfg = json.loads(APPLE_CONFIG.read_text())
    except Exception:
        return None
    if not cfg.get("private_key") and cfg.get("key_file"):
        try:
            cfg["private_key"] = Path(cfg["key_file"]).read_text()
        except Exception:
            return None
    return cfg if cfg.get("team_id") and cfg.get("key_id") and cfg.get("private_key") else None


def _admin_ok(key):
    cfg = _spotify_config() or {}
    return bool(cfg.get("admin_key")) and key == cfg["admin_key"]


def _apple_developer_token():
    """ES256 JWT signed with the MusicKit key. Made once, reused ~30 days."""
    import json
    import base64
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature
    with _apple_lock:
        if _apple_dev["token"] and _time.time() < _apple_dev["exp"] - 86400:
            return _apple_dev["token"]
        cfg = _apple_config()
        if not cfg:
            raise RuntimeError("apple.json missing or incomplete")
        b64 = lambda b: base64.urlsafe_b64encode(b).rstrip(b"=")
        now = int(_time.time())
        exp = now + 30 * 86400
        head = b64(json.dumps({"alg": "ES256", "kid": cfg["key_id"]}).encode())
        body = b64(json.dumps({"iss": cfg["team_id"], "iat": now, "exp": exp}).encode())
        key = serialization.load_pem_private_key(cfg["private_key"].encode(), password=None)
        der = key.sign(head + b"." + body, ec.ECDSA(hashes.SHA256()))
        r, s = decode_dss_signature(der)
        sig = b64(r.to_bytes(32, "big") + s.to_bytes(32, "big"))
        _apple_dev.update(token=(head + b"." + body + b"." + sig).decode(), exp=exp)
        return _apple_dev["token"]


def _ensure_apple_tables(conn):
    conn.execute("CREATE TABLE IF NOT EXISTS apple_auth ("
                 "  id INTEGER PRIMARY KEY CHECK (id = 1), user_token TEXT, ts REAL)")
    conn.execute("CREATE TABLE IF NOT EXISTS apple_playlists ("
                 "  date TEXT PRIMARY KEY, playlist_id TEXT, url TEXT, ts REAL)")
    # the one playlist that gets today's songs each day
    conn.execute("CREATE TABLE IF NOT EXISTS apple_daily ("
                 "  id INTEGER PRIMARY KEY CHECK (id = 1), playlist_id TEXT, url TEXT, date TEXT, ts REAL)")


def _apple(conn, method, path, host=APPLE_API, **kw):
    """Apple Music API call as the signed-in account."""
    import requests
    row = conn.execute("SELECT user_token FROM apple_auth WHERE id = 1").fetchone()
    if not row or not row[0]:
        raise RuntimeError("Apple Music not connected (sign in at /dna/apple/login)")
    headers = {"Authorization": f"Bearer {_apple_developer_token()}", "Music-User-Token": row[0]}
    if host != APPLE_API:
        headers["Origin"] = "https://music.apple.com"
    return requests.request(method, host + path, timeout=15, headers=headers, **kw)


def _apple_song_id(url):
    """Catalog song id from an iTunes trackViewUrl (…/album/x/123?i=456)."""
    from urllib.parse import urlparse, parse_qs
    try:
        q = parse_qs(urlparse(url).query)
        return q.get("i", [None])[0]
    except Exception:
        return None


def _apple_public_url(conn, playlist_id):
    """The playlist's public music.apple.com link, if it's been shared."""
    for path in (f"/me/library/playlists/{playlist_id}/catalog",
                 f"/me/library/playlists/{playlist_id}?include=catalog"):
        r = _apple(conn, "GET", path)
        if r.status_code == 404:
            continue
        if not r.ok:
            return None
        data = r.json()
        items = data.get("data") or []
        if path.endswith("include=catalog") and items:
            items = ((items[0].get("relationships") or {}).get("catalog") or {}).get("data") or []
        for it in items:
            url = (it.get("attributes") or {}).get("url")
            if url:
                return url
    return None


APPLE_DAILY_NAME = "One Radio Daily"
# Off: Apple won't let the server touch a playlist once it's been made public
# or edited in Music (every call on it is 401), so a daily playlist can't be
# kept up to date. Links pasted on the admin page for a date still show.
APPLE_DAILY_ENABLED = False
APPLE_AMP = "https://amp-api.music.apple.com/v1"   # what music.apple.com itself uses


def _apple_try(conn, method, path, **kw):
    """Edits the public API doesn't document (replacing songs, renaming):
    try it there, then on the host the Music web player uses."""
    r = _apple(conn, method, path, **kw)
    if r.ok or r.status_code == 404:
        return r
    r2 = _apple(conn, method, path, host=APPLE_AMP, **kw)
    return r2 if r2.ok or r2.status_code == 404 else r


def _apple_exists(conn, playlist_id):
    """Still in the library? (When Apple can't say, assume yes.)"""
    try:
        r = _apple(conn, "GET", f"/me/library/playlists/{playlist_id}")
        if r.status_code == 404:
            return False
        if r.ok:
            # A deleted playlist still answers, as a stub: no name, can't
            # be edited, last modified 1970.
            items = r.json().get("data") or []
            a = (items[0].get("attributes") or {}) if items else {}
            return bool(a.get("name")) and not (a.get("lastModifiedDate") or "").startswith("1970")
    except Exception as e:
        print(f"apple exists check failed: {e}", flush=True)
    return True


def _apple_create(conn, name, description, ids):
    r = _apple(conn, "POST", "/me/library/playlists", json={
        "attributes": {"name": name, "description": description},
        "relationships": {"tracks": {"data": [{"id": i, "type": "songs"} for i in ids]}}})
    if not r.ok:
        raise RuntimeError(f"create {r.status_code} {r.text[:300]}")
    return (r.json().get("data") or [{}])[0].get("id")


def _taste_apple(conn, payload):
    """Keep ONE playlist, "One Radio Daily", on the Apple Music account and
    ADD each new day's songs to the end of it. (Apple's API can add songs but
    not remove them, so trimming the old ones is done by hand in Music.) It
    only has to be made public once (Show in My Profile and in Search), and
    its link never changes. Puts `apple_url` in the payload when there's a
    public link. True if the payload changed.

    A link pasted on the admin page for a date wins."""
    date = payload["date"]
    _ensure_apple_tables(conn)
    manual = conn.execute("SELECT playlist_id, url FROM apple_playlists WHERE date = ?", (date,)).fetchone()
    if manual and manual[1]:
        if payload.get("apple_url") != manual[1]:
            payload["apple_url"] = manual[1]
            return True
        return False
    if not APPLE_DAILY_ENABLED or not _apple_config():
        return False
    # only today / yesterday move the playlist, not any old ?date=
    if date < (datetime.date.today() - datetime.timedelta(days=1)).isoformat():
        return False
    try:
        ids = [i for i in (_apple_song_id(t.get("apple_music")) for t in payload.get("tracks", [])) if i]
        if not ids:
            return False
        daily = conn.execute("SELECT playlist_id, url, date FROM apple_daily WHERE id = 1").fetchone()
        pid, url, on = (daily or (None, None, None))
        if pid and not _apple_exists(conn, pid):
            pid = url = on = None                  # deleted in Music: make a new one below

        if pid and (on or "") < date:
            r = _apple(conn, "POST", f"/me/library/playlists/{pid}/tracks",
                       json={"data": [{"id": i, "type": "songs"} for i in ids]})
            if r.status_code == 404:
                pid = url = on = None              # deleted: make a new one below
            elif not r.ok:
                print(f"taste apple: add songs {r.status_code} {r.text[:300]}", flush=True)
                return False
            else:
                on = date
        if not pid:
            pid, url, on = _apple_create(conn, APPLE_DAILY_NAME, _taste_description(payload), ids), None, date
            if not pid:
                return False
        if not url:
            url = _apple_public_url(conn, pid)
        conn.execute("INSERT OR REPLACE INTO apple_daily VALUES (1, ?, ?, ?, ?)", (pid, url, on, _time.time()))
        conn.commit()
        if url and (on == date or _near_day(date, on)) and payload.get("apple_url") != url:
            payload["apple_url"] = url
            return True
    except Exception as e:
        print(f"taste apple failed: {e}", flush=True)
    return False


def _taste_apple_dated(conn, payload, ids, description):
    """Fallback: a new playlist per day, "One Radio Daily (Nov 29, 2026)"."""
    date = payload["date"]
    row = conn.execute("SELECT playlist_id FROM apple_playlists WHERE date = ?", (date,)).fetchone()
    pid = row and row[0]
    if pid and not _apple_exists(conn, pid):
        pid = None                                 # deleted in Music: make it again
    if not pid:
        try:
            d = datetime.date.fromisoformat(date)
            name = f"{APPLE_DAILY_NAME} ({d.strftime('%b')} {d.day}, {d.year})"
        except Exception:
            name = APPLE_DAILY_NAME
        pid = _apple_create(conn, name, description, ids)
        if not pid:
            return False
        conn.execute("INSERT OR REPLACE INTO apple_playlists VALUES (?, ?, NULL, ?)", (date, pid, _time.time()))
        conn.commit()
    url = _apple_public_url(conn, pid)
    if url:
        conn.execute("UPDATE apple_playlists SET url = ? WHERE date = ?", (url, date))
        conn.commit()
        payload["apple_url"] = url
        return True
    return False


APPLE_ADMIN = """<!doctype html><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>One Radio, Apple Music</title>
<style>body{font:15px/1.45 system-ui,sans-serif;max-width:560px;margin:32px auto;padding:0 16px}
button{font:inherit;padding:8px 14px}input{font:inherit;width:100%;padding:8px;box-sizing:border-box}
.muted{color:#777}#msg{margin-top:10px}</style>
<h2>Apple Music</h2>
<p class="muted">{{ status }}</p>
<p><button id="signin">Sign in to Apple Music</button></p>
<h3>Today's playlist ({{ date }})</h3>
<p class="muted">{{ playlist }}</p>
<p>Public link (from Share in the Music app):</p>
<p><input id="url" placeholder="https://music.apple.com/us/playlist/…" value="{{ url or '' }}"></p>
<p><button id="save">Save link</button></p>
<div id="msg"></div>
<script src="https://js-cdn.music.apple.com/musickit/v3/musickit.js" data-web-components async></script>
<script>
const KEY = {{ key|tojson }}, DATE = {{ date|tojson }}, DEV = {{ dev|tojson }};
const msg = t => document.getElementById('msg').textContent = t;
const post = (path, body) => fetch(path, {method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({key: KEY, ...body})}).then(r => r.text());
document.getElementById('signin').onclick = async () => {
    try {
        if (!window.MusicKit) return msg('MusicKit is still loading, try again in a second.');
        await MusicKit.configure({developerToken: DEV, app: {name: 'One Radio', build: '1.0'}, storefrontId: 'us'});
        const token = await MusicKit.getInstance().authorize();
        msg(await post('/dna/apple/connect', {token}));
    } catch (e) { msg('Sign-in failed: ' + (e && (e.errorCode || e.name) ? `${e.errorCode || e.name}: ` : '') + (e && e.message || e)); console.error(e); }
};
document.getElementById('save').onclick = async () =>
    msg(await post('/dna/apple/link', {date: DATE, url: document.getElementById('url').value.trim()}));
</script>"""


@app.route("/dna/apple/login")
def apple_login():
    """Admin page: sign in to Apple Music once; paste the day's public link."""
    if not _admin_ok(request.args.get("key")):
        return "Not allowed.", 403
    try:
        dev = _apple_developer_token()
    except Exception as e:
        return f"Apple Music key isn't set up: {e}", 500, {"Content-Type": "text/plain"}
    date = (request.args.get("date") or "")[:10] or datetime.date.today().isoformat()
    conn = _conn()
    try:
        _ensure_apple_tables(conn)
        auth = conn.execute("SELECT ts FROM apple_auth WHERE id = 1").fetchone()
        pl = conn.execute("SELECT playlist_id, url FROM apple_playlists WHERE date = ?", (date,)).fetchone()
        daily = conn.execute("SELECT playlist_id, url, date FROM apple_daily WHERE id = 1").fetchone()
    finally:
        conn.close()
    status = (f"Connected {datetime.date.fromtimestamp(auth[0]).isoformat()}. Sign in again about every six months."
              if auth else "Not connected yet.")
    if daily and daily[0]:
        playlist = (f"“{APPLE_DAILY_NAME}” in your library has songs through {daily[2]}"
                    " (new days are added at the end; remove the old ones in Music).")
        playlist += (" Public link found." if daily[1] else
                     " Not public yet: in Music, turn on Show in My Profile and in Search for it (once).")
    elif pl and pl[0]:
        playlist = "Made in your library." + (" Public link found." if pl[1] else "")
    else:
        playlist = "Not made yet (it's made with the day's playlist)."
    return app.jinja_env.from_string(APPLE_ADMIN).render(
        status=status, playlist=playlist, date=date, url=pl and pl[1], key=request.args.get("key"), dev=dev)


@app.route("/dna/apple/connect", methods=["POST"])
def apple_connect():
    body = request.get_json(silent=True) or {}
    if not _admin_ok(body.get("key")):
        return "Not allowed.", 403
    if not body.get("token"):
        return "No token.", 400
    conn = _conn()
    try:
        _ensure_apple_tables(conn)
        conn.execute("INSERT OR REPLACE INTO apple_auth VALUES (1, ?, ?)", (body["token"], _time.time()))
        conn.commit()
        r = _apple(conn, "GET", "/me/library/playlists?limit=1")
    finally:
        conn.close()
    if not r.ok:
        return f"Saved, but Apple refused the library check ({r.status_code}): {r.text[:200]}"
    return "Connected. Daily playlists will be made in this library."


@app.route("/dna/apple/link", methods=["POST"])
def apple_link():
    """Set (or clear, with an empty url) a day's public Apple Music link."""
    import json
    body = request.get_json(silent=True) or {}
    if not _admin_ok(body.get("key")):
        return "Not allowed.", 403
    date, url = (body.get("date") or "")[:10], (body.get("url") or "").strip() or None
    if not date:
        return "No date.", 400
    if url and not url.startswith("https://music.apple.com/"):
        return "That doesn't look like a music.apple.com link.", 400
    conn = _conn()
    try:
        _ensure_apple_tables(conn)
        conn.execute("INSERT INTO apple_playlists (date, url, ts) VALUES (?, ?, ?)"
                     " ON CONFLICT(date) DO UPDATE SET url = excluded.url", (date, url, _time.time()))
        conn.execute("CREATE TABLE IF NOT EXISTS taste (date TEXT PRIMARY KEY, payload TEXT, ts REAL)")
        row = conn.execute("SELECT payload FROM taste WHERE date = ?", (date,)).fetchone()
        if row:
            payload = json.loads(row[0])
            if url:
                payload["apple_url"] = url
            else:
                payload.pop("apple_url", None)
            conn.execute("UPDATE taste SET payload = ? WHERE date = ?", (json.dumps(payload), date))
        conn.commit()
    finally:
        conn.close()
    return "Saved." if url else "Cleared."


TASTE_TZ = "America/Los_Angeles"     # whose midnight starts a new daily playlist
_taste_previews = {}                  # date -> (time, payload), unsaved previews


def _taste_today():
    from zoneinfo import ZoneInfo
    return datetime.datetime.now(ZoneInfo(TASTE_TZ)).date()


def _taste_saved(conn, date):
    import json
    conn.execute("CREATE TABLE IF NOT EXISTS taste (date TEXT PRIMARY KEY, payload TEXT, ts REAL)")
    row = conn.execute("SELECT payload FROM taste WHERE date = ?", (date,)).fetchone()
    return json.loads(row[0]) if row else None


def _taste_build_and_save(conn, date):
    """Build the day and keep it (if it came out full enough, or is a
    hand-picked list). Returns the payload either way. Touches nothing else:
    the Spotify playlist is only changed by /dna/taste/publish."""
    import json
    with _taste_lock:   # one build at a time; others wait and reuse it
        payload = _taste_saved(conn, date)
        if payload is None:
            payload = _build_taste(conn, date)
            if len(payload["tracks"]) >= TASTE_SIZE * 3 // 4 or (DAILY_LISTS / f"{date}.csv").exists():
                conn.execute("INSERT OR REPLACE INTO taste VALUES (?, ?, ?)",
                             (date, json.dumps(payload), _time.time()))
                conn.commit()
    return payload


def _taste_with_links(conn, payload):
    """The day's playlist links, added at answer time (not stored): the one
    Spotify playlist, if it holds this day's songs (or a day either side,
    for listeners in other time zones)."""
    payload = dict(payload)
    payload.pop("spotify_url", None)
    try:
        _ensure_spotify_tables(conn)
        row = conn.execute("SELECT url, date FROM spotify_daily WHERE id = 1").fetchone()
        if row and row[0] and (row[1] == payload["date"] or _near_day(payload["date"], row[1])):
            payload["spotify_url"] = row[0]
    except Exception:
        pass
    return payload


@app.route("/dna/taste")
def dna_taste():
    """
    A taste of One Radio: TASTE_SIZE songs from as many different stations
    (or a hand-picked list, assets/daily-lists/<date>.csv), the same for
    everyone on a given ?date=YYYY-MM-DD. Read-only as far as playlists go:
    it never changes the Spotify playlist (see /dna/taste/publish).

    - A saved day is returned as saved.
    - A day that has started somewhere (up to tomorrow, Pacific) and isn't
      saved yet is built and saved, as before.
    - Further-out days, or ?preview=1 for any day, are built but not saved:
      a preview (marked "preview": true), kept in memory for 10 minutes.

    Returns date, title, tracks [{station, tier, title, artist, year,
    category, playcount, obscurity, artwork, apple_music, spotify}],
    categories, stats {obscurity, year_median, genres [{category, pct}],
    radar [pct per category]}, spotify_url (the "One Radio Daily" playlist,
    when it holds this day's songs).
    """
    date = (request.args.get("date") or "")[:10] or _taste_today().isoformat()
    preview = request.args.get("preview") in ("1", "true", "yes")
    conn = _conn()
    try:
        payload = None if preview else _taste_saved(conn, date)
        if payload is None:
            today = _taste_today()
            try:
                saveable = datetime.date.fromisoformat(date) <= today + datetime.timedelta(days=1)
            except ValueError:
                return jsonify({"error": "date must be YYYY-MM-DD"}), 400
            if saveable and not preview:
                payload = _taste_build_and_save(conn, date)
            else:
                hit = _taste_previews.get(date)
                if hit and _time.time() - hit[0] < 600:
                    payload = hit[1]
                else:
                    with _taste_lock:
                        payload = dict(_build_taste(conn, date), preview=True)
                    _taste_previews[date] = (_time.time(), payload)
        payload = _taste_with_links(conn, payload)
    finally:
        conn.close()
    resp = jsonify(payload)
    resp.headers["Access-Control-Allow-Origin"] = "*"
    resp.headers["Cache-Control"] = "no-store"
    return resp


@app.route("/dna/taste/publish")
def dna_taste_publish():
    """Run by the server's cron: make sure today's (Pacific) playlist is built
    and saved, then put its songs, description and cover on the Spotify
    "One Radio Daily" playlist. Safe to call any number of times; it only ever
    acts on today and never moves the Spotify playlist backwards."""
    date = _taste_today().isoformat()
    conn = _conn()
    try:
        payload = _taste_saved(conn, date) or _taste_build_and_save(conn, date)
        ok = _taste_spotify(conn, dict(payload))
        row = None
        try:
            row = conn.execute("SELECT url, date FROM spotify_daily WHERE id = 1").fetchone()
        except Exception:
            pass
    finally:
        conn.close()
    return jsonify({"date": date, "tracks": len(payload.get("tracks", [])), "spotify": ok,
                    "spotify_url": row and row[0], "spotify_has": row and row[1]})



# ---------------------------------------------------------------- shelves
#
# Hand-picked rows on the site ("Our favorites", "Student radio", ...), edited
# at /dna/admin with spotify.json's admin_key. A station can sit on any number
# of shelves. The site reads GET /dna/shelves; the admin page saves the whole
# list at once with POST /dna/shelves.

SHELF_SEED = [
    ("Our favorites", []),
    ("Student radio", ["CKUT", "KUSF", "WNYU", "KALX", "WKCR", "WCFM"]),
    ("Experimental picks", []),
    ("Typically not electronic", []),
]


SHELF_STYLES = ("text", "cards", "tiles")   # paragraph / logo + blurb cards / small logos like Recently played


def _shelves_ensure(conn):
    import json
    existed = conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='shelves'").fetchone()
    conn.execute("CREATE TABLE IF NOT EXISTS shelves ("
                 "id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, "
                 "position INTEGER NOT NULL, visible INTEGER NOT NULL DEFAULT 1, "
                 "stations TEXT NOT NULL DEFAULT '[]', auto TEXT)")
    # older tables: add the `auto` column (automatic shelves, like Recently added)
    cols = {r[1] for r in conn.execute("PRAGMA table_info(shelves)")}
    if "auto" not in cols:
        conn.execute("ALTER TABLE shelves ADD COLUMN auto TEXT")
    if "style" not in cols:     # how the site draws the shelf: 'text' (a paragraph) or 'cards' (logo + blurb)
        conn.execute("ALTER TABLE shelves ADD COLUMN style TEXT")
    if "shuffle" not in cols:   # 1 = the site shows the stations in a random order
        conn.execute("ALTER TABLE shelves ADD COLUMN shuffle INTEGER NOT NULL DEFAULT 0")
    if "play_button" not in cols:   # 1 = a small play button by the heading plays the shelf in order
        conn.execute("ALTER TABLE shelves ADD COLUMN play_button INTEGER NOT NULL DEFAULT 0")
    if not existed:   # seed once, when the table is first made
        for i, (title, stations) in enumerate(SHELF_SEED):
            conn.execute("INSERT INTO shelves (title, position, visible, stations) VALUES (?, ?, 1, ?)",
                         (title, i, json.dumps(stations)))
    # Recently added always has a row: the site fills it from `added` dates,
    # the admin page only turns it on/off, renames and moves it
    if not conn.execute("SELECT 1 FROM shelves WHERE auto = 'recent'").fetchone():
        conn.execute("INSERT INTO shelves (title, position, visible, stations, auto) "
                     "VALUES ('Recently added', -1, 1, '[]', 'recent')")
    conn.commit()


def _shelves_load(conn, include_hidden=False):
    import json
    _shelves_ensure(conn)
    out = []
    for r in conn.execute("SELECT id, title, position, visible, stations, auto, style, shuffle, play_button FROM shelves ORDER BY position, id"):
        try:
            stations = [x for x in json.loads(r["stations"]) if isinstance(x, str)]
        except Exception:
            stations = []
        if not include_hidden and (not r["visible"] or (not stations and not r["auto"])):
            continue
        item = {"id": r["id"], "title": r["title"], "visible": bool(r["visible"]), "stations": stations,
                "style": r["style"] if r["style"] in SHELF_STYLES else "text",
                "shuffle": bool(r["shuffle"]), "playButton": bool(r["play_button"])}
        if r["auto"]:
            item["auto"] = r["auto"]
        out.append(item)
    return out


@app.route("/dna/shelves", methods=["GET", "POST", "OPTIONS"])
def dna_shelves():
    """GET: visible, non-empty shelves in order (all of them, hidden and empty
    too, with ?all=1 and a valid X-Admin-Key). POST: replace every shelf with
    the JSON list sent, [{title, visible, stations: [name, ...]}, ...]."""
    import json
    if request.method == "OPTIONS":
        resp = app.make_response(("", 204))
    elif request.method == "POST":
        if not _admin_ok(request.headers.get("X-Admin-Key", "")):
            resp = jsonify({"error": "bad key"}); resp.status_code = 403
        else:
            body = request.get_json(silent=True)
            if not isinstance(body, list):
                resp = jsonify({"error": "expected a list of shelves"}); resp.status_code = 400
            else:
                clean = []
                for sh in body[:50]:
                    title = str((sh or {}).get("title", "")).strip()[:80]
                    if not title:
                        continue
                    stations, seen = [], set()
                    for x in (sh.get("stations") or [])[:100]:
                        x = str(x).strip()
                        if x and x not in seen:
                            seen.add(x); stations.append(x)
                    auto = "recent" if sh.get("auto") == "recent" else None
                    if auto:
                        if any(c[3] == auto for c in clean):
                            continue          # only one Recently added
                        stations = []
                    style = sh.get("style") if sh.get("style") in SHELF_STYLES else "text"
                    shuffle = 0 if auto else (1 if sh.get("shuffle") else 0)
                    play_button = 1 if sh.get("playButton") else 0
                    clean.append((title, 1 if sh.get("visible", True) else 0, stations, auto, style, shuffle, play_button))
                conn = _conn()
                try:
                    _shelves_ensure(conn)
                    with conn:
                        conn.execute("DELETE FROM shelves")
                        for i, (title, vis, stations, auto, style, shuffle, play_button) in enumerate(clean):
                            conn.execute("INSERT INTO shelves (title, position, visible, stations, auto, style, shuffle, play_button) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                                         (title, i, vis, json.dumps(stations), auto, style, shuffle, play_button))
                    _shelves_ensure(conn)     # puts Recently added back if a save left it out
                    resp = jsonify(_shelves_load(conn, include_hidden=True))
                finally:
                    conn.close()
    else:
        everything = request.args.get("all") == "1"
        if everything and not _admin_ok(request.headers.get("X-Admin-Key", "")):
            resp = jsonify({"error": "bad key"}); resp.status_code = 403
        else:
            conn = _conn()
            try:
                resp = jsonify(_shelves_load(conn, include_hidden=everything))
            finally:
                conn.close()
    resp.headers["Access-Control-Allow-Origin"] = "*"
    resp.headers["Access-Control-Allow-Headers"] = "Content-Type, X-Admin-Key"
    resp.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
    resp.headers["Cache-Control"] = "no-store"
    return resp


# ---------------------------------------------------------------- descriptions
#
# Station blurbs ("bmoDesc") live only here. irp.py reads this table each cycle
# and writes the text into info.json, so the site, the app and Otis all show
# the same thing. Edited at /dna/admin; /dna/descriptions.csv is the backup.
# The table is filled once, when first made, from tools/descriptions_seed.json
# (the blurbs that used to sit in irp.py).

DESC_SEED = Path(__file__).resolve().parent / "tools" / "descriptions_seed.json"


def _desc_ensure(conn):
    import json
    existed = conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='descriptions'").fetchone()
    conn.execute("CREATE TABLE IF NOT EXISTS descriptions ("
                 "station TEXT PRIMARY KEY, description TEXT NOT NULL, updated REAL)")
    if not existed:
        try:
            seed = json.loads(DESC_SEED.read_text())
        except Exception:
            seed = {}
        now = _time.time()
        for station, text in seed.items():
            if isinstance(text, str) and text.strip():
                conn.execute("INSERT OR IGNORE INTO descriptions VALUES (?, ?, ?)", (station, text.strip(), now))
    conn.commit()


def _desc_load(conn):
    _desc_ensure(conn)
    return {r[0]: r[1] for r in conn.execute("SELECT station, description FROM descriptions ORDER BY station")}


@app.route("/dna/descriptions", methods=["GET", "POST", "OPTIONS"])
def dna_descriptions():
    """GET: {station: blurb}. POST (X-Admin-Key): {station: blurb, ...}; an
    empty blurb removes that station's. Returns the whole set after saving."""
    if request.method == "OPTIONS":
        resp = app.make_response(("", 204))
    elif request.method == "POST":
        body = request.get_json(silent=True)
        if not _admin_ok(request.headers.get("X-Admin-Key", "")):
            resp = jsonify({"error": "bad key"}); resp.status_code = 403
        elif not isinstance(body, dict):
            resp = jsonify({"error": "expected {station: blurb}"}); resp.status_code = 400
        else:
            conn = _conn()
            try:
                _desc_ensure(conn)
                now = _time.time()
                with conn:
                    for station, text in list(body.items())[:500]:
                        station = str(station).strip()[:120]
                        text = str(text or "").strip()[:2000]
                        if not station:
                            continue
                        if text:
                            conn.execute("INSERT INTO descriptions VALUES (?, ?, ?) "
                                         "ON CONFLICT(station) DO UPDATE SET description = excluded.description, "
                                         "updated = excluded.updated", (station, text, now))
                        else:
                            conn.execute("DELETE FROM descriptions WHERE station = ?", (station,))
                resp = jsonify(_desc_load(conn))
            finally:
                conn.close()
    else:
        conn = _conn()
        try:
            resp = jsonify(_desc_load(conn))
        finally:
            conn.close()
    resp.headers["Access-Control-Allow-Origin"] = "*"
    resp.headers["Access-Control-Allow-Headers"] = "Content-Type, X-Admin-Key"
    resp.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
    resp.headers["Cache-Control"] = "no-store"
    return resp


@app.route("/dna/descriptions.csv")
def dna_descriptions_csv():
    conn = _conn()
    try:
        rows = _desc_load(conn)
    finally:
        conn.close()
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["station", "description"])
    for station, text in rows.items():
        w.writerow([station, text])
    return Response(buf.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": "attachment; filename=descriptions.csv"})


@app.route("/dna/admin")
def dna_admin():
    return Response(ADMIN_PAGE, mimetype="text/html")


ADMIN_PAGE = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex">
<title>One Radio admin</title>
<style>
@font-face{font-family:"Archivo SemiBold";src:url("https://one.radio/assets/Archivo-SemiBold.ttf") format("truetype");}
@font-face{font-family:"Archivo Light";src:url("https://one.radio/assets/Archivo-Light.ttf") format("truetype");}
*{box-sizing:border-box}
body{margin:0;padding:24px;background:#fff;color:#111;font:14px/1.4 "Archivo Light",system-ui,sans-serif;letter-spacing:-0.03em;max-width:980px}
h1{font-family:"Archivo SemiBold";font-size:22pt;margin:0 0 4px}
p.note{margin:0 0 18px;color:#666}
button{font:inherit;border:1px solid #ddd;background:#f3f3f3;padding:6px 10px;cursor:pointer}
button:hover{background:#ffff00}
button.primary{background:#111;color:#fff;border-color:#111}
button.primary:hover{background:#ffff00;color:#000}
input[type=text],input[type=password],select{font:inherit;border:1px solid #ddd;padding:6px 8px;background:#fff}
#bar{display:flex;gap:8px;align-items:center;margin-bottom:18px;flex-wrap:wrap;position:sticky;top:0;background:#fff;padding:8px 0;z-index:5}
#status{color:#666}
.shelf{border:1px solid #e5e5e5;margin-bottom:14px;background:#fff}
.shelf.dragging{opacity:.4}
.shelf-head{display:flex;gap:8px;align-items:center;padding:8px;background:#f3f3f3;cursor:grab}
.shelf-head .title{flex:1;font-family:"Archivo SemiBold";font-size:13pt;border-color:transparent;background:transparent}
.shelf-head .title:focus{border-color:#ddd;background:#fff}
.shelf-head label{display:flex;gap:4px;align-items:center;white-space:nowrap}
.shelf.off .chips{opacity:.45}
.chips{display:flex;flex-wrap:wrap;gap:6px;padding:10px;min-height:56px}
.chip{display:flex;align-items:center;gap:6px;padding:3px 6px 3px 3px;background:#f3f3f3;cursor:grab;user-select:none}
.chip img{width:36px;height:36px;object-fit:cover;display:block;border:1px solid #e5e5e5}
.chip .x{border:none;background:none;padding:0 2px;color:#999}
.chip .x:hover{background:none;color:#000}
.chip.missing{background:#ffe0e0}
.chip.dragging{opacity:.4}
.add{display:flex;gap:6px;padding:0 10px 10px}
.autonote{color:#666;align-self:center}
.add input{flex:1}
#login{display:flex;gap:8px;align-items:center}
#dbar{display:flex;gap:10px;align-items:center;margin-bottom:12px;flex-wrap:wrap;position:sticky;top:0;background:#fff;padding:8px 0;z-index:5}
#dbar label{display:flex;gap:4px;align-items:center}
#dstatus{color:#666}
.drow{display:grid;grid-template-columns:44px 200px 1fr;gap:10px;align-items:start;padding:8px 0;border-top:1px solid #eee}
.drow img{width:44px;height:44px;object-fit:cover;border:1px solid #e5e5e5;display:block}
.drow .dn{font-family:"Archivo SemiBold"}
.drow .dn small{display:block;font-family:"Archivo Light";color:#999}
.drow textarea{font:inherit;width:100%;min-height:54px;border:1px solid #ddd;padding:6px 8px;resize:vertical}
.drow.changed textarea{border-color:#111;background:#ffffe0}
</style></head><body>
<h1>Shelves</h1>
<div id="login"><input id="key" type="password" placeholder="Admin key"><button id="go" class="primary">Open</button><span id="loginmsg"></span></div>
<div id="app" hidden>
  <div id="bar"><button id="save" class="primary">Save</button><button id="new">New shelf</button><span id="status"></span></div>
  <div id="list"></div>
  <h1 style="margin-top:36px">Descriptions</h1>
  <div id="dbar"><input id="dfilter" type="text" placeholder="Filter stations"><label><input type="checkbox" id="dmissing"> Only stations without one <span id="dmissingcount"></span></label><button id="dsave" class="primary">Save descriptions</button><span id="dstatus"></span></div>
  <div id="dlist"></div>
</div>
<datalist id="stations"></datalist>
<script>
let KEY = localStorage.getItem('oneradio-admin-key') || '';
let stations = {};   // name -> info entry
let shelves = [];
let dirty = false;
const $ = s => document.querySelector(s);
document.getElementById('key').value = KEY;

function setStatus(t){ $('#status').textContent = t; }
function markDirty(){ dirty = true; setStatus('Unsaved changes'); }
window.addEventListener('beforeunload', e => { if (dirty || Object.keys(dchanges || {}).length) { e.preventDefault(); e.returnValue = ''; } });

async function open_(){
  KEY = $('#key').value.trim();
  const r = await fetch('/dna/shelves?all=1', {headers: {'X-Admin-Key': KEY}});
  if (!r.ok) { $('#loginmsg').textContent = 'Wrong key'; return; }
  localStorage.setItem('oneradio-admin-key', KEY);
  shelves = await r.json();
  try { stations = await (await fetch('/info?cacheBust=' + Math.random())).json(); } catch (e) { stations = {}; }
  $('#stations').innerHTML = Object.keys(stations).filter(n => !stations[n].hidden).sort((a,b)=>a.localeCompare(b))
    .map(n => `<option value="${n.replace(/"/g,'&quot;')}">`).join('');
  $('#login').hidden = true; $('#app').hidden = false;
  render(); setStatus('');
  loadDescs();
}
$('#go').onclick = open_;
$('#key').addEventListener('keydown', e => { if (e.key === 'Enter') open_(); });
if (KEY) open_();

// ---------------- descriptions
let descs = {}, dchanges = {};
async function loadDescs(){
  descs = await (await fetch('/dna/descriptions?x=' + Math.random())).json();
  dchanges = {}; renderDescs();
}
// how many visible stations have no blurb (counting unsaved edits)
function updateMissingCount(){
  const n = Object.keys(stations).filter(k => !stations[k].hidden)
    .filter(k => !((k in dchanges ? dchanges[k] : descs[k]) || '').trim()).length;
  $('#dmissingcount').textContent = `(${n})`;
}
function renderDescs(){
  updateMissingCount();
  const q = $('#dfilter').value.trim().toLowerCase(), missing = $('#dmissing').checked;
  const names = Object.keys(stations).sort((a,b) => a.localeCompare(b))
    .filter(n => !stations[n].hidden)
    .filter(n => !q || n.toLowerCase().includes(q))
    .filter(n => !missing || !(n in dchanges ? dchanges[n] : descs[n]));
  const list = $('#dlist'); list.innerHTML = '';
  names.forEach(n => {
    const st = stations[n] || {};
    const row = document.createElement('div');
    row.className = 'drow' + (n in dchanges ? ' changed' : '');
    row.innerHTML = `<img alt=""><div class="dn"></div><textarea></textarea>`;
    if (st.logo) row.querySelector('img').src = st.logo; else row.querySelector('img').style.visibility = 'hidden';
    row.querySelector('.dn').textContent = n;
    const ta = row.querySelector('textarea');
    ta.value = n in dchanges ? dchanges[n] : (descs[n] || '');
    ta.oninput = () => {
      if (ta.value.trim() === (descs[n] || '')) delete dchanges[n]; else dchanges[n] = ta.value;
      row.classList.toggle('changed', n in dchanges);
      updateMissingCount();
      $('#dstatus').textContent = Object.keys(dchanges).length ? Object.keys(dchanges).length + ' unsaved' : '';
    };
    list.appendChild(row);
  });
}
$('#dfilter').oninput = renderDescs;
$('#dmissing').onchange = renderDescs;
$('#dsave').onclick = async () => {
  if (!Object.keys(dchanges).length) return;
  $('#dstatus').textContent = 'Saving…';
  const r = await fetch('/dna/descriptions', {method: 'POST', headers: {'Content-Type': 'application/json', 'X-Admin-Key': KEY}, body: JSON.stringify(dchanges)});
  if (!r.ok) { $('#dstatus').textContent = 'Save failed (' + r.status + ')'; return; }
  descs = await r.json(); dchanges = {}; renderDescs();
  $('#dstatus').textContent = 'Saved ' + new Date().toLocaleTimeString();
};

function chip(name, sh){
  const st = stations[name];
  const c = document.createElement('div');
  c.className = 'chip' + (st ? '' : ' missing'); c.draggable = true; c.dataset.name = name;
  c.title = st ? (st.hidden ? 'Hidden on the site' : name) : 'Not in /info';
  c.innerHTML = `<img alt=""><span></span><button class="x" title="Remove">✕</button>`;
  if (st && st.logo) c.querySelector('img').src = st.logo; else c.querySelector('img').remove();
  c.querySelector('span').textContent = name + (st && st.hidden ? ' (hidden)' : '');
  c.querySelector('.x').onclick = () => { sh.stations = sh.stations.filter(x => x !== name); markDirty(); render(); };
  c.addEventListener('dragstart', e => { e.stopPropagation(); c.classList.add('dragging'); dragChip = {name, from: sh}; });
  c.addEventListener('dragend', () => c.classList.remove('dragging'));
  return c;
}

let dragChip = null, dragShelf = null;

function render(){
  const list = $('#list'); list.innerHTML = '';
  shelves.forEach((sh, i) => {
    const el = document.createElement('div');
    el.className = 'shelf' + (sh.visible ? '' : ' off') + (sh.auto ? ' auto' : '');
    el.innerHTML = `
      <div class="shelf-head" draggable="true">
        <input class="title" type="text">
        <select class="sty" title="How the shelf looks on the site"><option value="text">Text</option><option value="cards">Logos</option><option value="tiles">Small logos</option></select>
        <label class="shuf-label" title="Each visitor sees the stations in a random order"><input type="checkbox" class="shuf"> Random order</label>
        <label title="A small play button by the heading plays the shelf in order; Skip goes to the next"><input type="checkbox" class="pbtn"> Play button</label>
        <label><input type="checkbox" class="vis"> On site</label>
        <button class="del">Delete</button>
      </div>
      <div class="chips"></div>
      <div class="add"><input type="text" list="stations" placeholder="Add a station"><button>Add</button></div>`;
    const t = el.querySelector('.title'); t.value = sh.title;
    t.oninput = () => { sh.title = t.value; markDirty(); };
    const sty = el.querySelector('.sty'); sty.value = sh.style || 'text';
    sty.onchange = () => { sh.style = sty.value; markDirty(); };
    const shuf = el.querySelector('.shuf'); shuf.checked = !!sh.shuffle;
    shuf.onchange = () => { sh.shuffle = shuf.checked; markDirty(); };
    const pbtn = el.querySelector('.pbtn'); pbtn.checked = !!sh.playButton;
    pbtn.onchange = () => { sh.playButton = pbtn.checked; markDirty(); };
    const v = el.querySelector('.vis'); v.checked = sh.visible;
    v.onchange = () => { sh.visible = v.checked; markDirty(); render(); };
    el.querySelector('.del').onclick = () => {
      if (!confirm(`Delete "${sh.title}"? It goes away for good once you save.`)) return;
      shelves.splice(i, 1); markDirty(); render(); };
    const chips = el.querySelector('.chips');
    if (sh.auto) {
      // filled by the site from each station's `added` date
      el.querySelector('.del').remove(); el.querySelector('.add').remove(); el.querySelector('.shuf-label').remove();
      chips.innerHTML = '';
      list.appendChild(el);
      wireShelfDrag(el, i);
      return;
    }
    sh.stations.forEach(n => chips.appendChild(chip(n, sh)));
    chips.addEventListener('dragover', e => { if (dragChip) e.preventDefault(); });
    chips.addEventListener('drop', e => {
      if (!dragChip) return; e.preventDefault();
      const target = e.target.closest('.chip');
      dragChip.from.stations = dragChip.from.stations.filter(x => x !== dragChip.name);
      sh.stations = sh.stations.filter(x => x !== dragChip.name);
      let idx = sh.stations.length;
      if (target && target.dataset.name !== dragChip.name) {
        idx = sh.stations.indexOf(target.dataset.name);
        const r = target.getBoundingClientRect();
        if (e.clientX > r.left + r.width / 2) idx += 1;
      }
      sh.stations.splice(idx, 0, dragChip.name); dragChip = null; markDirty(); render();
    });
    const inp = el.querySelector('.add input'), addBtn = el.querySelector('.add button');
    const add = () => {
      const n = inp.value.trim(); if (!n) return;
      const match = Object.keys(stations).find(k => k.toLowerCase() === n.toLowerCase()) || n;
      if (!sh.stations.includes(match)) { sh.stations.push(match); markDirty(); }
      render();
      const again = document.querySelectorAll('.shelf')[i].querySelector('.add input'); again.focus();
    };
    addBtn.onclick = add; inp.addEventListener('keydown', e => { if (e.key === 'Enter') add(); });
    wireShelfDrag(el, i);
    list.appendChild(el);
  });
}

function wireShelfDrag(el, i){
  const head = el.querySelector('.shelf-head');
  head.addEventListener('dragstart', e => { if (e.target !== head) return; dragShelf = i; el.classList.add('dragging'); });
  head.addEventListener('dragend', () => el.classList.remove('dragging'));
  el.addEventListener('dragover', e => { if (dragShelf !== null) e.preventDefault(); });
  el.addEventListener('drop', e => {
    if (dragShelf === null) return; e.preventDefault();
    const moved = shelves.splice(dragShelf, 1)[0]; shelves.splice(i, 0, moved);
    dragShelf = null; markDirty(); render();
  });
}

$('#new').onclick = () => { shelves.push({title: 'New shelf', visible: false, stations: [], style: 'text'}); markDirty(); render();
  const all = document.querySelectorAll('.shelf .title'); const last = all[all.length - 1]; last.focus(); last.select(); };

$('#save').onclick = async () => {
  setStatus('Saving…');
  const r = await fetch('/dna/shelves', {method: 'POST', headers: {'Content-Type': 'application/json', 'X-Admin-Key': KEY},
    body: JSON.stringify(shelves.map(s => ({title: s.title, visible: s.visible, stations: s.stations, auto: s.auto || null, style: s.style || 'text', shuffle: !!s.shuffle, playButton: !!s.playButton})))});
  if (!r.ok) { setStatus('Save failed (' + r.status + ')'); return; }
  shelves = await r.json(); dirty = false; render();
  setStatus('Saved ' + new Date().toLocaleTimeString());
};
</script></body></html>
"""

ensure_indexes()