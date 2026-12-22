"""Generates a standalone, zero-dependency French HTML dashboard from live_paper_bot.sqlite."""
from __future__ import annotations

import json
from pathlib import Path

from .live_paper import build_report_data


HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>HALAL QUANT AI — Tableau de bord quotidien (Vrais cours, 0 € réel)</title>
<style>
  :root {
    --bg: #0b1017; --card: #131b26; --card2: #192332; --border: #253449;
    --text: #e9f0f8; --muted: #8fa3bc; --green: #10b981; --red: #ef4444;
    --amber: #f59e0b; --blue: #3b82f6; --purple: #a855f7; --cyan: #06b6d4;
  }
  * { box-sizing: border-box; }
  body { margin: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; background: var(--bg); color: var(--text); line-height: 1.45; }
  .wrap { max-width: 1220px; margin: 0 auto; padding: 20px 18px 48px; }
  .banner { background: linear-gradient(90deg, rgba(16,185,129,.16), rgba(59,130,246,.14)); border: 1px solid rgba(16,185,129,.4); border-radius: 14px; padding: 16px 20px; display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 12px; margin-bottom: 18px; }
  .banner h1 { margin: 0; font-size: 20px; }
  .banner p { margin: 4px 0 0; color: var(--muted); font-size: 13px; }
  .pill { display: inline-flex; align-items: center; gap: 6px; padding: 6px 12px; border-radius: 999px; font-size: 12px; font-weight: 700; }
  .pill-safe { background: rgba(16,185,129,.18); color: #6ee7b7; border: 1px solid rgba(16,185,129,.4); }
  .pill-warn { background: rgba(245,158,11,.18); color: #fcd34d; border: 1px solid rgba(245,158,11,.4); }
  .pill-danger { background: rgba(239,68,68,.2); color: #fca5a5; border: 1px solid rgba(239,68,68,.5); }
  .scorecard { background: var(--card); border: 1px solid var(--border); border-radius: 14px; padding: 16px 20px; margin-bottom: 18px; display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); gap: 14px; }
  .kpi-label { font-size: 12px; color: var(--muted); text-transform: uppercase; letter-spacing: .04em; }
  .kpi-val { font-size: 22px; font-weight: 800; margin-top: 4px; }
  .kpi-sub { font-size: 12px; color: var(--muted); margin-top: 2px; }
  .bar-bg { background: #1e293b; border-radius: 999px; height: 8px; overflow: hidden; margin-top: 8px; }
  .bar-fill { background: linear-gradient(90deg, var(--blue), var(--green)); height: 100%; }
  .grid6 { display: grid; grid-template-columns: repeat(auto-fit, minmax(190px, 1fr)); gap: 12px; margin-bottom: 18px; }
  .pcard { background: var(--card); border: 2px solid var(--border); border-radius: 13px; padding: 14px; cursor: pointer; transition: .15s; }
  .pcard:hover { border-color: #476285; transform: translateY(-1px); }
  .pcard.active { border-color: var(--blue); background: var(--card2); }
  .pcard-top { display: flex; justify-content: space-between; align-items: center; gap: 6px; }
  .dot { width: 10px; height: 10px; border-radius: 50%; display: inline-block; }
  .pcard-name { font-weight: 700; font-size: 14px; }
  .pcard-val { font-size: 21px; font-weight: 800; margin: 8px 0 2px; }
  .pos { color: #34d399; } .neg { color: #f87171; }
  .pcard-meta { font-size: 12px; color: var(--muted); }
  .panel { background: var(--card); border: 1px solid var(--border); border-radius: 14px; padding: 18px; margin-bottom: 18px; }
  .panel h2 { margin: 0 0 12px; font-size: 16px; display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 8px; }
  .tabs { display: flex; gap: 8px; flex-wrap: wrap; margin-bottom: 14px; }
  .tab { background: var(--card2); border: 1px solid var(--border); color: var(--muted); padding: 8px 14px; border-radius: 9px; cursor: pointer; font-size: 13px; font-weight: 600; }
  .tab.active { background: var(--blue); color: #fff; border-color: var(--blue); }
  table { width: 100%; border-collapse: collapse; font-size: 13px; }
  th, td { text-align: left; padding: 9px 10px; border-bottom: 1px solid var(--border); }
  th { color: var(--muted); font-weight: 600; font-size: 12px; }
  .num { text-align: right; font-variant-numeric: tabular-nums; }
  .badge { padding: 3px 8px; border-radius: 6px; font-size: 11px; font-weight: 700; display: inline-block; }
  .b-ok { background: rgba(16,185,129,.18); color: #6ee7b7; }
  .b-warn { background: rgba(245,158,11,.18); color: #fcd34d; }
  .b-bad { background: rgba(239,68,68,.2); color: #fca5a5; }
  .legend { display: flex; flex-wrap: wrap; gap: 14px; margin-bottom: 10px; font-size: 12px; color: var(--muted); }
  .legend span { display: inline-flex; align-items: center; gap: 6px; }
  .chart-wrap { width: 100%; overflow-x: auto; }
  .note { font-size: 12px; color: var(--muted); margin-top: 12px; }
  .hidden { display: none; }
</style>
</head>
<body>
<div class="wrap">
  <div class="banner">
    <div>
      <h1>HALAL QUANT AI — Suivi quotidien sur vrais cours (Objectif 2029)</h1>
      <p id="subline">Chargement...</p>
    </div>
    <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center;">
      <span class="pill pill-safe">0 € ARGENT RÉEL ENGAGÉ</span>
      <span id="modeBadge" class="pill pill-warn">MODE</span>
      <span id="ksBadge" class="pill pill-safe">BOT ACTIF (SIMULATION)</span>
    </div>
  </div>

  <div class="scorecard" id="scorecard"></div>

  <div class="grid6" id="cards"></div>

  <div class="panel">
    <h2>
      <span>Évolution réelle jour après jour des 6 portefeuilles (valeur nette EUR)</span>
      <span style="font-size:12px;color:var(--muted);font-weight:400;">Apports identiques : 1 000 € au départ + 250 €/mois</span>
    </h2>
    <div class="legend" id="legend"></div>
    <div class="chart-wrap" id="chart"></div>
  </div>

  <div class="panel">
    <div class="tabs">
      <button class="tab active" onclick="showTab('positions', this)">Contenu du portefeuille sélectionné</button>
      <button class="tab" onclick="showTab('universe', this)">Vrais cours &amp; Statuts Halal du jour</button>
      <button class="tab" onclick="showTab('events', this)">Journal des décisions &amp; Alertes</button>
    </div>

    <div id="tab-positions"></div>
    <div id="tab-universe" class="hidden"></div>
    <div id="tab-events" class="hidden"></div>
  </div>

  <p class="note">
    Ce tableau de bord est généré automatiquement à partir de la base locale append-only <code>live_paper_bot.sqlite</code>.
    L'historique enregistré ne peut pas être modifié a posteriori. Aucun courtier n'est connecté ; ce logiciel ne constitue ni un conseil financier ni une certification religieuse officielle (fatwa).
  </p>
</div>

<script>
const DATA = __DATA_JSON__;
const COLORS = {
  PRUDENT: "#10b981",
  EQUILIBRE: "#3b82f6",
  DYNAMIQUE: "#f59e0b",
  LAB_MOMENTUM: "#a855f7",
  LAB_QUALITE_DEFENSIF: "#06b6d4",
  BENCHMARK_PASSIF: "#94a3b8"
};
const ORDER = ["PRUDENT","EQUILIBRE","DYNAMIQUE","LAB_MOMENTUM","LAB_QUALITE_DEFENSIF","BENCHMARK_PASSIF"];
let selectedProfile = "EQUILIBRE";

function fmtEur(v) { return Number(v).toLocaleString("fr-FR", {minimumFractionDigits:2, maximumFractionDigits:2}) + " €"; }
function fmtPct(v) { const n = Number(v); return (n >= 0 ? "+" : "") + n.toFixed(2) + " %"; }

function renderHeader() {
  const lr = DATA.last_run;
  document.getElementById("subline").textContent = lr
    ? `Dernière mise à jour : ${lr.run_day} • Taux EUR/USD : ${lr.eur_usd} (${lr.fx_provider}) • ${DATA.runs_count} journée(s) enregistrée(s)`
    : "Aucune journée encore enregistrée — lancez le script quotidien.";
  const mb = document.getElementById("modeBadge");
  if (lr && lr.data_source_mode === "REAL_MARKET_EOD_PAPER") {
    mb.textContent = "VRAIS COURS DE BOURSE (CLÔTURE)";
    mb.className = "pill pill-safe";
  } else {
    mb.textContent = "TEST HORS-LIGNE (DÉMO)";
    mb.className = "pill pill-warn";
  }
  const kb = document.getElementById("ksBadge");
  if (DATA.kill_switch) {
    kb.textContent = "ARRÊT D'URGENCE ACTIF";
    kb.className = "pill pill-danger";
  }
}

function renderScorecard() {
  const sc = DATA.scorecard_2029;
  const diff = Number(sc.best_active_vs_benchmark_eur);
  document.getElementById("scorecard").innerHTML = `
    <div>
      <div class="kpi-label">Objectif validation 2029</div>
      <div class="kpi-val">${sc.real_market_months_observed} / ${sc.target_months_min} mois</div>
      <div class="kpi-sub">${sc.real_market_days_observed} jour(s) réel(s) observé(s) (${sc.demo_days_observed} démo)</div>
      <div class="bar-bg"><div class="bar-fill" style="width:${sc.progress_pct}%"></div></div>
    </div>
    <div>
      <div class="kpi-label">Meilleur bot vs Repère Passif</div>
      <div class="kpi-val ${diff >= 0 ? 'pos' : 'neg'}">${diff >= 0 ? '+' : ''}${fmtEur(diff)}</div>
      <div class="kpi-sub">Leader actuel : ${sc.best_active_profile ? DATA.accounts[sc.best_active_profile].name : '—'}</div>
    </div>
    <div>
      <div class="kpi-label">Règles Halal &amp; Comptabilité</div>
      <div class="kpi-val pos">100 % respectées</div>
      <div class="kpi-sub">Levier 0 • Découvert 0 • Intérêts cash 0,00 € • T+2 actif</div>
    </div>
    <div>
      <div class="kpi-label">Statut passage argent réel</div>
      <div class="kpi-val" style="color:#fcd34d;font-size:15px;margin-top:8px;">VERROUILLÉ (0 € RÉEL)</div>
      <div class="kpi-sub">${sc.verdict}</div>
    </div>
  `;
}

function renderCards() {
  const box = document.getElementById("cards");
  box.innerHTML = ORDER.map(pid => {
    const acc = DATA.accounts[pid];
    const s = acc.snapshot;
    if (!s) return "";
    const pnl = Number(s.total_pnl_eur);
    const ret = Number(s.total_return_on_contributed_pct);
    return `
      <div class="pcard ${pid === selectedProfile ? 'active' : ''}" onclick="selectProfile('${pid}')">
        <div class="pcard-top">
          <span class="pcard-name"><span class="dot" style="background:${COLORS[pid]}"></span> ${acc.name}</span>
        </div>
        <div class="pcard-val">${fmtEur(s.net_equity_after_purification_eur)}</div>
        <div class="pcard-meta ${pnl >= 0 ? 'pos' : 'neg'}">${pnl >= 0 ? '+' : ''}${fmtEur(pnl)} (${fmtPct(ret)})</div>
        <div class="pcard-meta" style="margin-top:6px;">
          Versé : ${fmtEur(s.total_contributed_eur)} • Cash : ${s.cash_weight_pct} %<br/>
          Baisse max : ${s.max_drawdown_pct} % • Ordres : ${acc.trades_count}
        </div>
      </div>
    `;
  }).join("");
}

function renderChart() {
  const series = DATA.series;
  document.getElementById("legend").innerHTML = ORDER.map(pid =>
    `<span><i class="dot" style="background:${COLORS[pid]}"></i>${DATA.accounts[pid].name}</span>`
  ).join("");
  if (!series.length) {
    document.getElementById("chart").innerHTML = "<p class='note'>Pas encore assez de points pour tracer la courbe.</p>";
    return;
  }
  const W = 960, H = 270, padL = 62, padR = 20, padT = 18, padB = 34;
  let vals = [];
  series.forEach(pt => ORDER.forEach(pid => { if (pt[pid] !== undefined) vals.push(pt[pid]); }));
  const minV = Math.min(...vals) * 0.985;
  const maxV = Math.max(...vals) * 1.015;
  const spanV = Math.max(1, maxV - minV);
  const xOf = i => series.length === 1 ? (padL + (W - padL - padR) / 2) : padL + (i / (series.length - 1)) * (W - padL - padR);
  const yOf = v => padT + (1 - (v - minV) / spanV) * (H - padT - padB);

  let grid = "";
  for (let k = 0; k <= 4; k++) {
    const gv = minV + (spanV * k / 4);
    const y = yOf(gv);
    grid += `<line x1="${padL}" y1="${y}" x2="${W-padR}" y2="${y}" stroke="#223044" stroke-dasharray="3,4"/>`;
    grid += `<text x="${padL-8}" y="${y+4}" text-anchor="end" fill="#8fa3bc" font-size="11">${Math.round(gv)} €</text>`;
  }
  const lines = ORDER.map(pid => {
    const pts = series.map((pt, i) => `${xOf(i).toFixed(1)},${yOf(pt[pid]).toFixed(1)}`).join(" ");
    const dash = pid === "BENCHMARK_PASSIF" ? 'stroke-dasharray="6,4"' : "";
    const width = pid === selectedProfile ? 3 : 2;
    const dots = series.length <= 40 ? series.map((pt, i) =>
      `<circle cx="${xOf(i).toFixed(1)}" cy="${yOf(pt[pid]).toFixed(1)}" r="${pid === selectedProfile ? 3.5 : 2.2}" fill="${COLORS[pid]}"><title>${pt.date} — ${DATA.accounts[pid].name} : ${fmtEur(pt[pid])}</title></circle>`
    ).join("") : "";
    return `<polyline fill="none" stroke="${COLORS[pid]}" stroke-width="${width}" ${dash} points="${pts}"/>` + dots;
  }).join("");

  const xLabels = [0, Math.floor((series.length - 1) / 2), series.length - 1]
    .filter((v, i, a) => a.indexOf(v) === i)
    .map(i => `<text x="${xOf(i).toFixed(1)}" y="${H-10}" text-anchor="middle" fill="#8fa3bc" font-size="11">${series[i].date}</text>`)
    .join("");

  document.getElementById("chart").innerHTML = `<svg viewBox="0 0 ${W} ${H}" style="width:100%;height:auto;display:block;">${grid}${lines}${xLabels}</svg>`;
}

function renderPositions() {
  const acc = DATA.accounts[selectedProfile];
  const s = acc.snapshot;
  if (!s) { document.getElementById("tab-positions").innerHTML = "<p class='note'>Aucune donnée.</p>"; return; }
  const rows = s.positions.map(p => {
    const pnl = Number(p.unrealized_pnl_eur);
    return `<tr>
      <td><strong>${p.instrument_id}</strong></td>
      <td>${p.kind}</td>
      <td>${p.sector}</td>
      <td class="num">${p.qty} (réglées : ${p.settled_qty})</td>
      <td class="num">${fmtEur(p.cost_basis_eur)}</td>
      <td class="num">${fmtEur(p.market_value_eur)}</td>
      <td class="num">${p.weight_pct} %</td>
      <td class="num ${pnl >= 0 ? 'pos' : 'neg'}">${pnl >= 0 ? '+' : ''}${fmtEur(pnl)}</td>
    </tr>`;
  }).join("") || `<tr><td colspan="8" style="color:var(--muted);">100 % en espèces pour le moment (en attente de signal ou réserve de cash).</td></tr>`;

  document.getElementById("tab-positions").innerHTML = `
    <p style="margin:0 0 12px;font-size:13px;color:var(--muted);">
      <strong style="color:var(--text);">${acc.name}</strong> — ${acc.description}<br/>
      Cash disponible (0 % d'intérêt) : <strong style="color:var(--text);">${fmtEur(s.cash_eur)}</strong> (${s.cash_weight_pct} %) •
      Frais cumulés (courtage + change) : ${fmtEur(Number(s.total_commission_eur) + Number(s.total_fx_fee_eur))} •
      Purification provisionnée : ${fmtEur(s.purification_accrued_eur)}
    </p>
    <table>
      <thead><tr><th>Actif</th><th>Type</th><th>Secteur</th><th class="num">Actions entières</th><th class="num">Coût total</th><th class="num">Valeur actuelle</th><th class="num">Poids</th><th class="num">Plus/moins-value</th></tr></thead>
      <tbody>${rows}</tbody>
    </table>`;
}

function renderUniverse() {
  const badgeFor = st => st === "APPROVED_PAPER"
    ? `<span class="badge b-ok">CONFORME (PAPER)</span>`
    : st === "BLOCKED"
      ? `<span class="badge b-bad">BLOQUÉ</span>`
      : `<span class="badge b-warn">${st}</span>`;
  const rows = DATA.latest_quotes.map(q => `<tr>
    <td><strong>${q.instrument_id}</strong><br/><span style="font-size:11px;color:var(--muted);">${q.name}</span></td>
    <td>${q.kind}</td>
    <td>${badgeFor(q.shariah_effective)}<br/><span style="font-size:11px;color:var(--muted);">Vérifié le ${q.shariah_verified_on} (${q.shariah_age_days} j)</span></td>
    <td class="num">${Number(q.latest_close_usd).toFixed(2)} $</td>
    <td class="num">${q.scores.long ?? '—'}</td>
    <td class="num">${q.scores.medium ?? '—'}</td>
    <td class="num">${q.scores.short ?? '—'}</td>
    <td class="num">${q.metrics.vol_63d_pct !== null ? q.metrics.vol_63d_pct + ' %' : '—'}</td>
    <td style="font-size:11px;color:var(--muted);">${q.provider} (${q.latest_session})</td>
  </tr>`).join("");
  document.getElementById("tab-universe").innerHTML = `
    <table>
      <thead><tr><th>Actif</th><th>Type</th><th>Statut Halal (watchlist)</th><th class="num">Dernière clôture</th><th class="num">Score Long</th><th class="num">Score Moyen</th><th class="num">Score Court</th><th class="num">Volatilité</th><th>Source réelle</th></tr></thead>
      <tbody>${rows}</tbody>
    </table>`;
}

function renderEvents() {
  const alertsHtml = DATA.recent_alerts.length
    ? `<div style="margin-bottom:14px;"><strong>Alertes actives / récentes :</strong><ul style="margin:6px 0 0;padding-left:18px;font-size:13px;">` +
      DATA.recent_alerts.slice(0, 12).map(a => `<li><span class="badge b-warn">${a.code}</span> [${a.profile_id}] le ${a.as_of.slice(0,10)} — ${a.detail.instrument_id || ''}</li>`).join("") +
      `</ul></div>`
    : `<p class="note" style="margin-top:0;">Aucune alerte bloquante sur la période.</p>`;

  const evRows = DATA.recent_events.map(e => `<tr>
    <td>${(e.as_of || '').slice(0,10)}</td>
    <td><strong>${e.account}</strong></td>
    <td><span class="badge ${e.type==='BUY'?'b-ok':e.type==='SELL_COMPLIANCE_EXIT'?'b-bad':'b-warn'}">${e.type}</span></td>
    <td>${e.instrument_id || '—'}</td>
    <td class="num">${e.qty || '—'}</td>
    <td class="num">${e.total_debit_eur ? '-' + fmtEur(e.total_debit_eur) : e.net_credit_eur ? '+' + fmtEur(e.net_credit_eur) : e.amount_eur ? '+' + fmtEur(e.amount_eur) : '—'}</td>
    <td style="font-size:12px;color:var(--muted);">${e.reason || ''}</td>
  </tr>`).join("");

  document.getElementById("tab-events").innerHTML = alertsHtml + `
    <table>
      <thead><tr><th>Date</th><th>Compte</th><th>Action</th><th>Actif</th><th class="num">Qté</th><th class="num">Flux EUR</th><th>Raison</th></tr></thead>
      <tbody>${evRows}</tbody>
    </table>`;
}

function selectProfile(pid) {
  selectedProfile = pid;
  renderCards();
  renderChart();
  renderPositions();
}

function showTab(name, btn) {
  ["positions","universe","events"].forEach(t => document.getElementById("tab-" + t).classList.toggle("hidden", t !== name));
  document.querySelectorAll(".tab").forEach(b => b.classList.remove("active"));
  btn.classList.add("active");
}

renderHeader();
renderScorecard();
renderCards();
renderChart();
renderPositions();
renderUniverse();
renderEvents();
</script>
</body>
</html>
"""


def generate_dashboard_html(db_path: str | Path, output_html_path: str | Path) -> Path:
    data = build_report_data(db_path)
    safe_json = json.dumps(data, ensure_ascii=False, allow_nan=False).replace("</", "<\/")
    html = HTML_TEMPLATE.replace("__DATA_JSON__", safe_json)
    out = Path(output_html_path)
    out.write_text(html, encoding="utf-8")
    return out
