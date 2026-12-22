#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# ============================================================
# MHC SHOP - WEB UTAMA (dashboard gabungan semua perangkat)
# File terpisah, tidak ikut installer akun4.sh.
#
# Jalankan di perangkat utama / server:
#   python3 web-utama.py              -> port 8090
#   python3 web-utama.py 8090         -> port pilihan
#   python3 web-utama.py --token abc  -> kiriman wajib pakai token
#
# Di tiap perangkat bot, sekali saja:
#   mhc pusat http://IP-WEB-UTAMA:8090 NamaHP
#   mhc go
#
# Data laporan tersimpan di devices.json di folder file ini.
# Sukses + penghasilan dicatat HARIAN di panel (ledger_harian),
# reset jam 00:00 waktu panel, tidak hilang saat bot run ulang.
# Angka besar di atas dan bar hari ini di chart memakai hitungan
# yang sama persis.
# ============================================================
import argparse
import http.server
import json
import os
import socket
import socketserver
import sys
import threading
import time

BASE = os.path.dirname(os.path.abspath(__file__))
DEVICES_FILE = os.environ.get(
    "MHC_DEVICES_FILE", os.path.join(BASE, "devices.json"))
TOKEN = os.environ.get("MHC_DASHBOARD_TOKEN", "")
_LOCK = threading.Lock()
# Bot melapor tiap 5 detik; 15 detik tanpa laporan = offline
ONLINE_DETIK = 15

HTML = r'''<!DOCTYPE html>
<html lang="id">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>PR SOCIAL — Dashboard Utama</title>
<script src="https://cdn.jsdelivr.net/npm/chart.js"></script>
<style>
  :root {
    --bg: #0b1120;
    --card: #131c31;
    --surface: #0d1526;
    --border: #24324d;
    --text: #f1f5f9;
    --muted: #94a3b8;
    --green: #22c55e;
    --green-bg: rgba(34, 197, 94, 0.12);
    --red: #ef4444;
    --red-bg: rgba(239, 68, 68, 0.12);
    --yellow: #eab308;
    --yellow-bg: rgba(234, 179, 8, 0.12);
    --blue: #3b82f6;
    --blue-bg: rgba(59, 130, 246, 0.14);
  }
  * { box-sizing: border-box; }
  body {
    margin: 0;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    background: var(--bg);
    color: var(--text);
    padding: 20px;
    line-height: 1.45;
  }
  .container { max-width: 1280px; margin: 0 auto; }

  /* Header */
  .header {
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    align-items: center;
    gap: 12px;
    margin-bottom: 20px;
    padding-bottom: 14px;
    border-bottom: 1px solid var(--border);
  }
  .title-wrap { display: flex; align-items: center; gap: 10px; }
  h1 { font-size: 1.25rem; margin: 0; letter-spacing: -0.01em; }
  .live-dot {
    width: 9px;
    height: 9px;
    border-radius: 50%;
    background: var(--green);
    box-shadow: 0 0 0 0 rgba(34, 197, 94, 0.6);
    animation: pulse 1.8s infinite;
  }
  @keyframes pulse {
    0% { box-shadow: 0 0 0 0 rgba(34, 197, 94, 0.6); }
    70% { box-shadow: 0 0 0 7px rgba(34, 197, 94, 0); }
    100% { box-shadow: 0 0 0 0 rgba(34, 197, 94, 0); }
  }
  .sub {
    color: var(--muted);
    font-size: 0.82rem;
    background: var(--card);
    border: 1px solid var(--border);
    padding: 5px 12px;
    border-radius: 999px;
  }

  /* Total Pendapatan */
  .total-card {
    background: linear-gradient(135deg, #131c31, #0f1a2e);
    border: 1px solid var(--border);
    border-radius: 14px;
    padding: 20px;
    margin-bottom: 16px;
    text-align: center;
  }
  .total-card .k { color: var(--muted); font-size: 0.85rem; text-transform: uppercase; letter-spacing: 0.05em; }
  .total-card .v { font-size: 2.4rem; font-weight: 700; color: var(--green); font-variant-numeric: tabular-nums; margin-top: 4px; }
  .total-card .sub-v { color: var(--muted); font-size: 0.8rem; margin-top: 4px; }
  .total-card .total-all { font-size: 1.05rem; font-weight: 700; margin-top: 8px; font-variant-numeric: tabular-nums; }
  .total-card .total-all .k2 { color: var(--muted); font-size: 0.8rem; font-weight: 600; text-transform: uppercase; letter-spacing: 0.05em; }

  /* Charts */
  .charts { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; margin-bottom: 20px; }
  .chart-card {
    background: var(--card);
    border: 1px solid var(--border);
    border-radius: 14px;
    padding: 14px 16px;
  }
  .chart-card h3 { margin: 0 0 10px; font-size: 0.95rem; color: var(--muted); font-weight: 600; }
  .chart-card canvas { max-height: 260px; }

  /* Grid & Card */
  .grid {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(360px, 1fr));
    gap: 16px;
  }
  .card {
    background: var(--card);
    border: 1px solid var(--border);
    border-radius: 14px;
    padding: 16px;
    display: flex;
    flex-direction: column;
    gap: 12px;
    box-shadow: 0 4px 20px rgba(0, 0, 0, 0.25);
  }
  .card.error { border-color: rgba(239, 68, 68, 0.75); }
  .empty {
    grid-column: 1 / -1;
    text-align: center;
    padding: 36px 16px;
    color: var(--muted);
  }
  .empty code {
    background: var(--surface);
    border: 1px solid var(--border);
    padding: 3px 8px;
    border-radius: 6px;
    color: var(--text);
  }

  .card-head {
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 8px;
  }
  .label-title { font-weight: 700; font-size: 1rem; }
  .ig {
    color: var(--blue);
    background: var(--blue-bg);
    font-size: 0.78rem;
    font-weight: 600;
    padding: 3px 9px;
    border-radius: 999px;
  }
  .device {
    color: var(--green);
    background: var(--green-bg);
    font-size: 0.72rem;
    font-weight: 600;
    padding: 3px 9px;
    border-radius: 999px;
    margin-left: 6px;
    white-space: nowrap;
  }

  .stepper {
    display: grid;
    grid-template-columns: repeat(4, 1fr);
    gap: 6px;
  }
  .step {
    font-size: 0.72rem;
    text-align: center;
    padding: 5px 4px;
    border-radius: 8px;
    background: var(--surface);
    color: var(--muted);
    border: 1px solid transparent;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }
  .step.done {
    color: var(--green);
    background: var(--green-bg);
    border-color: rgba(34, 197, 94, 0.25);
  }
  .step.active {
    color: #fff;
    background: var(--blue-bg);
    border-color: var(--blue);
    font-weight: 600;
  }

  .money {
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    gap: 8px;
  }
  .money-box {
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 8px 10px;
  }
  .money-box .k { font-size: 0.7rem; color: var(--muted); text-transform: uppercase; letter-spacing: 0.03em; }
  .money-box .v { font-size: 0.95rem; font-weight: 700; font-variant-numeric: tabular-nums; margin-top: 2px; }
  .money-box .v-sub { font-size: 0.7rem; color: var(--muted); }

  .info-list {
    display: flex;
    flex-direction: column;
    gap: 5px;
    font-size: 0.84rem;
    background: rgba(13, 21, 38, 0.55);
    border-radius: 10px;
    padding: 10px 12px;
  }
  .row { display: flex; justify-content: space-between; align-items: center; gap: 10px; }
  .row .k { color: var(--muted); flex-shrink: 0; }
  .row .v { text-align: right; word-break: break-word; font-variant-numeric: tabular-nums; }

  .badge-ready {
    color: var(--green);
    background: var(--green-bg);
    padding: 2px 8px;
    border-radius: 999px;
    font-size: 0.75rem;
    font-weight: 600;
  }
  .badge-wait {
    color: var(--yellow);
    background: var(--yellow-bg);
    padding: 2px 8px;
    border-radius: 999px;
    font-size: 0.75rem;
    font-weight: 600;
  }

  .prog-wrap { margin-top: 2px; }
  .bar {
    height: 6px;
    background: var(--surface);
    border-radius: 999px;
    margin-top: 5px;
    overflow: hidden;
  }
  .bar > div {
    height: 100%;
    background: linear-gradient(90deg, var(--blue), #60a5fa);
    border-radius: 999px;
    transition: width 0.35s ease;
  }

  .err-box {
    background: var(--red-bg);
    border: 1px solid rgba(239, 68, 68, 0.35);
    color: #fca5a5;
    border-radius: 8px;
    padding: 8px 10px;
    font-size: 0.8rem;
  }

  .antre {
    width: 100%;
    border-collapse: collapse;
    font-size: 0.8rem;
    background: var(--surface);
    border-radius: 10px;
    overflow: hidden;
    border: 1px solid var(--border);
  }
  .antre th, .antre td { padding: 7px 10px; text-align: left; }
  .antre th {
    color: var(--muted);
    font-weight: 600;
    font-size: 0.72rem;
    text-transform: uppercase;
    letter-spacing: 0.03em;
    background: rgba(255, 255, 255, 0.02);
  }
  .antre td { border-top: 1px solid var(--border); }
  .antre .num { text-align: right; font-variant-numeric: tabular-nums; }

  .stats { display: grid; grid-template-columns: repeat(3, 1fr); gap: 8px; }
  .stat {
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 8px 6px;
    text-align: center;
  }
  .stat .n { font-size: 1.25rem; font-weight: 700; font-variant-numeric: tabular-nums; }
  .stat .l { font-size: 0.68rem; color: var(--muted); letter-spacing: 0.04em; margin-top: 2px; }

  .ok { color: var(--green); }
  .bad { color: var(--red); }
  .warn { color: var(--yellow); }

  /* Daftar perangkat terhubung */
  .devices {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(240px, 1fr));
    gap: 12px;
    margin-bottom: 16px;
  }
  .device-card {
    background: var(--card);
    border: 1px solid var(--border);
    border-radius: 12px;
    padding: 12px 14px;
    cursor: pointer;
    transition: border-color 0.15s ease, transform 0.1s ease;
  }
  .device-card:hover { border-color: var(--blue); }
  .device-card:active { transform: scale(0.99); }
  .device-card.selected {
    border-color: var(--green);
    box-shadow: 0 0 0 1px var(--green), 0 4px 20px rgba(0, 0, 0, 0.25);
  }
  .device-hint { color: var(--muted); font-size: 0.72rem; margin-top: 6px; }
  .device-card.selected .device-hint { color: var(--green); }
  .filter-bar {
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    align-items: center;
    gap: 10px;
    background: var(--card);
    border: 1px solid var(--border);
    border-radius: 12px;
    padding: 10px 14px;
    margin-bottom: 16px;
    font-size: 0.88rem;
  }
  .filter-bar button {
    background: var(--green-bg);
    color: var(--green);
    border: 1px solid var(--green);
    border-radius: 999px;
    padding: 5px 14px;
    font-size: 0.8rem;
    font-weight: 600;
    cursor: pointer;
  }
  .device-head { display: flex; align-items: center; gap: 8px; }
  .device-head .dot { width: 9px; height: 9px; border-radius: 50%; flex-shrink: 0; }
  .device-head .dot.on { background: var(--green); }
  .device-head .dot.off { background: var(--red); }
  .device-status { margin-left: auto; font-size: 0.72rem; color: var(--muted); text-transform: uppercase; letter-spacing: 0.04em; }
  .device-meta { color: var(--muted); font-size: 0.8rem; margin-top: 4px; font-variant-numeric: tabular-nums; }
  .empty-device { grid-column: 1 / -1; color: var(--muted); font-size: 0.85rem; }
  .empty-device code {
    background: var(--surface);
    border: 1px solid var(--border);
    padding: 2px 7px;
    border-radius: 6px;
    color: var(--text);
  }
  .card.offline { opacity: 0.55; }

  .footer {
    color: var(--muted);
    font-size: 0.75rem;
    margin-top: 24px;
    text-align: center;
  }

  @media (max-width: 768px) {
    .charts { grid-template-columns: 1fr; }
  }
  @media (max-width: 480px) {
    body { padding: 12px; }
    .grid { grid-template-columns: 1fr; }
    .stepper { gap: 4px; }
    .step { font-size: 0.68rem; padding: 4px 2px; }
    .total-card .v { font-size: 1.8rem; }
  }
</style>
</head>
<body>
<div class="container">
  <div class="header">
    <div class="title-wrap">
      <span class="live-dot"></span>
      <h1>PR SOCIAL — Dashboard Utama</h1>
    </div>
    <div class="sub" id="sub">memuat...</div>
  </div>

  <!-- Total Pendapatan -->
  <div class="total-card">
    <div class="k" id="totalLabel">Pendapatan Hari Ini (estimasi)</div>
    <div class="v" id="totalPendapatan">$0.0000</div>
    <div class="total-all"><span class="k2">Pendapatan total</span> <span id="totalKeseluruhan">$0.0000</span></div>
    <div class="sub-v" id="totalSub">0 akun • 0 tugas sukses</div>
  </div>

  <!-- Perangkat terhubung -->
  <div class="devices" id="devices"></div>

  <!-- Charts -->
  <div class="charts">
    <div class="chart-card">
      <h3>Total Pendapatan per Akun</h3>
      <canvas id="chartBar"></canvas>
    </div>
    <div class="chart-card">
      <h3>Proporsi Total Pendapatan</h3>
      <canvas id="chartDonut"></canvas>
    </div>
  </div>

  <div class="chart-card" style="margin-bottom:20px">
    <h3 id="chartHarianTitle">Penghasilan Harian</h3>
    <canvas id="chartHarian"></canvas>
  </div>

  <div class="filter-bar" id="filterBar"></div>
  <div class="grid" id="grid"></div>
  <div class="footer" id="footer"></div>
</div>

<script>
const TAHAP = ["Start", "Eksekusi", "Jeda", "Verifikasi"];
let chartBar, chartDonut;
let selectedDeviceId = null;  // null = semua perangkat
let lastState = null;
let lastHistory = null;

function pilihPerangkat(id) {
  selectedDeviceId = (selectedDeviceId === id) ? null : id;
  if (lastState) render(lastState);
  if (lastHistory) renderHarian(lastHistory);
  document.getElementById("filterBar")
    .scrollIntoView({ behavior: "smooth", block: "start" });
}

function tampilkanSemua() {
  selectedDeviceId = null;
  if (lastState) render(lastState);
  if (lastHistory) renderHarian(lastHistory);
}
const COLORS = [
  "#3b82f6", "#22c55e", "#eab308", "#ef4444", "#a855f7",
  "#06b6d4", "#f97316", "#84cc16", "#ec4899", "#14b8a6",
];

function fmtTime(ts) {
  if (!ts) return "-";
  const d = new Date(ts * 1000);
  return d.toLocaleTimeString("id-ID");
}

function fmtUmur(detik) {
  if (detik == null) return "-";
  if (detik < 60) return detik + " dtk";
  if (detik < 3600) return Math.floor(detik / 60) + " mnt";
  return Math.floor(detik / 3600) + " jam";
}

function esc(s) {
  return String(s ?? "").replace(/[&<>"']/g, c => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  }[c]));
}

function renderCharts(accs) {
  const labels = accs.map(S =>
    `${S.label || "Akun"} (@${S.ig || "-"})${S.device ? " • " + S.device : ""}`);
  const values = accs.map(S => S.total || 0);

  // Bar chart
  if (!chartBar) {
    chartBar = new Chart(document.getElementById("chartBar"), {
      type: "bar",
      data: {
        labels,
        datasets: [{
          label: "Pendapatan $",
          data: values,
          backgroundColor: COLORS.slice(0, labels.length),
        }],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: { legend: { display: false } },
        scales: {
          y: {
            beginAtZero: true,
            ticks: { callback: v => "$" + v.toFixed(4), color: "#94a3b8" },
            grid: { color: "rgba(148,163,184,0.1)" },
          },
          x: {
            ticks: { color: "#94a3b8", font: { size: 10 } },
            grid: { display: false },
          },
        },
      },
    });
  } else {
    chartBar.data.labels = labels;
    chartBar.data.datasets[0].data = values;
    chartBar.update();
  }

  // Donut chart
  if (!chartDonut) {
    chartDonut = new Chart(document.getElementById("chartDonut"), {
      type: "doughnut",
      data: {
        labels,
        datasets: [{
          data: values,
          backgroundColor: COLORS.slice(0, labels.length),
          borderColor: "#131c31",
          borderWidth: 2,
        }],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: {
          legend: {
            position: "bottom",
            labels: { color: "#94a3b8", font: { size: 10 }, boxWidth: 12 },
          },
        },
      },
    });
  } else {
    chartDonut.data.labels = labels;
    chartDonut.data.datasets[0].data = values;
    chartDonut.update();
  }
}

function render(data) {
  lastState = data;
  const grid = document.getElementById("grid");
  const sub = document.getElementById("sub");
  const footer = document.getElementById("footer");
  const semuaAccs = data.accounts || [];
  const devs = data.devices || [];
  const nPerangkat = data.total_perangkat || devs.length;

  // Kalau perangkat terpilih sudah tidak ada, balik ke semua
  if (selectedDeviceId && !devs.some(d => d.id === selectedDeviceId)) {
    selectedDeviceId = null;
  }
  const devTerpilih = devs.find(d => d.id === selectedDeviceId) || null;
  const accs = devTerpilih
    ? semuaAccs.filter(a => a.device_id === selectedDeviceId)
    : semuaAccs;

  sub.textContent = `${nPerangkat} perangkat • ${semuaAccs.length} akun • update ${fmtTime(data.ts)}`;
  footer.textContent = `MHC SHOP • Dashboard Utama • ${location.origin}`;

  // Daftar perangkat yang terhubung (klik buat lihat akunnya)
  const devicesEl = document.getElementById("devices");
  devicesEl.innerHTML = devs.length
    ? devs.map(d => `
      <div class="device-card ${d.id === selectedDeviceId ? "selected" : ""}"
           data-device-id="${esc(d.id)}" title="Klik buat lihat akun ${esc(d.name)}">
        <div class="device-head">
          <span class="dot ${d.online ? "on" : "off"}"></span>
          <strong>${esc(d.name)}</strong>
          <span class="device-status">${d.online ? "online" : "offline"}</span>
        </div>
        <div class="device-meta">${d.akun} akun • Hari ini <strong>$${(d.harian || 0).toFixed(4)}</strong> • Total $${(d.total || 0).toFixed(4)} • ${d.sukses_harian || 0} sukses hari ini</div>
        <div class="device-meta">${d.online
          ? `lapor ${d.umur_detik ?? 0} dtk lalu`
          : `terakhir lapor ${fmtUmur(d.umur_detik)} lalu (${fmtTime(d.ts)})`}</div>
        <div class="device-hint">${d.id === selectedDeviceId
          ? "&#10003; sedang ditampilkan, klik lagi buat semua perangkat"
          : "klik buat lihat akun-akunnya"}</div>
      </div>`).join("")
    : `<div class="device-card empty-device">Belum ada perangkat terhubung. Di tiap HP ketik: <code>mhc pusat ${location.origin} NamaHP</code> lalu <code>mhc go</code></div>`;
  devicesEl.querySelectorAll("[data-device-id]").forEach(el => {
    el.addEventListener("click", () => pilihPerangkat(el.dataset.deviceId));
  });

  // Bar info filter di atas daftar akun
  document.getElementById("filterBar").innerHTML = devTerpilih
    ? `<span>Menampilkan akun <strong>${esc(devTerpilih.name)}</strong> (${accs.length} akun)</span>
       <button id="btnSemua" type="button">Tampilkan semua perangkat</button>`
    : `<span>Menampilkan <strong>semua perangkat</strong> (${semuaAccs.length} akun). Klik kartu perangkat di atas buat fokus ke satu HP.</span>`;
  const btnSemua = document.getElementById("btnSemua");
  if (btnSemua) btnSemua.addEventListener("click", tampilkanSemua);

  // Pendapatan hari ini (besar) + pendapatan total (di bawahnya),
  // mengikuti filter perangkat.
  const pendapatanHariIni = devTerpilih
    ? (devTerpilih.harian || 0)
    : devs.reduce((s, d) => s + (d.harian || 0), 0);
  const pendapatanTotal = devTerpilih
    ? (devTerpilih.total || 0)
    : devs.reduce((s, d) => s + (d.total || 0), 0);
  const totalSukses = accs.reduce((s, a) =>
    s + (a.sukses_harian ?? ((a.ok?.follow || 0) + (a.ok?.like || 0))), 0);
  document.getElementById("totalLabel").textContent = devTerpilih
    ? `Pendapatan Hari Ini ${devTerpilih.name} (estimasi)`
    : "Pendapatan Hari Ini (estimasi)";
  document.getElementById("totalPendapatan").textContent = "$" + pendapatanHariIni.toFixed(4);
  document.getElementById("totalKeseluruhan").textContent = "$" + pendapatanTotal.toFixed(4);
  document.getElementById("totalSub").textContent = devTerpilih
    ? `${accs.length} akun di ${devTerpilih.name} • ${totalSukses} tugas sukses hari ini`
    : `${nPerangkat} perangkat • ${semuaAccs.length} akun • ${totalSukses} tugas sukses hari ini`;

  if (!accs.length) {
    grid.innerHTML = devTerpilih
      ? `<div class="card empty">Perangkat <strong>${esc(devTerpilih.name)}</strong> belum ada akun yang dilaporkan. Pastikan bot-nya jalan: <code>mhc go</code></div>`
      : `<div class="card empty">Belum ada akun dari perangkat mana pun. Hubungkan perangkat: <code>mhc pusat ${location.origin} NamaHP</code></div>`;
    renderCharts([]);
    return;
  }

  renderCharts(accs);

  grid.innerHTML = accs.map(S => {
    const okTotal = S.sukses_harian
      ?? ((S.ok?.follow || 0) + (S.ok?.like || 0));
    const sisa = S.next_at && S.next_at > Date.now() / 1000
      ? Math.ceil(S.next_at - Date.now() / 1000) : 0;
    const tahapIdx = S.tahap ?? -1;
    const tahapHtml = TAHAP.map((n, i) => {
      const cls = i < tahapIdx ? "done" : i === tahapIdx ? "active" : "";
      const icon = i < tahapIdx ? "✔ " : i === tahapIdx ? "● " : "";
      return `<div class="step ${cls}">${icon}${n}</div>`;
    }).join("");

    const nFollow = S.n_follow || 0;
    const burst = S.burst || 50;
    const pct = Math.min(100, Math.round((nFollow / burst) * 100));

    const err = S.error ? `<div class="err-box"><strong>Error:</strong> ${esc(S.error)}</div>` : "";
    const tarik = S.tarik ? `<div class="row"><span class="k">Tarik</span><span class="v">${S.tarik}</span></div>` : "";
    const jedaHtml = sisa
      ? `<span class="badge-wait">${sisa} dtk${S.alasan ? " • " + S.alasan : ""}</span>`
      : `<span class="badge-ready">siap</span>`;

    return `
      <div class="card ${S.error ? "error" : ""} ${S.device_online === false ? "offline" : ""}">
        <div class="card-head">
          <span><span class="label-title">${esc(S.label || "Akun")}</span>${S.device ? `<span class="device">${esc(S.device)}</span>` : ""}</span>
          <span class="ig">@${esc(S.ig || "-")}</span>
        </div>

        <div class="stepper">${tahapHtml}</div>

        <div class="money">
          <div class="money-box">
            <div class="k">Hari Ini</div>
            <div class="v ok">$${((S.harian_final ?? S.harian ?? S.earned) || 0).toFixed(4)}</div>
            <div class="v-sub">${okTotal} tugas hari ini</div>
          </div>
          <div class="money-box">
            <div class="k">Total</div>
            <div class="v">$${(S.total || 0).toFixed(4)}</div>
          </div>
          <div class="money-box">
            <div class="k">Saldo</div>
            <div class="v">${S.saldo != null ? "$" + S.saldo.toFixed(4) : "-"}</div>
          </div>
        </div>

        <div class="info-list">
          <div class="row"><span class="k">Target</span><span class="v">${S.target || "-"}</span></div>
          <div class="row"><span class="k">Status</span><span class="v">${S.status || "-"}</span></div>
          ${tarik}
          <div class="row"><span class="k">Jeda</span><span class="v">${jedaHtml}</span></div>
          <div class="prog-wrap">
            <div class="row"><span class="k">Follow</span><span class="v">${nFollow} / ${burst}</span></div>
            <div class="bar"><div style="width:${pct}%"></div></div>
          </div>
        </div>

        ${err}

        <table class="antre">
          <thead>
            <tr>
              <th>Network</th>
              <th class="num">Tersedia</th>
              <th class="num">Berhasil</th>
              <th class="num">Gagal</th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <td>Instagram Follow</td>
              <td class="num">${S.antre?.follow ?? "-"}</td>
              <td class="num ok">${S.sukses_follow_harian ?? (S.ok?.follow || 0)}</td>
              <td class="num bad">${S.bad?.follow || 0}</td>
            </tr>
            <tr>
              <td>Instagram Like</td>
              <td class="num">${S.antre?.like ?? "-"}</td>
              <td class="num ok">${S.sukses_like_harian ?? (S.ok?.like || 0)}</td>
              <td class="num bad">${S.bad?.like || 0}</td>
            </tr>
          </tbody>
        </table>

        <div class="stats">
          <div class="stat"><div class="n ok">${okTotal}</div><div class="l">SUKSES HARI INI</div></div>
          <div class="stat"><div class="n">${S.hilang || 0}</div><div class="l">HILANG</div></div>
          <div class="stat"><div class="n bad">${S.ig_err || 0}</div><div class="l">ERROR IG</div></div>
        </div>
      </div>
    `;
  }).join("");
}

async function poll() {
  try {
    const r = await fetch("/api/state", { cache: "no-store" });
    const data = await r.json();
    render(data);
  } catch (e) {
    // Koneksi browser ke web utama putus: jangan tampilkan data
    // lama seolah masih online.
    document.getElementById("sub").textContent =
      "koneksi ke web utama putus, data terakhir mungkin sudah basi";
    document.querySelectorAll(".device-status").forEach(el => {
      el.textContent = "offline";
    });
    document.querySelectorAll(".device-head .dot").forEach(el => {
      el.classList.remove("on");
      el.classList.add("off");
    });
    document.querySelectorAll("#grid .card").forEach(el => {
      el.classList.add("offline");
    });
  }
}

poll();
setInterval(poll, 1500);

let chartHarian;

async function pollHarian() {
  try {
    const r = await fetch("/api/history", { cache: "no-store" });
    const data = await r.json();
    renderHarian(data);
  } catch (e) {
    console.error("history error:", e);
  }
}

function renderHarian(history) {
  lastHistory = history;
  const devTerpilih = lastState && selectedDeviceId
    ? (lastState.devices || []).find(d => d.id === selectedDeviceId)
    : null;
  const sumber = devTerpilih ? (devTerpilih.history || {}) : history;
  document.getElementById("chartHarianTitle").textContent = devTerpilih
    ? `Penghasilan Harian — ${devTerpilih.name}`
    : "Penghasilan Harian";
  const now = new Date();
  const labels = [];
  const values = [];
  for (let i = 6; i >= 0; i--) {
    const d = new Date(now);
    d.setDate(d.getDate() - i);
    // kunci tanggal lokal (samakan dengan history.json dari core.py)
    const key = d.getFullYear() + "-" +
      String(d.getMonth() + 1).padStart(2, "0") + "-" +
      String(d.getDate()).padStart(2, "0");
    const namaHari = d.toLocaleDateString("id-ID", { weekday: "short" });
    labels.push(namaHari);
    values.push((sumber[key] && sumber[key].total) || 0);
  }

  if (!chartHarian) {
    chartHarian = new Chart(document.getElementById("chartHarian"), {
      type: "bar",
      data: {
        labels,
        datasets: [{
          label: "Penghasilan $",
          data: values,
          backgroundColor: "#22c55e",
        }],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: { legend: { display: false } },
        scales: {
          y: {
            beginAtZero: true,
            ticks: { callback: v => "$" + v.toFixed(4), color: "#94a3b8" },
            grid: { color: "rgba(148,163,184,0.1)" },
          },
          x: {
            ticks: { color: "#94a3b8", font: { size: 11 } },
            grid: { display: false },
          },
        },
      },
    });
  } else {
    chartHarian.data.labels = labels;
    chartHarian.data.datasets[0].data = values;
    chartHarian.update();
  }
}

pollHarian();
setInterval(pollHarian, 30000);
</script>
</body>
</html>'''


def load_devices():
    try:
        with open(DEVICES_FILE) as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def save_devices(devices):
    tmp = DEVICES_FILE + ".tmp"
    with open(tmp, "w") as f:
        json.dump(devices, f)
    os.replace(tmp, DEVICES_FILE)


def _num(v):
    try:
        return float(v or 0)
    except Exception:
        return 0.0


def _harian_perangkat(accs, hist, total_now, patokan=None):
    """Pendapatan hari ini satu perangkat (reset tiap tengah malam).

    Urutan sumber, dari yang paling akurat:
    1. field harian per akun dari core baru,
    2. field harian/awal di history hari ini,
    3. selisih total sekarang vs snapshot terakhir sebelum hari ini,
    4. selisih total sekarang vs patokan yang dicatat web utama
       saat laporan pertama perangkat itu di hari ini.
    Patokan nomor 4 bikin perangkat lama (belum update akun4 dan
    belum punya history kemarin) tetap kehitung mulai laporan
    pertamanya, bukan nol terus seharian.
    """
    if accs and all(isinstance(a.get("harian"), (int, float)) for a in accs):
        return sum(_num(a.get("harian")) for a in accs)
    if not isinstance(hist, dict):
        hist = {}
    hari_ini = time.strftime("%Y-%m-%d")
    entry = hist.get(hari_ini) or {}
    if isinstance(entry.get("harian"), (int, float)):
        harian = _num(entry.get("harian"))
        if isinstance(entry.get("awal"), (int, float)):
            harian = max(harian, total_now - _num(entry.get("awal")))
        return max(0.0, harian)
    sebelum = [d for d in hist
               if d < hari_ini and isinstance(hist[d], dict)]
    if sebelum:
        baseline = _num(hist[max(sebelum)].get("total"))
        return max(0.0, total_now - baseline)
    if (isinstance(patokan, dict)
            and patokan.get("tanggal") == hari_ini
            and isinstance(patokan.get("total"), (int, float))):
        return max(0.0, total_now - _num(patokan.get("total")))
    return 0.0


# ---------------------------------------------------------------- ledger harian
# Bot melaporkan hitungan SUKSES per sesi: tiap bot run ulang,
# angkanya mulai dari nol lagi. Panel mencatat sendiri secara
# harian: selisih hitungan antar-laporan dijumlahkan, dan kalau
# hitungan turun (bot run ulang) hitungan sesi baru ditambahkan.
# Ledger reset jam 00:00 (tanggal panel berganti). Penghasilan
# harian dicatat dengan cara yang sama dari kenaikan total akun.

def _ok_per_jenis(a):
    ok = a.get("ok") if isinstance(a.get("ok"), dict) else {}
    return {"follow": int(_num(ok.get("follow"))),
            "like": int(_num(ok.get("like")))}


def _panel_akun_key(a):
    # Label slot stabil; IG bisa berubah dari "-" jadi username
    # asli di tengah hari dan itu tidak boleh jadi akun baru.
    return str(a.get("label") or a.get("ig") or "akun")


def _mulai_hari_ini(a, hari_ini):
    mulai = _num(a.get("mulai"))
    return bool(mulai) and time.strftime(
        "%Y-%m-%d", time.localtime(mulai)) == hari_ini


def _ledger_kosong(hari_ini):
    return {"tanggal": hari_ini, "sukses": {}, "pendapatan": {},
            "terakhir_ok": {}, "terakhir_total": {}}


def _update_ledger(lama, accs, hari_ini, sesi_id=""):
    """Perbarui ledger harian dari satu laporan perangkat.

    Sukses dihitung PER SESI bot (penanda: waktu mulai akun,
    atau sesi_id kiriman). Laporan yang sama dikirim ulang,
    laporan nyasar urutan, atau dua proses bot yang ngirim
    bergantian tidak menambah hitungan dua kali: tiap sesi
    cuma menyumbang selisih dari awal sesinya sendiri.
    Ledger reset jam 00:00; sesi yang lanjut lewat tengah
    malam cuma menyumbang sukses setelah tengah malam.
    """
    if not accs:
        # Laporan kosong (bot baru mulai) tidak boleh menghapus
        # catatan hari ini atau jadi patokan.
        if isinstance(lama, dict) and lama.get("tanggal") == hari_ini:
            return lama
        return _ledger_kosong(hari_ini)
    # Akun yang catatan dasarnya baru dipindahkan laporan ini:
    # sesi yang sedang jalan sudah termasuk dasar itu, jadi
    # laporan pertamanya patokan saja. Sesi berikutnya (run ulang)
    # tidak termasuk dasar dan dihitung dari nol lagi.
    patokan_label = set()
    if not isinstance(lama, dict) or lama.get("tanggal") != hari_ini:
        led = _ledger_kosong(hari_ini)
        led["sesi"] = {}
        led["dasar_sukses"] = {}
    else:
        led = lama
        for field in ("sukses", "pendapatan", "terakhir_ok",
                      "terakhir_total", "sesi", "dasar_sukses"):
            if not isinstance(led.get(field), dict):
                led[field] = {}
        if not led["sesi"] and led["sukses"] and not led["dasar_sukses"]:
            # Migrasi ledger format lama: sukses yang sudah
            # tercatat jadi dasar, tidak dihitung ulang.
            led["dasar_sukses"] = {
                k: dict(v) for k, v in led["sukses"].items()
                if isinstance(v, dict)}
            for a in accs:
                if isinstance(a, dict) and (
                        _panel_akun_key(a) in led["dasar_sukses"]
                        or str(a.get("ig") or "") in led["dasar_sukses"]):
                    patokan_label.add(_panel_akun_key(a))
        # Ledger lama (dan migrasi awal versi sebelumnya) memakai
        # IG sebagai kunci akun, sekarang kuncinya label. Pindahkan
        # catatan berkunci IG ke label akun yang sama, kalau tidak
        # sukses per akun balik nol dan pendapatan kehitung dua kali
        # (entri IG lama + entri label baru sama-sama dijumlah).
        label_dari_ig = {}
        for a in accs:
            if isinstance(a, dict):
                ig = str(a.get("ig") or "")
                label = _panel_akun_key(a)
                if ig and ig != label and ig not in label_dari_ig:
                    label_dari_ig[ig] = label
        ig_lama = {ig for ig in label_dari_ig
                   if ig in led["dasar_sukses"] or ig in led["sukses"]
                   or ig in led["pendapatan"]
                   or ig in led["terakhir_total"]}
        for ig, label in label_dari_ig.items():
            if ig in led["dasar_sukses"] and label not in led["dasar_sukses"]:
                led["dasar_sukses"][label] = led["dasar_sukses"].pop(ig)
                patokan_label.add(label)
            else:
                led["dasar_sukses"].pop(ig, None)
            led["sukses"].pop(ig, None)
            if ig in led["pendapatan"]:
                if label not in led["pendapatan"]:
                    led["pendapatan"][label] = led["pendapatan"][ig]
                # Kalau entri label sudah ada, isinya sudah termasuk
                # pendapatan hari ini; entri IG lama dibuang saja.
                led["pendapatan"].pop(ig, None)
            if ig in led["terakhir_total"]:
                if label not in led["terakhir_total"]:
                    # IG dipakai beberapa akun: total lama itu gabungan
                    # semua akun, bukan total akun ini; pakai total
                    # akun ini sekarang sebagai patokan.
                    sama = [a for a in accs if isinstance(a, dict)
                            and str(a.get("ig") or "") == ig]
                    led["terakhir_total"][label] = (
                        _num(sama[0].get("total")) if len(sama) > 1
                        else led["terakhir_total"][ig])
                led["terakhir_total"].pop(ig, None)
            if ig in led["terakhir_ok"]:
                if label not in led["terakhir_ok"]:
                    led["terakhir_ok"][label] = led["terakhir_ok"][ig]
                led["terakhir_ok"].pop(ig, None)
        # IG sama dipakai beberapa akun (mis. semua "-"): catatan
        # lama yang tercampur jadi milik akun pertama; akun lain
        # mulai dari patokan totalnya sekarang supaya pendapatan
        # hari ini tidak kehitung dua kali.
        for a in accs:
            if not isinstance(a, dict):
                continue
            ig = str(a.get("ig") or "")
            label = _panel_akun_key(a)
            if ig in ig_lama and label_dari_ig.get(ig) not in (None, label):
                led["terakhir_total"].setdefault(label, _num(a.get("total")))
                led["pendapatan"].setdefault(label, 0.0)
                led["dasar_sukses"].setdefault(
                    label, {"follow": 0, "like": 0})
                patokan_label.add(label)
    now = time.time()
    for a in accs:
        if not isinstance(a, dict):
            continue
        key = _panel_akun_key(a)
        ok = _ok_per_jenis(a)
        mulai = _num(a.get("mulai"))
        sesi_key = ("mulai:%d" % int(mulai)) if mulai else \
            ("sesi:%s" % sesi_id if sesi_id else "tanpa-sesi")
        sesi_akun = led["sesi"].setdefault(key, {})
        sesi = sesi_akun.get(sesi_key)
        if not isinstance(sesi, dict):
            # Pertama kali sesi ini terlihat panel. Sesi yang mulai
            # hari ini suksesnya milik hari ini semua, walau laporan
            # pertamanya baru sampai panel berjam-jam kemudian (panel
            # baru dipasang / bot run ulang lalu panel sempat mati),
            # kecuali suksesnya sudah termasuk catatan dasar migrasi
            # ledger lama. Sesi dari kemarin jadikan patokan saja.
            segar = _mulai_hari_ini(a, hari_ini)
            sudah_ada_dasar = key in patokan_label
            if segar and not sudah_ada_dasar:
                awal = {"follow": 0, "like": 0}
            elif sudah_ada_dasar and isinstance(
                    led["terakhir_ok"].get(key), dict):
                # Sukses yang bertambah sejak laporan terakhir
                # ledger lama tetap kehitung, bukan ikut patokan.
                prev_ok = led["terakhir_ok"][key]
                awal = {jenis: min(ok[jenis],
                                   int(_num(prev_ok.get(jenis))))
                        for jenis in ("follow", "like")}
            else:
                awal = dict(ok)
            sesi = {"awal": awal, "terakhir": dict(ok), "ts": now}
            sesi_akun[sesi_key] = sesi
            # simpan maksimal 20 sesi terakhir per akun
            if len(sesi_akun) > 20:
                for k_lama in sorted(
                        sesi_akun,
                        key=lambda k: _num(sesi_akun[k].get("ts")))[:-20]:
                    sesi_akun.pop(k_lama, None)
        else:
            for jenis in ("follow", "like"):
                if ok[jenis] > int(_num(sesi["terakhir"].get(jenis))):
                    sesi["terakhir"][jenis] = ok[jenis]
            sesi["ts"] = now
        # sukses hari ini = dasar migrasi + sumbangan semua sesi
        dasar = led["dasar_sukses"].get(key) or {}
        led["sukses"][key] = {
            jenis: int(_num(dasar.get(jenis))) + sum(
                max(0, int(_num(s["terakhir"].get(jenis)))
                    - int(_num(s["awal"].get(jenis))))
                for s in sesi_akun.values() if isinstance(s, dict))
            for jenis in ("follow", "like")}
        led["terakhir_ok"][key] = dict(ok)
        # Penghasilan: total akun kumulatif, pakai nilai terbesar
        # yang pernah terlihat hari ini sebagai patokan, jadi
        # laporan basi dari proses lama tidak mengulang selisih.
        total = _num(a.get("total"))
        prev_total = led["terakhir_total"].get(key)
        if prev_total is None:
            delta_uang = (max(_num(a.get("earned")), _num(a.get("harian")))
                          if _mulai_hari_ini(a, hari_ini) else 0.0)
            led["terakhir_total"][key] = total
        else:
            delta_uang = max(0.0, total - _num(prev_total))
            led["terakhir_total"][key] = max(_num(prev_total), total)
        led["pendapatan"][key] = _num(led["pendapatan"].get(key)) + delta_uang
    return led


def _ledger_hari_ini(rep):
    """Ledger perangkat kalau tanggalnya hari ini, selain itu kosong."""
    hari_ini = time.strftime("%Y-%m-%d")
    led = (rep or {}).get("ledger_harian")
    if isinstance(led, dict) and led.get("tanggal") == hari_ini:
        return led
    return _ledger_kosong(hari_ini)


def _arsip_harian(rep):
    """Catatan hari-hari sebelumnya milik panel sendiri.

    Ledger hari yang sudah lewat diarsipkan ke sini, jadi bar
    kemarin di chart tetap ada walau history bot tidak lengkap.
    """
    arsip = (rep or {}).get("arsip_harian")
    return arsip if isinstance(arsip, dict) else {}


def _arsipkan_ledger(arsip, ledger, hari_ini):
    """Pindahkan ledger hari yang sudah lewat ke arsip."""
    arsip = dict(arsip or {})
    if not isinstance(ledger, dict):
        return arsip
    tanggal = str(ledger.get("tanggal") or "")
    if not tanggal or tanggal >= hari_ini:
        return arsip
    total = sum(_num(v) for v in (ledger.get("pendapatan") or {}).values())
    sukses = sum(int(_num(v.get("follow"))) + int(_num(v.get("like")))
                 for v in (ledger.get("sukses") or {}).values()
                 if isinstance(v, dict))
    lama = arsip.get(tanggal) if isinstance(arsip.get(tanggal), dict) else {}
    arsip[tanggal] = {
        "total": max(_num(lama.get("total")), total),
        "sukses": max(int(_num(lama.get("sukses"))), sukses),
    }
    # simpan 60 hari terakhir saja
    for t in sorted(arsip)[:-60]:
        arsip.pop(t, None)
    return arsip


def _harian_final_perangkat(rep, accs, total_now):
    """SATU-SATUNYA hitungan penghasilan hari ini satu perangkat.

    Dipakai angka besar di atas, kartu perangkat, dan bar hari
    ini di chart bawah, jadi tiga-tiganya selalu sama. Sumber
    lama (harian per akun/history/patokan) dibandingkan dengan
    ledger panel, diambil yang terbesar supaya penghasilan yang
    terjadi saat panel mati tetap kehitung dari history bot.
    """
    # Laporan terakhir bukan hari ini (perangkat offline lewat
    # tengah malam): hari ini mulai dari nol, bukan angka kemarin.
    ts = _num((rep or {}).get("ts"))
    if ts and time.strftime("%Y-%m-%d", time.localtime(ts)) != \
            time.strftime("%Y-%m-%d"):
        return 0.0
    lama = _harian_perangkat(accs, (rep or {}).get("history") or {},
                             total_now, (rep or {}).get("patokan_harian"))
    led = _ledger_hari_ini(rep)
    dari_ledger = sum(_num(v) for v in (led.get("pendapatan") or {}).values())
    return max(lama, dari_ledger)


def _delta_harian(hist):
    """Ubah history snapshot total kumulatif jadi pendapatan per hari."""
    hasil = {}
    if not isinstance(hist, dict):
        return hasil
    prev = None
    for hari in sorted(hist):
        val = hist[hari] if isinstance(hist[hari], dict) else {}
        if isinstance(val.get("harian"), (int, float)):
            harian = _num(val.get("harian"))
        elif prev is not None:
            harian = max(0.0, _num(val.get("total")) - prev)
        else:
            harian = 0.0
        hasil[hari] = {
            "total": harian,
            "akun": int(_num(val.get("akun"))),
            "ts": _num(val.get("ts")),
        }
        if val.get("total") is not None:
            prev = _num(val.get("total"))
    return hasil


def aggregated_state():
    """Gabungkan akun dari semua perangkat yang pernah melapor."""
    now = time.time()
    accounts = []
    devices = []
    ts_max = 0.0
    with _LOCK:
        reports = load_devices()
    for dev_id, rep in sorted(
            reports.items(),
            key=lambda kv: str((kv[1] or {}).get("device_name") or "")):
        rep = rep or {}
        name = rep.get("device_name") or "Perangkat"
        state = rep.get("state") or {}
        accs = state.get("accounts") or []
        ts = _num(rep.get("ts"))
        online = bool(ts) and (now - ts) <= ONLINE_DETIK
        total_now = sum(_num(a.get("total")) for a in accs)
        harian_final = _harian_final_perangkat(rep, accs, total_now)
        led = _ledger_hari_ini(rep)
        sukses_led = led.get("sukses") or {}
        pendapatan_led = led.get("pendapatan") or {}
        for acc in accs:
            a = dict(acc)
            a["device"] = name
            a["device_id"] = dev_id
            a["device_online"] = online
            key = _panel_akun_key(a)
            sk = sukses_led.get(key) if isinstance(
                sukses_led.get(key), dict) else {}
            a["sukses_follow_harian"] = int(_num(sk.get("follow")))
            a["sukses_like_harian"] = int(_num(sk.get("like")))
            a["sukses_harian"] = (a["sukses_follow_harian"]
                                  + a["sukses_like_harian"])
            a["harian_final"] = max(_num(pendapatan_led.get(key)),
                                    _num(a.get("harian")))
            accounts.append(a)
        ts_max = max(ts_max, ts)
        # History buat chart: hari-hari lalu dari delta snapshot,
        # bar HARI INI dipaksa sama dengan angka besar di atas.
        hist_chart = _delta_harian(rep.get("history") or {})
        hari_ini = time.strftime("%Y-%m-%d")
        for tanggal, val in _arsip_harian(rep).items():
            if tanggal >= hari_ini or not isinstance(val, dict):
                continue
            entri_lama = hist_chart.setdefault(
                tanggal, {"total": 0.0, "akun": len(accs), "ts": ts})
            entri_lama["total"] = max(_num(entri_lama.get("total")),
                                      _num(val.get("total")))
        entri = hist_chart.setdefault(
            hari_ini, {"total": 0.0, "akun": len(accs), "ts": ts})
        entri["total"] = harian_final
        devices.append({
            "id": dev_id,
            "name": name,
            "ts": rep.get("ts"),
            "akun": len(accs),
            "total": total_now,
            "harian": harian_final,
            "sukses_harian": sum(
                int(_num(v.get("follow"))) + int(_num(v.get("like")))
                for v in sukses_led.values() if isinstance(v, dict)),
            "online": online,
            "umur_detik": int(now - ts) if ts else None,
            "history": hist_chart,
        })
    return {
        "ts": ts_max or now,
        "accounts": accounts,
        "devices": devices,
        "total_perangkat": len(devices),
        "perangkat_online": sum(1 for d in devices if d["online"]),
        "harian": sum(d["harian"] for d in devices),
        "sukses_harian": sum(d["sukses_harian"] for d in devices),
        "total": sum(d["total"] for d in devices),
    }


def merged_history():
    """Pendapatan per hari gabungan semua perangkat.

    Nilai "total" di tiap tanggal adalah pendapatan HARI ITU
    (bukan total kumulatif), siap dipakai chart harian.
    """
    merged = {}
    with _LOCK:
        reports = load_devices()
    hari_ini = time.strftime("%Y-%m-%d")
    harian_hari_ini = 0.0
    akun_hari_ini = 0
    for rep in reports.values():
        rep = rep or {}
        for hari, val in _delta_harian(rep.get("history") or {}).items():
            if hari == hari_ini:
                continue  # hari ini dihitung di bawah, satu sumber
            cur = merged.setdefault(hari, {"total": 0.0, "akun": 0, "ts": 0})
            cur["total"] += val["total"]
            cur["akun"] += val["akun"]
            cur["ts"] = max(cur["ts"], val["ts"])
        for tanggal, val in _arsip_harian(rep).items():
            if tanggal >= hari_ini or not isinstance(val, dict):
                continue
            cur = merged.setdefault(tanggal,
                                    {"total": 0.0, "akun": 0, "ts": 0})
            # arsip panel vs delta history bot: ambil yang terbesar
            # per perangkat, tapi jangan dobel dengan yang sudah masuk
            cur.setdefault("_arsip", 0.0)
            cur["_arsip"] += _num(val.get("total"))
        accs = ((rep.get("state") or {}).get("accounts")) or []
        total_now = sum(_num(a.get("total")) for a in accs)
        harian_hari_ini += _harian_final_perangkat(rep, accs, total_now)
        akun_hari_ini += len(accs)
    for val in merged.values():
        arsip_total = val.pop("_arsip", 0.0)
        if arsip_total > val["total"]:
            val["total"] = arsip_total
    merged[hari_ini] = {"total": harian_hari_ini,
                        "akun": akun_hari_ini, "ts": time.time()}
    return merged


class Handler(http.server.BaseHTTPRequestHandler):
    def _send(self, code, body, ctype):
        if isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _json(self, obj, code=200):
        self._send(code, json.dumps(obj), "application/json")

    def do_GET(self):
        path = self.path.split("?")[0]
        if path in ("/", "/index.html"):
            self._send(200, HTML, "text/html; charset=utf-8")
        elif path == "/api/state":
            self._json(aggregated_state())
        elif path == "/api/history":
            self._json(merged_history())
        elif path == "/api/devices":
            self._json({"devices": aggregated_state()["devices"]})
        else:
            self.send_error(404)

    def do_POST(self):
        path = self.path.split("?")[0]
        if path != "/api/report":
            self.send_error(404)
            return
        if TOKEN and self.headers.get("X-MHC-Token", "") != TOKEN:
            self._json({"ok": False, "error": "token salah"}, 401)
            return
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except Exception:
            length = 0
        if length <= 0 or length > 2000000:
            self._json({"ok": False, "error": "ukuran tidak valid"}, 400)
            return
        try:
            payload = json.loads(self.rfile.read(length).decode("utf-8"))
        except Exception:
            self._json({"ok": False, "error": "JSON tidak valid"}, 400)
            return
        dev_id = str(payload.get("device_id") or "").strip()
        if not dev_id:
            self._json({"ok": False, "error": "device_id kosong"}, 400)
            return
        report = {
            "device_name": str(payload.get("device_name") or "Perangkat")[:60],
            "ts": time.time(),
            "state": payload.get("state") or {"accounts": []},
            "history": payload.get("history") or {},
        }
        with _LOCK:
            devices = load_devices()
            # Kiriman dobel / nyasar urutan dari sesi bot yang
            # sama ditolak, datanya sudah tercatat.
            sesi_id = str(payload.get("sesi_id") or "")
            seq = payload.get("seq")
            lama_rep0 = devices.get(dev_id) or {}
            seq_terakhir = lama_rep0.get("seq_terakhir") or {}
            if sesi_id and isinstance(seq, (int, float)):
                if int(seq) <= int(_num(seq_terakhir.get(sesi_id))):
                    self._json({"ok": True, "duplikat": True})
                    return
                seq_terakhir = dict(seq_terakhir)
                seq_terakhir[sesi_id] = int(seq)
                if len(seq_terakhir) > 20:
                    seq_terakhir = {sesi_id: int(seq)}
            report["seq_terakhir"] = seq_terakhir
            # Patokan awal hari: total saat laporan pertama hari ini.
            # Dipakai kalau perangkat belum punya data harian/kemarin.
            hari_ini = time.strftime("%Y-%m-%d")
            patokan = (devices.get(dev_id) or {}).get("patokan_harian")
            if not (isinstance(patokan, dict)
                    and patokan.get("tanggal") == hari_ini):
                accs = (report["state"] or {}).get("accounts") or []
                patokan = {
                    "tanggal": hari_ini,
                    "total": sum(_num(a.get("total")) for a in accs
                                 if isinstance(a, dict)),
                }
            report["patokan_harian"] = patokan
            # Ledger harian panel: sukses + penghasilan hari ini,
            # reset jam 00:00, tidak hilang saat bot run ulang.
            accs_lapor = (report["state"] or {}).get("accounts") or []
            lama_rep = devices.get(dev_id) or {}
            # Hari kemarin dicatat ke arsip sebelum ledger reset,
            # jadi bar kemarin di chart tidak hilang.
            report["arsip_harian"] = _arsipkan_ledger(
                _arsip_harian(lama_rep), lama_rep.get("ledger_harian"),
                hari_ini)
            report["ledger_harian"] = _update_ledger(
                lama_rep.get("ledger_harian"), accs_lapor, hari_ini,
                sesi_id=sesi_id)
            devices[dev_id] = report
            save_devices(devices)
        self._json({"ok": True, "device": report["device_name"]})

    def log_message(self, fmt, *args):
        pass


def lan_ip():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return None


def main():
    global TOKEN
    try:
        sys.stdout.reconfigure(line_buffering=True)
    except Exception:
        pass
    ap = argparse.ArgumentParser(description="Web utama MHC (gabungan perangkat)")
    ap.add_argument("port", nargs="?", type=int, default=8090)
    ap.add_argument("--host", default="0.0.0.0")
    ap.add_argument("--token", default="")
    args = ap.parse_args()
    if args.token:
        TOKEN = args.token

    socketserver.ThreadingTCPServer.allow_reuse_address = True
    with socketserver.ThreadingTCPServer((args.host, args.port), Handler) as httpd:
        print("=" * 54)
        print("  WEB UTAMA - Dashboard gabungan semua perangkat")
        print("=" * 54)
        print(f"  Buka dashboard : http://localhost:{args.port}")
        ip = lan_ip()
        if ip:
            print(f"  Dari jaringan  : http://{ip}:{args.port}")
            print("")
            print("  Di tiap perangkat bot, sekali saja:")
            print(f"    mhc pusat http://{ip}:{args.port} NamaHP")
            print("    mhc pusat tes")
            print("    mhc go")
        if TOKEN:
            print("")
            print("  Token aktif. Di tiap perangkat: mhc pusat token")
        else:
            print("")
            print("  Tanpa token (siapa pun di jaringan bisa mengirim data).")
            print("  Kunci dengan: python3 web-utama.py --token TOKENKAMU")
        print("")
        print("  Ctrl+C untuk berhenti")
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\nberhenti.")


if __name__ == "__main__":
    main()
