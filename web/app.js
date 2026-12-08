/* Stock Research Desk - single-page app. Data: window.SCREENER (inline) + data/stocks/<T>.js (loaded on demand). */
(function () {
'use strict';
const D = window.SCREENER;
const STOCKS = window.STOCKS = window.STOCKS || {};
const $ = id => document.getElementById(id);
const app = $('app');

/* ------------------------------------------------------------------ formatting (everything external is escaped) */
const ESC = {'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'};
const esc = s => s == null ? '' : String(s).replace(/[&<>"']/g, c => ESC[c]);
const safeUrl = u => (typeof u === 'string' && /^https?:\/\//i.test(u)) ? esc(u) : '#';
const isNum = v => typeof v === 'number' && isFinite(v);
const usd = (v, d = 2) => !isNum(v) ? '–' : (v < 0 ? '-$' : '$') + Math.abs(v).toLocaleString('en-US', {minimumFractionDigits: d, maximumFractionDigits: d});
const pct = (v, d = 1, sign = true) => !isNum(v) ? '–' : (sign && v > 0 ? '+' : '') + (v * 100).toFixed(d) + '%';
const big = v => { if (!isNum(v)) return '–'; const a = Math.abs(v), s = v < 0 ? '-$' : '$';
  return a >= 1e12 ? s + (a / 1e12).toFixed(2) + 'T' : a >= 1e9 ? s + (a / 1e9).toFixed(1) + 'B' : a >= 1e6 ? s + (a / 1e6).toFixed(0) + 'M' : s + a.toFixed(0); };
const num = (v, d = 1) => !isNum(v) ? '–' : v.toFixed(d);
const cls = v => !isNum(v) ? '' : v > 0 ? 'pos' : v < 0 ? 'neg' : '';
const MON = ['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];
const DOW = ['Sun','Mon','Tue','Wed','Thu','Fri','Sat'];
const pd = s => { const [y, m, d] = s.split('-').map(Number); return new Date(y, m - 1, d); };
const fd = (s, yr) => { if (!s) return '–'; const d = pd(s); return `${MON[d.getMonth()]} ${d.getDate()}${yr ? ', ' + d.getFullYear() : ''}`; };
const fdw = s => { if (!s) return '–'; const d = pd(s); return `${DOW[d.getDay()]} ${MON[d.getMonth()]} ${d.getDate()}`; };
const today = () => { const d = new Date(); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`; };
const verdictCls = v => (v || 'N/A').replace(/[ /]/g, '-');

/* ------------------------------------------------------------------ freshness + search */
function fresh() {
  const g = new Date(D.generated), mins = Math.max(0, Math.round((Date.now() - g) / 60000));
  const ago = mins < 1 ? 'just now' : mins < 60 ? mins + ' min ago' : mins < 2880 ? Math.round(mins / 60) + ' h ago' : Math.round(mins / 1440) + ' days ago';
  $('fresh').innerHTML = `<span class="dot ${mins <= 90 ? '' : mins <= 360 ? 'warn' : 'bad'}"></span>Data from ${esc(g.toLocaleString([], {dateStyle: 'medium', timeStyle: 'short'}))} &middot; ${ago}`;
}
const PAGES = D.pages || {};
const ALL = [...D.mag7, ...(D.watch || []), ...D.top];
const BY_T = Object.fromEntries(ALL.map(r => [r.ticker, r]));
function setupSearch() {
  const q = $('q'), box = $('sugg');
  let sel = 0, items = [];
  const show = () => {
    const s = q.value.trim().toLowerCase();
    if (!s) { box.style.display = 'none'; return; }
    items = Object.entries(PAGES).filter(([t, n]) => t.toLowerCase().startsWith(s) || (n || '').toLowerCase().includes(s))
      .sort((a, b) => (a[0].toLowerCase() === s ? -1 : 0) - (b[0].toLowerCase() === s ? -1 : 0) || a[0].localeCompare(b[0])).slice(0, 10);
    sel = 0;
    box.innerHTML = items.length ? items.map(([t, n], i) => `<a href="#/s/${esc(t)}" class="${i === sel ? 'on' : ''}"><b>${esc(t)}</b><span>${esc(n)}</span></a>`).join('')
      : `<a><span>No research page for "${esc(q.value)}". Pages exist for the Mag 7, the top list and the watchlist (WATCHLIST in config.py).</span></a>`;
    box.style.display = 'block';
  };
  q.addEventListener('input', show);
  q.addEventListener('focus', show);
  q.addEventListener('keydown', e => {
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { sel = (sel + (e.key === 'ArrowDown' ? 1 : -1) + items.length) % Math.max(items.length, 1);
      [...box.children].forEach((a, i) => a.classList.toggle('on', i === sel)); e.preventDefault(); }
    if (e.key === 'Enter' && items[sel]) { location.hash = '#/s/' + items[sel][0]; q.value = ''; box.style.display = 'none'; q.blur(); }
    if (e.key === 'Escape') { box.style.display = 'none'; q.blur(); }
  });
  document.addEventListener('click', e => { if (!e.target.closest('.search')) box.style.display = 'none'; else if (e.target.closest('a[href]')) { q.value = ''; box.style.display = 'none'; } });
}

/* ------------------------------------------------------------------ small svg helpers */
function spark(vals, w = 120, h = 28, color) {
  const p = (vals || []).filter(isNum); if (p.length < 2) return '';
  const mn = Math.min(...p), mx = Math.max(...p), rg = (mx - mn) || 1;
  const pts = vals.map((v, i) => isNum(v) ? [(i / (vals.length - 1)) * (w - 2) + 1, h - 2 - (v - mn) / rg * (h - 4)] : null).filter(Boolean);
  const c = color || (p[p.length - 1] >= p[0] ? 'var(--good)' : 'var(--bad)');
  return `<svg width="${w}" height="${h}" viewBox="0 0 ${w} ${h}"><polyline fill="none" stroke="${c}" stroke-width="1.6" stroke-linejoin="round" points="${pts.map(q => q.map(x => x.toFixed(1)).join(',')).join(' ')}"/></svg>`;
}

/* ================================================================== HOME */
const CHECKS = [['P', 'Cheap vs sector', 'Forward P/E at or below its sector median.'], ['R', 'Revenue growing', 'Latest quarter revenue up 10%+ year over year.'],
  ['E', 'EPS beat', 'Beat the EPS estimate by 2%+ in the latest report.'], ['C', 'Cash flow', 'Positive free cash flow; positive operating cash flow in 3 of 4 quarters.'],
  ['M', 'Net margin', 'Net margin of 10%+ in the latest quarter.']];
const COLS = [
  {h: 'Stock', g: 0, v: r => r.ticker, k: 'stock'},
  {h: 'Price', g: 1, v: r => r.price, k: 'usd'}, {h: 'Today', g: 1, v: r => r.chg, k: 'pctc'}, {h: '5 days', g: 1, v: r => r.r5, k: 'pctc'},
  {h: 'Plan', g: 2, v: r => r.plan_v, k: 'plan'}, {h: 'Limit at', g: 2, v: r => r.plan_lp, k: 'limit'}, {h: 'Fill odds 2w', g: 2, v: r => r.plan_f10, k: 'odds'},
  {h: 'BUY SCORE', g: 3, v: r => r.buy_score, k: 'score'}, {h: 'Checklist', g: 3, v: r => r.chk_pass, k: 'chk'},
  {h: 'Avg target', g: 4, v: r => r.target_avg, k: 'usd'}, {h: 'Upside', g: 4, v: r => r.upside, k: 'pctc'},
  {h: 'Rev YoY', g: 5, v: r => r.q_rev_yoy != null ? r.q_rev_yoy : r.rev_growth, k: 'pctc'}, {h: 'Last EPS', g: 5, v: r => r.surprise_last, k: 'beat'},
  {h: 'FCF margin', g: 5, v: r => r.fcf_margin, k: 'pctc'}, {h: 'Fwd P/E', g: 5, v: r => r.fwd_pe, k: 'num'},
  {h: 'Next earnings', g: 6, v: r => r.next_earnings, k: 'date'},
];
const GROUPS = ['Stock', 'Price', 'Trade plan', 'Score', 'Analysts', 'Fundamentals', 'Calendar'];
function cell(c, r) {
  const v = c.v(r);
  switch (c.k) {
    case 'stock': return `<td class="l stk"><span class="rk">${r.list_rank}</span><span class="tkc"><b>${esc(r.ticker)}</b><span title="${esc(r.name)} · ${esc(r.sector)}">${esc(r.name)}</span></span></td>`;
    case 'usd': return `<td class="num">${usd(v)}</td>`;
    case 'num': return `<td class="num">${num(v)}</td>`;
    case 'date': return `<td class="mut">${v ? fd(v) : '–'}</td>`;
    case 'pctc': return `<td class="num ${cls(v)}">${pct(v)}</td>`;
    case 'plan': return `<td class="l"><span class="vd ${verdictCls(v)}">${esc(v || '–')}</span></td>`;
    case 'limit': return `<td class="num">${isNum(v) ? `<b>${usd(v)}</b> <span class="mut">${pct(r.plan_lpd)}</span>` : '–'}</td>`;
    case 'odds': return `<td class="num">${isNum(v) ? pct(v, 0, false) : '–'}</td>`;
    case 'score': return !isNum(v) ? '<td>–</td>' : `<td><span class="pill ${v >= 72 ? 'p4' : v >= 62 ? 'p3' : v >= 52 ? 'p2' : 'p1'}">${v.toFixed(0)}</span></td>`;
    case 'beat': return `<td class="num ${cls(v)}">${isNum(v) ? (v >= 0 ? 'beat ' : 'miss ') + pct(v) : '–'}</td>`;
    case 'chk': return `<td><span class="cl">${(r.chk || []).map((x, j) => `<i class="${x == null ? 'u' : x ? 'y' : 'n'}" title="${CHECKS[j][1]}: ${x == null ? 'n/a' : x ? 'pass' : 'fail'}">${CHECKS[j][0]}</i>`).join('')}</span></td>`;
  }
  return `<td>${esc(v)}</td>`;
}
const TSTATE = {};
function table(id, rows) {
  const el = $(id); if (!el) return;
  const st = TSTATE[id] || (TSTATE[id] = {col: 7, dir: -1});
  const col = COLS[st.col];
  const sorted = [...rows].sort((a, b) => { const x = col.v(a), y = col.v(b); if (x == null && y == null) return 0; if (x == null) return 1; if (y == null) return -1; return (x > y ? 1 : x < y ? -1 : 0) * st.dir; });
  const spans = []; COLS.forEach(c => { if (spans.length && spans[spans.length - 1][0] === c.g) spans[spans.length - 1][1]++; else spans.push([c.g, 1]); });
  el.innerHTML = `<thead><tr class="g">${spans.map(([g, n]) => `<th colspan="${n}" class="${g === 0 ? 'stk' : ''}">${GROUPS[g]}</th>`).join('')}</tr>` +
    `<tr class="c">${COLS.map((c, i) => `<th data-i="${i}" class="${i === 0 ? 'l stk' : ''} ${c.k === 'plan' ? 'l' : ''} ${i === st.col ? 'sorted' : ''}" data-dir="${st.dir === -1 ? '▼' : '▲'}">${c.h}</th>`).join('')}</tr></thead>` +
    `<tbody>${sorted.map(r => `<tr data-t="${esc(r.ticker)}">${COLS.map(c => cell(c, r)).join('')}</tr>`).join('')}</tbody>`;
  el.querySelectorAll('thead tr.c th').forEach(th => th.onclick = () => { const i = +th.dataset.i; if (st.col === i) st.dir *= -1; else { st.col = i; st.dir = ['stock', 'date', 'plan'].includes(COLS[i].k) ? 1 : -1; } table(id, rows); });
  el.querySelectorAll('tbody tr').forEach(tr => tr.onclick = () => { if (PAGES[tr.dataset.t]) location.hash = '#/s/' + tr.dataset.t; });
}

function evRow(e) {
  const mv = isNum(e.move) ? `±${(e.move * 100).toFixed(1)}%` : '';
  return `<div class="ev"><div class="when">${fdw(e.date)}<small>${e.sessions === 0 ? 'today' : e.sessions === 1 ? 'next session' : e.sessions != null ? 'in ' + e.sessions + ' sessions' : ''}</small></div>` +
    `<div><div class="t"><span class="imp ${esc(e.impact)}" title="${esc(e.impact)} impact"></span>${e.t ? `<a href="#/s/${esc(e.t)}">${esc(e.title)}</a>` : esc(e.title)}</div><div class="d">${esc(e.stock_note || e.detail || '')}</div></div>` +
    `<div class="m">${mv ? `<b>${mv}</b><div class="mut">${e.move_src === 'options' ? 'options-implied' : 'typical move'}</div>` : ''}</div></div>`;
}

function home() {
  document.title = 'Stock Research Desk · S&P 500';
  setChat(null);
  const m = D.macro || {tiles: [], notes: []};
  const plans = ALL.filter(r => PAGES[r.ticker] && r.plan_v && r.plan_v !== 'N/A');
  const buyNow = plans.filter(r => r.plan_v === 'BUY NOW' || r.plan_v === 'SCALE IN').sort((a, b) => b.buy_score - a.buy_score).slice(0, 8);
  const limits = plans.filter(r => r.plan_v === 'LIMIT' || r.plan_v === 'WAIT').sort((a, b) => b.buy_score - a.buy_score).slice(0, 8);
  const pc = r => `<a class="pc" href="#/s/${esc(r.ticker)}"><div class="r1"><span><span class="tk">${esc(r.ticker)}</span> <span class="vd ${verdictCls(r.plan_v)}">${esc(r.plan_v)}</span></span>` +
    `<span class="px">${usd(r.price)} <span class="${cls(r.chg)}">${pct(r.chg)}</span></span></div>` +
    `<div class="r2">${isNum(r.plan_lp) ? `Limit <b>${usd(r.plan_lp)}</b> (${pct(r.plan_lpd)})${isNum(r.plan_f10) ? ` &middot; ${pct(r.plan_f10, 0, false)} fill odds in 2 weeks` : ''}<br>` : ''}` +
    `${esc(r.plan_h || '')}</div><div class="r2">Buy Score <b>${num(r.buy_score, 0)}</b> &middot; analysts ${pct(r.upside, 0)} upside${r.next_earnings ? ` &middot; earnings ${fd(r.next_earnings)}` : ''}</div></a>`;
  app.innerHTML = `
  <div class="macro">${m.tiles.map(t => `<div class="tile"><div class="l">${esc(t.label)}</div><div class="v">${t.rate ? num(t.last, 2) + '%' : t.last >= 1000 ? t.last.toLocaleString('en-US', {maximumFractionDigits: 0}) : num(t.last, 2)}</div>` +
    `<div class="c ${t.sym === '^VIX' ? cls(-t.d1) : cls(t.d1)}">${t.rate ? (t.d1 >= 0 ? '+' : '') + num(t.d1, 2) + ' pts' : pct(t.d1, 2)} <span class="mut">today</span></div>${spark(t.spark, 130, 26, 'var(--accent)')}</div>`).join('')}</div>
  <div class="grid2">
    <div>
      <div class="card"><h3>Today's trade plans <span class="sub">which stocks to buy now, and where to leave limit orders</span></h3>
        <div class="h3" style="font-size:13px;margin-top:4px"><span class="vd BUY-NOW">BUY NOW</span><span class="vd SCALE-IN">SCALE IN</span><span class="sub">at or near support, highest Buy Score first</span></div>
        <div class="board">${buyNow.map(pc).join('') || '<div class="empty">None today: nothing high-scoring is sitting on support.</div>'}</div>
        <div class="h3" style="font-size:13px;margin-top:16px"><span class="vd LIMIT">LIMIT</span><span class="vd WAIT">WAIT</span><span class="sub">good companies, but better prices are likely: leave limit orders</span></div>
        <div class="board">${limits.map(pc).join('') || '<div class="empty">None.</div>'}</div>
        <div class="disc">Plans are rule-based, built from each stock's support levels, volatility, recent moves and scheduled events. They are a research aid, not financial advice.</div>
      </div>
    </div>
    <div>
      <div class="card"><h3>Market backdrop</h3><div class="notes">${m.notes.map(n => `<div><span class="chip ${esc(n.lvl)}">${n.lvl === 'good' ? '✓' : n.lvl === 'bad' ? '!' : n.lvl === 'warn' ? '!' : 'i'}</span><span>${esc(n.text)}</span></div>`).join('')}</div></div>
      <div class="card"><h3>Coming up <span class="sub">next 2 weeks</span></h3><div class="evlist">${(D.events || []).map(evRow).join('') || '<div class="empty">No scheduled events.</div>'}</div></div>
    </div>
  </div>
  <details class="fold"><summary>Where could my next money go? <span>&mdash; split an amount across the top-scoring plans</span></summary><div class="body">
    <div class="row" style="margin-top:8px"><label class="f">Amount ($)<input id="amt" type="number" value="25000" step="1000"></label><label class="f">Positions<input id="npos" type="number" value="8" min="1" max="25"></label>
    <label class="f">Max per stock (%)<input id="cap" type="number" value="20" min="5" max="100"></label><label class="f">Include Mag 7<select id="incmag"><option>yes</option><option>no</option></select></label>
    <button class="btn pri" id="allocb">Suggest split</button></div><div id="allocout"></div></div></details>
  <div class="sec"><div><h2>Magnificent 7</h2><p>Click any row for the full research page: why it moved, earnings, entry levels, events</p></div><div class="cnt">${D.mag7.length} stocks</div></div>
  <div class="wrap"><table class="st" id="t1"></table></div>
  ${(D.watch || []).length ? `<div class="sec"><div><h2>Watchlist</h2><p>Always covered. Set the WATCHLIST environment variable or edit config.py to change it.</p></div><div class="cnt">${D.watch.length} stocks</div></div><div class="wrap"><table class="st" id="t3"></table></div>` : ''}
  <div class="sec"><div><h2>Top ${D.top_n} other S&amp;P 500 stocks</h2><p>Picked and ranked by Buy Score &middot; click a column to sort</p></div><div class="cnt">${D.top.length} stocks</div></div>
  <div class="wrap"><table class="st" id="t2"></table></div>
  <details class="fold" style="margin-top:22px"><summary>How the Buy Score and plans work <span>&mdash; weights and definitions</span></summary><div class="body note">
    Each stock gets a <b>Buy Score from 0 to 100</b>: ${Object.entries(D.weights).map(([k, v]) => `${esc(k)} ${Math.round(v * 100)}%`).join(' · ')}.
    Upside is the average analyst target vs price, shrunk when coverage is thin or analysts disagree. Momentum uses 12-1, 6 and 3 month returns.
    Value uses forward earnings yield, PEG and FCF yield vs sector. Growth uses revenue and EPS growth. Quality uses margins, FCF and the latest EPS beat.
    Consensus uses ratings, Zacks Rank, estimate revisions and beat history.<br><br>
    <b>Trade plans</b> combine support levels (moving averages, swing lows, heavy-volume zones, gaps, the 52-week range), the stock's options-implied or
    recent volatility, the last 5 sessions and the scheduled events in the next 2 weeks. <b>Fill odds</b> are the chance the price trades at the limit
    within 10 sessions if it moves randomly at its normal volatility. Use them to compare levels, not as a forecast.</div></details>`;
  table('t1', D.mag7); table('t2', D.top); if ((D.watch || []).length) table('t3', D.watch);
  $('allocb').onclick = alloc;
}

function alloc() {
  const amt = +$('amt').value, n = +$('npos').value, cap = +$('cap').value / 100;
  const pool = [...($('incmag').value === 'yes' ? D.mag7 : []), ...(D.watch || []), ...D.top].filter(r => isNum(r.buy_score) && r.signal !== 'AVOID' && r.plan_v !== 'AVOID' && r.price)
    .filter((r, i, a) => a.findIndex(x => x.ticker === r.ticker) === i).sort((a, b) => b.buy_score - a.buy_score).slice(0, n);
  if (!pool.length) { $('allocout').innerHTML = '<p class="mut">No eligible stocks.</p>'; return; }
  let w = pool.map(r => Math.max(r.buy_score - 40, 1)); const fixed = new Set();
  for (let k = 0; k < 8; k++) {
    const free = w.map((x, i) => fixed.has(i) ? 0 : x), fs = free.reduce((a, b) => a + b, 0), left = 1 - fixed.size * cap;
    w = w.map((x, i) => fixed.has(i) ? cap : (fs ? x / fs * left : 0));
    let again = false; w.forEach((x, i) => { if (x > cap + 1e-9 && !fixed.has(i)) { fixed.add(i); again = true; } }); if (!again) break;
  }
  const tot = w.reduce((a, b) => a + b, 0); w = w.map(x => x / tot);
  $('allocout').innerHTML = '<div class="wrap" style="margin-top:12px;max-height:none"><table class="st"><thead><tr class="c"><th class="l">Stock</th><th>Weight</th><th>Dollars</th><th class="l">How to buy</th><th>Score</th></tr></thead><tbody>' +
    pool.map((r, i) => { const d = w[i] * amt; const how = isNum(r.plan_lp) && r.plan_v !== 'BUY NOW' ? `${r.plan_v === 'SCALE IN' ? 'part now, rest ' : ''}limit at ${usd(r.plan_lp)} (${pct(r.plan_lpd)})` : `buy now ~${usd(r.price)}`;
      return `<tr data-t="${esc(r.ticker)}"><td class="l"><b>${esc(r.ticker)}</b> <span class="mut">${esc(r.name)}</span></td><td>${(w[i] * 100).toFixed(1)}%</td><td>${usd(d, 0)}</td><td class="l"><span class="vd ${verdictCls(r.plan_v)}">${esc(r.plan_v || '–')}</span> ${how}</td><td><b>${num(r.buy_score, 0)}</b></td></tr>`; }).join('') + '</tbody></table></div>';
  $('allocout').querySelectorAll('tbody tr').forEach(tr => tr.onclick = () => location.hash = '#/s/' + tr.dataset.t);
}

/* ================================================================== STOCK PAGE */
function loadStock(t) {
  return new Promise((res, rej) => {
    if (STOCKS[t]) return res(STOCKS[t]);
    const s = document.createElement('script');
    s.src = `data/stocks/${encodeURIComponent(t)}.js?v=${encodeURIComponent(D.generated)}`;
    s.onload = () => STOCKS[t] ? res(STOCKS[t]) : rej(new Error('empty'));
    s.onerror = () => rej(new Error('missing'));
    document.head.appendChild(s);
  });
}

async function stock(t) {
  t = t.toUpperCase();
  app.innerHTML = `<div class="crumb"><a href="#/">&larr; All stocks</a></div><div class="card"><div class="empty">Loading ${esc(t)}…</div></div>`;
  let doc;
  try { doc = await loadStock(t); } catch (e) {
    app.innerHTML = `<div class="crumb"><a href="#/">&larr; All stocks</a></div><div class="card"><h3>No research page for ${esc(t)}</h3><div class="note">Pages are built for the Magnificent 7, the top list and the watchlist. Add ${esc(t)} to WATCHLIST in <code>stockscreener/config.py</code> (or the WATCHLIST environment variable in the workflow) to cover it.</div></div>`;
    return;
  }
  document.title = `${doc.t} · ${doc.name} · Stock Research Desk`;
  const q = doc.quote || {}, sc = doc.screener || {};
  const ext = q.state && q.state !== 'REGULAR' ? (isNum(q.pre) && /PRE/.test(q.state) ? `Pre-market ${usd(q.pre)} <span class="${cls(q.pre_pct)}">${pct(q.pre_pct)}</span>` :
    isNum(q.post) ? `After hours ${usd(q.post)} <span class="${cls(q.post_pct)}">${pct(q.post_pct)}</span>` : '') : '';
  const asof = q.time ? new Date(q.time * 1000).toLocaleString([], {dateStyle: 'medium', timeStyle: 'short'}) : '';
  app.innerHTML = `
  <div class="crumb"><a href="#/">&larr; All stocks</a></div>
  <div class="head">
    <div class="id"><div class="logo">${esc(doc.t.slice(0, 4))}</div><div><h1>${esc(doc.name)} <span class="mut" style="font-weight:600">${esc(doc.t)}</span></h1>
      <div class="meta">${esc(doc.exchange || '')} &middot; ${esc(doc.sector || '')} &middot; ${esc(doc.industry || '')}</div>
      <div style="margin-top:6px;display:flex;gap:6px;flex-wrap:wrap">${isNum(sc.buy_score) ? `<span class="pill ${sc.buy_score >= 72 ? 'p4' : sc.buy_score >= 62 ? 'p3' : sc.buy_score >= 52 ? 'p2' : 'p1'}">Buy Score ${sc.buy_score.toFixed(0)}</span> <span class="chip info">${esc(sc.signal || '')}</span>` : ''}
      ${doc.next_earnings ? `<span class="chip ${doc.next_earnings.days <= 14 ? 'warn' : 'info'}">Earnings ${fdw(doc.next_earnings.date)}${doc.next_earnings.estimated ? ' (est.)' : ''}</span>` : ''}</div></div></div>
    <div class="px"><div class="p">${usd(q.price)}</div><div class="c ${cls(q.chg_pct)}">${isNum(q.chg) ? (q.chg > 0 ? '+' : '') + q.chg.toFixed(2) : ''} (${pct(q.chg_pct, 2)}) ${q.state === 'REGULAR' ? 'today' : 'at last close'}</div>
      <div class="x">${ext ? ext + ' &middot; ' : ''}${esc(asof)}</div></div>
  </div>
  <div class="card plan" id="plan"></div>
  <div class="card"><div class="ctrl"><div class="tabs" id="rng"></div><div class="tg">
    <label><input type="checkbox" id="o-ma" checked> 50/200-day avg</label><label><input type="checkbox" id="o-lv" checked> Plan levels</label><label><input type="checkbox" id="o-ev" checked> Events</label></div></div>
    <div class="chart" id="pc"></div><div class="perf" id="perf"></div></div>
  <div class="grid2">
    <div>
      <div class="card"><h3>Highlights <span class="sub">what an investor should know first</span></h3><div class="flags" id="flags"></div></div>
      ${doc.brief ? `<div class="card"><h3>AI brief <span class="sub">${esc(doc.brief.model || '')} &middot; ${esc(fd(doc.brief.date, true))}</span></h3><div class="brief">${md(doc.brief.text)}</div>${cites(doc.brief.cites)}</div>` : ''}
      <div class="card"><h3>Why it moved <span class="sub">day by day, with the most likely reason</span><span class="right tabs" id="tlf"></span></h3><div id="momo"></div><div class="tl" id="tl" style="margin-top:14px"></div></div>
      <div class="card"><h3>Earnings: estimates vs actual <span class="sub">EPS per share, and how the stock reacted</span></h3><div id="earn"></div></div>
      <div class="card"><h3>Financials <span class="right tabs" id="finf"></span></h3><div id="fin"></div></div>
    </div>
    <div>
      <div class="card"><h3>Upcoming events <span class="sub">next 45 days</span></h3><div class="evlist" id="cats"></div></div>
      <div class="card"><h3>Key price levels</h3><div id="lvls"></div></div>
      <div class="card"><h3>Analysts <span class="sub">12-month price targets</span></h3><div id="ana"></div></div>
      <div class="card"><h3>Investor scorecard</h3><div class="sc" id="score"></div></div>
      <div class="card"><h3>Key stats</h3><div class="kv" id="stats" style="grid-template-columns:1fr 1fr"></div></div>
      <div class="card"><h3>Latest headlines</h3><div class="news" id="news"></div></div>
      <div class="card"><h3>About</h3><div class="note">${esc(doc.profile && doc.profile.summary || '')}</div>${doc.profile && doc.profile.website ? `<div style="margin-top:6px"><a href="${safeUrl(doc.profile.website)}" target="_blank" rel="noopener">${esc(doc.profile.website)}</a></div>` : ''}</div>
    </div>
  </div>
  <div class="disc">Data: Yahoo Finance, Zacks, Finviz${doc.brief || (doc.moves || []).some(m => m.ai) ? ', Perplexity (AI explanations)' : ''}. Built ${esc(new Date(doc.generated).toLocaleString())}. Research aid, not financial advice.</div>`;
  renderPlan(doc); renderFlags(doc); renderChart(doc); renderTimeline(doc); renderEarnings(doc); renderFin(doc);
  renderCats(doc); renderLevels(doc); renderAnalysts(doc); renderScore(doc); renderStats(doc); renderNews(doc);
  setChat(doc);
  window.scrollTo(0, 0);
}

function cites(cs) {
  const ok = (cs || []).filter(c => c && c.url);
  return ok.length ? `<div class="msg"><div class="src">Sources: ${ok.map(c => `<a href="${safeUrl(c.url)}" target="_blank" rel="noopener">${esc(c.title || c.url)}</a>`).join('')}</div></div>` : '';
}

/* ---------------------------------------------------------------- trade plan */
function renderPlan(doc) {
  const p = doc.plan || {}, el = $('plan');
  if (!p.orders) { el.innerHTML = `<div class="empty">${esc(p.headline || 'No plan available.')}</div>`; return; }
  const vd = p.verdict || 'N/A';
  const orders = p.orders.map(o => `<tr><td><b>${esc(o.label)}</b><span class="why">${esc((o.why || []).slice(0, 3).join(' + '))}</span></td>` +
    `<td class="lp">${o.type === 'market' ? 'now' : usd(o.price)}</td><td class="num ${cls(o.dist)}">${o.type === 'market' ? '–' : pct(o.dist)}</td><td>${o.alloc}%</td>` +
    `<td>${o.type === 'market' ? '–' : `<span class="odds">${pct(o.fill5, 0, false)}</span>`}</td><td>${o.type === 'market' ? '–' : `<span class="odds">${pct(o.fill10, 0, false)}</span>`}</td></tr>`).join('');
  const tom = p.tomorrow;
  const lw = p.last_week || {};
  el.innerHTML = `
    <div class="top"><span class="verdict vd ${verdictCls(vd)}">${esc(vd)}</span><div class="hl">${esc(p.headline)}</div>
      <span class="chip ${p.risk === 'high' ? 'bad' : p.risk === 'medium' ? 'warn' : 'good'}" title="Based on volatility and upcoming events">${esc(p.risk)} risk</span></div>
    <div class="cols">
      <div>
        <table class="orders"><thead><tr><th>Order</th><th>Price</th><th>vs now</th><th>Size</th><th title="Chance the price trades there within 5 sessions">Fill 1w</th><th title="Chance the price trades there within 10 sessions">Fill 2w</th></tr></thead><tbody>${orders}</tbody></table>
        <div class="box"><b>Keep orders open until ${fdw(p.good_till)}</b> (past the events below). ${p.stop ? `<span class="neg"><b>Exit / reassess:</b></span> ${esc(p.stop.text)}` : ''}</div>
        ${p.targets && p.targets.length ? `<div class="box"><b>Upside markers:</b> ${p.targets.map(t => `${usd(t.price)} <span class="${cls(t.dist)}">(${pct(t.dist, 0)})</span> <span class="mut">${esc(t.label)}</span>`).join(' &middot; ')}</div>` : ''}
      </div>
      <div>
        <div class="h3" style="font-size:13px">Why this plan</div>
        <ul class="bul">${[lw.text, ...(p.reasons || [])].filter(Boolean).map(r => `<li>${esc(r)}</li>`).join('')}</ul>
        ${tom ? `<div class="box"><b>Next session:</b> a normal day is ${usd(tom.lo)} to ${usd(tom.hi)} (±${(tom.pct * 100).toFixed(1)}%). ${esc(tom.event || '')} ${esc(tom.text || '')}</div>` : ''}
        ${p.week && p.week.range ? `<div class="box"><b>This week:</b> normal range ${usd(p.week.range.lo)} to ${usd(p.week.range.hi)}${isNum(p.week.move) ? `; options price ±${(p.week.move * 100).toFixed(1)}% by ${fdw(p.week.exp)}` : ''}. Volatility ${pct(p.vol && p.vol.annual, 0, false)} a year (${esc(p.vol && p.vol.source === 'options' ? 'options-implied' : 'recent history')}).</div>` : ''}
      </div>
    </div>
    <div class="disc">Fill odds assume the stock moves randomly at its normal volatility. They show how reachable a price is, not where it will go. Not financial advice.</div>`;
}

function renderFlags(doc) {
  const f = doc.flags || [];
  $('flags').innerHTML = f.length ? f.map(x => `<div class="flag ${esc(x.lvl)}"><span class="ic">${x.lvl === 'good' ? '✓' : x.lvl === 'info' ? 'i' : '!'}</span><div><span class="ar">${esc(x.area)}</span>${esc(x.text)}</div></div>`).join('') : '<div class="empty">Nothing stands out.</div>';
}

/* ---------------------------------------------------------------- price chart */
function sma(arr, n) { const out = new Array(arr.length).fill(null); let s = 0, k = 0; const q = [];
  for (let i = 0; i < arr.length; i++) { const v = arr[i]; q.push(v); if (isNum(v)) { s += v; k++; } if (q.length > n) { const o = q.shift(); if (isNum(o)) { s -= o; k--; } } if (q.length === n && k === n) out[i] = s / n; } return out; }

const RANGES = [['1D', 'i1'], ['5D', 'i5'], ['1M', 21], ['3M', 63], ['6M', 126], ['YTD', 'ytd'], ['1Y', 252], ['2Y', 'all']];
const CS = {range: '6M'};
function chartData(doc, r) {
  const px = doc.px, n = px.d.length;
  if ((r === 'i1' || r === 'i5') && doc.intraday && doc.intraday.t.length) {
    const it = doc.intraday;
    const day = ts => new Date(ts * 1000).toLocaleDateString('en-US', {timeZone: 'America/New_York'});
    let idx = it.t.map((_, i) => i);
    if (r === 'i1') { const last = day(it.t[it.t.length - 1]); idx = idx.filter(i => day(it.t[i]) === last); }
    return {intraday: true, x: idx.map(i => it.t[i]), c: idx.map(i => it.c[i]), v: null, base: r === 'i1' ? (doc.quote.prev || px.c[n - 2]) : null};
  }
  let s = 0;
  if (r === 'all') s = 0; else if (r === 'ytd') { const y = px.d[n - 1].slice(0, 4); s = px.d.findIndex(d => d.slice(0, 4) === y); s = Math.max(0, s - 1); }
  else if (isNum(r)) s = Math.max(0, n - 1 - r); else s = Math.max(0, n - 6);
  const ma50 = sma(px.c, 50), ma200 = sma(px.c, 200);
  const sl = a => a ? a.slice(s) : null;
  return {intraday: false, x: sl(px.d), c: sl(px.c), v: sl(px.v), ma50: sl(ma50), ma200: sl(ma200), spy: sl(doc.bench && doc.bench.spy), base: null};
}
function renderChart(doc) {
  const tabs = $('rng');
  tabs.innerHTML = RANGES.map(([l]) => `<button class="${l === CS.range ? 'on' : ''}" data-r="${l}">${l}</button>`).join('');
  tabs.querySelectorAll('button').forEach(b => b.onclick = () => { CS.range = b.dataset.r; renderChart(doc); });
  ['o-ma', 'o-lv', 'o-ev'].forEach(id => $(id).onchange = () => drawChart(doc));
  drawChart(doc);
}
function drawChart(doc) {
  const el = $('pc'); if (!el) return;
  const r = RANGES.find(x => x[0] === CS.range)[1];
  const cd = chartData(doc, r);
  const W = Math.max(320, el.clientWidth), H = 300, VH = cd.v ? 54 : 0, padL = 8, padR = 92, padT = 12, padB = 24;
  const n = cd.c.length;
  if (n < 2) { el.innerHTML = '<div class="empty">No price data for this range.</div>'; $('perf').innerHTML = ''; return; }
  const showMA = $('o-ma').checked && !cd.intraday, showLv = $('o-lv').checked, showEv = $('o-ev').checked && !cd.intraday;
  const vals = cd.c.filter(isNum);
  let lo = Math.min(...vals), hi = Math.max(...vals);
  if (isNum(cd.base)) { lo = Math.min(lo, cd.base); hi = Math.max(hi, cd.base); }
  const lines = [];
  if (showLv && doc.plan && doc.plan.orders) {
    doc.plan.orders.filter(o => o.type === 'limit').forEach(o => lines.push({y: o.price, c: 'var(--accent)', t: `${o.label.replace(' limit', '')} ${usd(o.price)}`, dash: '5 4'}));
    if (doc.plan.stop) lines.push({y: doc.plan.stop.price, c: 'var(--bad)', t: `Reassess ${usd(doc.plan.stop.price)}`, dash: '2 3'});
    ((doc.levels && doc.levels.resistances) || []).slice(0, 1).forEach(x => lines.push({y: x.price, c: '#8a919c', t: `Resistance ${usd(x.price)}`, dash: '2 3'}));
  }
  const span = hi - lo;
  lines.forEach(l => { if (l.y >= lo - span * 0.35 && l.y <= hi + span * 0.35) { lo = Math.min(lo, l.y); hi = Math.max(hi, l.y); } else l.skip = true; });
  if (showMA) [cd.ma50, cd.ma200].forEach(a => (a || []).forEach(v => { if (isNum(v) && v >= lo - span * 0.25 && v <= hi + span * 0.25) { lo = Math.min(lo, v); hi = Math.max(hi, v); } }));
  const pad = (hi - lo) * 0.06 || 1; lo -= pad; hi += pad;
  const PH = H - padT - padB - VH;
  const X = i => padL + (i / (n - 1)) * (W - padL - padR);
  const Y = v => padT + (1 - (v - lo) / (hi - lo)) * PH;
  const first = cd.base != null ? cd.base : vals[0], last = vals[vals.length - 1];
  const up = last >= first, col = up ? 'var(--good)' : 'var(--bad)';
  const path = a => { let d = '', pen = false; a.forEach((v, i) => { if (isNum(v)) { d += (pen ? 'L' : 'M') + X(i).toFixed(1) + ',' + Y(v).toFixed(1); pen = true; } else pen = false; }); return d; };
  const line = path(cd.c);
  const area = line + `L${X(n - 1).toFixed(1)},${(padT + PH).toFixed(1)}L${X(0).toFixed(1)},${(padT + PH).toFixed(1)}Z`;
  const ticks = []; const step = niceStep((hi - lo) / 5); for (let v = Math.ceil(lo / step) * step; v <= hi; v += step) ticks.push(v);
  const xt = []; const nx = Math.min(6, n); for (let k = 0; k < nx; k++) { const i = Math.round(k * (n - 1) / Math.max(1, nx - 1)); xt.push(i); }
  const xl = i => cd.intraday ? new Date(cd.x[i] * 1000).toLocaleString('en-US', CS.range === '1D' ? {hour: 'numeric', minute: '2-digit', timeZone: 'America/New_York'} : {weekday: 'short', timeZone: 'America/New_York'}) : fd(cd.x[i], CS.range === '2Y' || CS.range === '1Y');
  let vol = '';
  if (cd.v) { const vm = Math.max(...cd.v.filter(isNum)) || 1; const bw = Math.max(1, (W - padL - padR) / n - 1);
    vol = cd.v.map((v, i) => isNum(v) ? `<rect x="${(X(i) - bw / 2).toFixed(1)}" y="${(H - padB - v / vm * (VH - 6)).toFixed(1)}" width="${bw.toFixed(1)}" height="${(v / vm * (VH - 6)).toFixed(1)}" fill="#d5dbe4"/>` : '').join(''); }
  const moveBy = {}; (doc.moves || []).forEach(m => moveBy[m.d] = m);
  const earnBy = {}; (doc.earnings || []).forEach(e => { if (e.rday) earnBy[e.rday] = e; });
  let marks = '';
  if (showEv) cd.x.forEach((d, i) => {
    const m = moveBy[d], e = earnBy[d];
    if (e) marks += `<g><circle cx="${X(i)}" cy="${padT + PH - 9}" r="8" fill="#fff" stroke="${e.beat === false ? 'var(--bad)' : 'var(--accent)'}" stroke-width="1.6"/><text x="${X(i)}" y="${padT + PH - 5.5}" text-anchor="middle" font-size="9.5" font-weight="800" fill="var(--ink)">E</text></g>`;
    if (m && m.big && isNum(cd.c[i])) marks += `<circle cx="${X(i)}" cy="${Y(cd.c[i])}" r="4.5" fill="${m.pct >= 0 ? 'var(--good)' : 'var(--bad)'}" stroke="#fff" stroke-width="2"/>`;
  });
  const shown = lines.filter(l => !l.skip).sort((a, b) => Y(a.y) - Y(b.y));
  let lastY = -1e9; shown.forEach(l => { l.ly = Math.max(Y(l.y) + 3.5, lastY + 12); lastY = l.ly; });
  const lv = shown.map(l => `<line x1="${padL}" x2="${W - padR}" y1="${Y(l.y)}" y2="${Y(l.y)}" stroke="${l.c}" stroke-width="1.2" stroke-dasharray="${l.dash}"/><text x="${W - padR + 4}" y="${l.ly}" font-size="10.5" font-weight="600" fill="${l.c}">${esc(l.t.replace('Resistance', 'Res.').replace('Deep value', 'Deep'))}</text>`).join('');
  const tickFree = v => !shown.some(l => Math.abs(l.ly - (Y(v) + 3.5)) < 11);
  const ma = showMA ? `<path d="${path(cd.ma50)}" fill="none" stroke="#f47230" stroke-width="1.4"/><path d="${path(cd.ma200)}" fill="none" stroke="#6a4ce2" stroke-width="1.4"/>` : '';
  el.innerHTML = `<svg height="${H}" viewBox="0 0 ${W} ${H}"><defs><linearGradient id="ga" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stop-color="${up ? '#0aac23' : '#dc3c3d'}" stop-opacity=".14"/><stop offset="1" stop-color="${up ? '#0aac23' : '#dc3c3d'}" stop-opacity="0"/></linearGradient></defs>
    ${ticks.map(v => `<line x1="${padL}" x2="${W - padR}" y1="${Y(v)}" y2="${Y(v)}" stroke="#eef0f3"/>${tickFree(v) ? `<text x="${W - padR + 4}" y="${Y(v) + 3.5}" font-size="10.5" fill="var(--mut2)">${v >= 1000 ? v.toFixed(0) : v.toFixed(step < 1 ? 2 : 0)}</text>` : ''}`).join('')}
    ${xt.map(i => `<text x="${X(i)}" y="${H - 6}" font-size="10.5" fill="var(--mut2)" text-anchor="${i === 0 ? 'start' : i === n - 1 ? 'end' : 'middle'}">${esc(xl(i))}</text>`).join('')}
    ${vol}${isNum(cd.base) ? `<line x1="${padL}" x2="${W - padR}" y1="${Y(cd.base)}" y2="${Y(cd.base)}" stroke="#9aa3b2" stroke-dasharray="3 3"/>` : ''}
    <path d="${area}" fill="url(#ga)"/>${ma}<path d="${line}" fill="none" stroke="${col}" stroke-width="2" stroke-linejoin="round"/>${lv}${marks}
    <line id="xh" y1="${padT}" y2="${padT + PH}" stroke="#9aa3b2" stroke-width="1" style="display:none"/><circle id="xd" r="4.5" fill="${col}" stroke="#fff" stroke-width="2" style="display:none"/>
    <rect x="${padL}" y="0" width="${W - padL - padR}" height="${H}" fill="transparent" id="hit"/></svg>
    ${showMA ? `<div style="position:absolute;left:10px;top:4px;font-size:11px;color:var(--mut)"><span style="color:#f47230">━</span> 50-day &nbsp;<span style="color:#6a4ce2">━</span> 200-day</div>` : ''}<div class="tip" id="tip"></div>`;
  const svg = el.querySelector('svg'), tip = $('tip'), xh = el.querySelector('#xh'), xd = el.querySelector('#xd');
  const onMove = ev => {
    const rc = svg.getBoundingClientRect(), mx = (ev.touches ? ev.touches[0].clientX : ev.clientX) - rc.left;
    let i = Math.round((mx - padL) / (W - padL - padR) * (n - 1)); i = Math.max(0, Math.min(n - 1, i));
    if (!isNum(cd.c[i])) return;
    xh.setAttribute('x1', X(i)); xh.setAttribute('x2', X(i)); xh.style.display = ''; xd.setAttribute('cx', X(i)); xd.setAttribute('cy', Y(cd.c[i])); xd.style.display = '';
    const prev = i > 0 ? cd.c[i - 1] : (cd.base != null ? cd.base : null), ch = isNum(prev) ? cd.c[i] / prev - 1 : null, fromStart = cd.c[i] / first - 1;
    const label = cd.intraday ? new Date(cd.x[i] * 1000).toLocaleString('en-US', {weekday: 'short', month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit', timeZone: 'America/New_York'}) + ' ET' : fdw(cd.x[i]) + ', ' + cd.x[i].slice(0, 4);
    const m = cd.intraday ? null : moveBy[cd.x[i]], e = cd.intraday ? null : earnBy[cd.x[i]];
    tip.innerHTML = `<div class="mut">${esc(label)}</div><b>${usd(cd.c[i])}</b> ${!cd.intraday && isNum(ch) ? `<span class="${cls(ch)}">${pct(ch)} day</span>` : ''} <span class="mut">${pct(fromStart)} in range</span>` +
      (e ? `<div style="margin-top:4px"><b>Earnings:</b> EPS ${usd(e.act)} vs ${usd(e.est)} est. (${e.beat ? 'beat' : 'miss'})</div>` : '') +
      (m && (m.ai || m.reason) ? `<div style="margin-top:4px">${esc(m.ai || m.reason)}</div>` : '');
    tip.style.display = 'block';
    const tx = X(i) + 14 + 300 > W ? X(i) - 14 - Math.min(300, tip.offsetWidth) : X(i) + 14;
    tip.style.left = Math.max(0, tx) + 'px'; tip.style.top = '18px';
  };
  const hit = el.querySelector('#hit');
  hit.addEventListener('mousemove', onMove); hit.addEventListener('touchmove', onMove, {passive: true});
  hit.addEventListener('mouseleave', () => { tip.style.display = 'none'; xh.style.display = 'none'; xd.style.display = 'none'; });
  hit.addEventListener('click', ev => { if (cd.intraday) return; const rc = svg.getBoundingClientRect(); const i = Math.max(0, Math.min(n - 1, Math.round((ev.clientX - rc.left - padL) / (W - padL - padR) * (n - 1))));
    const node = document.querySelector(`.ti[data-d="${cd.x[i]}"]`); if (node) { node.scrollIntoView({behavior: 'smooth', block: 'center'}); node.classList.remove('flash'); void node.offsetWidth; node.classList.add('flash'); } });
  // range performance vs S&P 500
  const chg = last / first - 1;
  let spyTxt = '';
  if (cd.spy) { const sv = cd.spy.filter(isNum); if (sv.length > 1) spyTxt = ` <span>S&amp;P 500</span> <b class="${cls(sv[sv.length - 1] / sv[0] - 1)}">${pct(sv[sv.length - 1] / sv[0] - 1)}</b>`; }
  $('perf').innerHTML = `<span>${CS.range} change</span> <b class="${cls(chg)}">${usd(last - first)} (${pct(chg)})</b>${spyTxt} <span>High</span> <b>${usd(Math.max(...vals))}</b> <span>Low</span> <b>${usd(Math.min(...vals))}</b>` +
    (showEv ? ` <span class="mut2">● big move &nbsp; Ⓔ earnings &nbsp; click the chart to jump to that day</span>` : '');
}
function niceStep(x) { const p = Math.pow(10, Math.floor(Math.log10(x))); const f = x / p; return (f < 1.5 ? 1 : f < 3 ? 2 : f < 7 ? 5 : 10) * p; }

/* ---------------------------------------------------------------- timeline + momentum */
const TL = {f: 'big'};
function renderTimeline(doc) {
  const mv = doc.moves || [];
  const cells = heatCells(doc);
  const r = (doc.levels && doc.levels.ret) || {};
  $('momo').innerHTML = `<div class="h3" style="font-size:12.5px;color:var(--mut);font-weight:600">Day by day, last ${cells.length} sessions <span class="sub">5 days ${pct(r['5d'])} · 1 month ${pct(r['1m'])} · 3 months ${pct(r['3m'])}</span></div><div class="heat">` + cells.join('') + '</div>';
  const f = $('tlf');
  f.innerHTML = [['big', 'Big moves'], ['recent', 'Last 15 days'], ['all', 'All']].map(([k, l]) => `<button class="${TL.f === k ? 'on' : ''}" data-k="${k}">${l}</button>`).join('');
  f.querySelectorAll('button').forEach(b => b.onclick = () => { TL.f = b.dataset.k; renderTimeline(doc); });
  const lastD = mv.length ? mv[mv.length - 1].d : null;
  const cut = mv.length > 15 ? mv[mv.length - 15].d : '';
  let rows = TL.f === 'big' ? mv.filter(m => m.big) : TL.f === 'recent' ? mv.filter(m => m.d >= cut) : mv;
  rows = [...rows].reverse();
  const sc = doc.since_close;
  const live = sc && (sc.headlines || []).length ? `<div class="ti ${isNum(sc.pct) && sc.pct < 0 ? 'down' : 'up'}"><div class="r1"><span class="dt">Since ${fdw(sc.from)} close</span>` +
    `${isNum(sc.pct) && sc.state !== 'CLOSED' ? `<span class="mv ${cls(sc.pct)}">${pct(sc.pct)}</span><span class="mut">${sc.state === 'PRE' ? 'pre-market' : sc.state === 'REGULAR' ? 'trading now' : 'after hours'}</span>` : ''}<span class="tg">developing</span></div>` +
    `<div class="rs">What's in the news before the next close:</div><div class="hd">${sc.headlines.map(h => `<a href="${safeUrl(h.link)}" target="_blank" rel="noopener">${esc(h.title)} <span>${esc(h.pub || '')}</span></a>`).join('')}</div></div>` : '';
  $('tl').innerHTML = live + (rows.length ? rows.map(m => `<div class="ti ${m.pct >= 0 ? 'up' : 'down'} ${m.big ? 'big' : ''}" data-d="${esc(m.d)}">
    <div class="r1"><span class="dt">${fdw(m.d)}${m.d.slice(0, 4) !== (lastD || '').slice(0, 4) ? ', ' + m.d.slice(0, 4) : ''}</span><span class="mv ${cls(m.pct)}">${pct(m.pct)}</span>
      <span class="mut num">${usd(m.close)}</span>${isNum(m.vr) && m.vr >= 1.5 ? `<span class="chip info">${m.vr.toFixed(1)}x volume</span>` : ''}<span class="tg">${(m.tags || []).map(esc).join(' · ')}</span></div>
    ${m.ai ? `<div class="ai"><em>AI</em>${esc(m.ai)}${(m.ai_cites || []).filter(c => c.url).slice(0, 2).map(c => ` <a href="${safeUrl(c.url)}" target="_blank" rel="noopener" class="mut2">[source]</a>`).join('')}</div>` : ''}
    <div class="rs">${esc(m.reason)}${isNum(m.sec) && doc.bench && doc.bench.sec_name && !(m.reason || '').includes(doc.bench.sec_name) ? ` <span class="mut">· ${esc(doc.bench.sec_name)} ${pct(m.sec)}</span>` : ''}</div>
    ${(m.headlines || []).length ? `<div class="hd">${m.headlines.map(h => `<a href="${safeUrl(h.link)}" target="_blank" rel="noopener">${esc(h.title)} <span>${esc(h.pub || '')}</span></a>`).join('')}</div>` : ''}
  </div>`).join('') : '<div class="empty">No notable moves in this period.</div>');
}
function heatCells(doc) {
  // Consecutive sessions from the price history; reasons come from the timeline where we have one.
  const px = doc.px, n = px.d.length, by = {};
  (doc.moves || []).forEach(m => by[m.d] = m);
  const sd = (doc.next_day && doc.next_day.sd) || 0.02, out = [];
  for (let i = Math.max(1, n - 30); i < n; i++) {
    const r = px.c[i] / px.c[i - 1] - 1, m = by[px.d[i]];
    if (!isNum(r)) continue;
    const a = Math.min(1, Math.abs(r) / (2.5 * sd));
    const bg = r >= 0 ? `rgba(10,172,35,${0.1 + a * 0.55})` : `rgba(220,60,61,${0.1 + a * 0.55})`;
    out.push(`<div class="hc" style="background:${bg};color:${a > 0.65 ? '#fff' : 'var(--ink)'}" title="${esc(fdw(px.d[i]))} ${pct(r)}: ${esc(m ? (m.ai || m.reason || '') : '')}">${esc(fd(px.d[i]))}<b>${pct(r)}</b></div>`);
  }
  return out;
}

/* ---------------------------------------------------------------- earnings */
function renderEarnings(doc) {
  const el = $('earn'), ne = doc.next_earnings, E = (doc.earnings || []).filter(e => isNum(e.act) || isNum(e.est)).slice(-8);
  let h = '';
  if (ne) h += `<div class="nexte"><div><span>Next report</span><b>${fdw(ne.date)}</b><span>${esc(ne.when || '')}${ne.estimated ? ' · date estimated' : ''}</span></div>
    <div><span>EPS estimate</span><b>${usd(ne.eps)}</b><span>${isNum(ne.eps_lo) ? `${usd(ne.eps_lo)} – ${usd(ne.eps_hi)}` : ''}</span></div>
    <div><span>Revenue estimate</span><b>${big(ne.rev)}</b><span class="${cls(ne.rev_g)}">${isNum(ne.rev_g) ? pct(ne.rev_g, 0) + ' YoY' : ''}</span></div>
    <div><span>Expected move</span><b>${isNum(ne.implied_move) ? '±' + (ne.implied_move * 100).toFixed(1) + '%' : isNum(ne.hist_move) ? '±' + (ne.hist_move * 100).toFixed(1) + '%' : '–'}</b><span>${isNum(ne.implied_move) ? 'options-implied' : isNum(ne.hist_move) ? 'avg of last reports' : ''}</span></div></div>`;
  if (!E.length) { el.innerHTML = h + '<div class="empty">No earnings history.</div>'; return; }
  const W = Math.max(320, el.clientWidth || 600), H = 190, pL = 40, pR = 10, pT = 30, pB = 44;
  const vals = E.flatMap(e => [e.act, e.est]).filter(isNum); let lo = Math.min(0, ...vals), hi = Math.max(...vals); const pd2 = (hi - lo) * 0.12 || 0.1; hi += pd2; if (lo < 0) lo -= pd2;
  const X = i => pL + (i + 0.5) * (W - pL - pR) / E.length, Y = v => pT + (1 - (v - lo) / (hi - lo)) * (H - pT - pB);
  const st = niceStep((hi - lo) / 4); const tk = []; for (let v = Math.ceil(lo / st) * st; v <= hi; v += st) tk.push(v);
  const svg = `<svg width="100%" height="${H}" viewBox="0 0 ${W} ${H}">
    ${tk.map(v => `<line x1="${pL}" x2="${W - pR}" y1="${Y(v)}" y2="${Y(v)}" stroke="#eef0f3"/><text x="${pL - 6}" y="${Y(v) + 3.5}" text-anchor="end" font-size="10.5" fill="var(--mut2)">${v.toFixed(st < 1 ? 2 : 0)}</text>`).join('')}
    ${E.map((e, i) => { const beat = e.beat; const c = beat === false ? 'var(--bad)' : 'var(--good)';
      return `<g>${isNum(e.est) && isNum(e.act) ? `<line x1="${X(i)}" x2="${X(i)}" y1="${Y(e.est)}" y2="${Y(e.act)}" stroke="#c5cbd4" stroke-width="2"/>` : ''}
      ${isNum(e.est) ? `<circle cx="${X(i)}" cy="${Y(e.est)}" r="6" fill="#fff" stroke="#8a919c" stroke-width="2"/>` : ''}
      ${isNum(e.act) ? `<circle cx="${X(i)}" cy="${Y(e.act)}" r="6.5" fill="${c}" stroke="#fff" stroke-width="2"/>` : ''}
      <text x="${X(i)}" y="${pT - 14}" text-anchor="middle" font-size="10.5" font-weight="700" fill="${beat === false ? 'var(--bad-t)' : 'var(--good-t)'}">${beat == null ? '' : beat ? '▲ Beat' : '▼ Miss'}</text>
      <text x="${X(i)}" y="${pT - 2}" text-anchor="middle" font-size="10.5" fill="var(--ink2)">${isNum(e.sur) ? (e.sur > 0 ? '+' : '') + e.sur.toFixed(1) + '%' : ''}</text>
      <text x="${X(i)}" y="${H - pB + 16}" text-anchor="middle" font-size="10.5" fill="var(--mut)">${esc(fd(e.date))} ${esc(e.date.slice(2, 4))}</text>
      <text x="${X(i)}" y="${H - pB + 31}" text-anchor="middle" font-size="10.5" font-weight="600" fill="${isNum(e.react) ? (e.react >= 0 ? 'var(--good-t)' : 'var(--bad-t)') : 'var(--mut2)'}">${isNum(e.react) ? 'stock ' + pct(e.react) : ''}</text></g>`; }).join('')}
  </svg>`;
  const misses = E.filter(e => e.beat === false).length;
  h += `<div class="dleg" style="margin-bottom:4px"><span><i style="background:#fff;border:2px solid #8a919c;border-radius:50%"></i>Estimate</span><span><i style="background:var(--good);border-radius:50%"></i>Actual, beat</span><span><i style="background:var(--bad);border-radius:50%"></i>Actual, miss</span><span>${E.length - misses} beats, ${misses} misses in the last ${E.length} reports</span></div>${svg}`;
  h += `<div class="scroll"><table class="dt" style="margin-top:8px"><thead><tr><th>Report</th><th>EPS est.</th><th>EPS actual</th><th>Surprise</th><th>Stock that day</th><th>Next 5 days</th></tr></thead><tbody>` +
    [...E].reverse().map(e => `<tr class="${e.beat === false ? 'miss' : ''}"><td>${fd(e.date, true)} <span class="mut2">${esc(e.when || '')}</span></td><td>${usd(e.est)}</td><td><b>${usd(e.act)}</b></td>
      <td class="bm ${e.beat === false ? 'neg' : 'pos'}">${e.beat == null ? '–' : (e.beat ? 'Beat ' : 'Miss ') + (isNum(e.sur) ? (e.sur > 0 ? '+' : '') + e.sur.toFixed(1) + '%' : '')}</td>
      <td class="${cls(e.react)}">${pct(e.react)}</td><td class="${cls(e.react5)}">${pct(e.react5)}</td></tr>`).join('') + '</tbody></table></div>';
  el.innerHTML = h;
}

/* ---------------------------------------------------------------- financials */
const FIN = {v: 'q'};
function renderFin(doc) {
  const f = $('finf');
  f.innerHTML = [['q', 'Quarterly'], ['y', 'Annual'], ['e', 'Estimates']].map(([k, l]) => `<button class="${FIN.v === k ? 'on' : ''}" data-k="${k}">${l}</button>`).join('');
  f.querySelectorAll('button').forEach(b => b.onclick = () => { FIN.v = b.dataset.k; renderFin(doc); });
  const el = $('fin'), fin = doc.sector === 'Financials';
  const row = (l, a, fmt, c) => `<tr><td>${l}</td>${a.map(v => `<td class="${c ? cls(v) : ''}">${fmt(v)}</td>`).join('')}</tr>`;
  if (FIN.v === 'q') {
    const q = doc.quarters; if (!q) { el.innerHTML = '<div class="empty">No quarterly statements.</div>'; return; }
    el.innerHTML = `<div class="scroll"><table class="dt"><thead><tr><th>Quarter ending</th>${q.q.map(x => `<th>${esc(x)}</th>`).join('')}</tr></thead><tbody>
      ${row('Revenue', q.rev, big)}${row('Revenue growth YoY', q.rev_yoy, v => pct(v, 1), 1)}${row('Revenue growth QoQ', q.rev_qoq, v => pct(v, 1), 1)}
      ${row('Gross margin', q.gm, v => pct(v, 1, false))}${row('Operating income', q.op, big, 1)}${row('Operating margin', q.om, v => pct(v, 1, false))}
      ${row('Net income', q.ni, big, 1)}${row('Net margin', q.nm, v => pct(v, 1, false))}${row('EPS (diluted)', q.eps, v => usd(v))}
      ${fin ? '' : row('Operating cash flow', q.ocf, big, 1) + row('Capital spending', q.capex, big) + row('Free cash flow', q.fcf, big, 1) + row('FCF margin', q.fcfm, v => pct(v, 1, false), 1)}
      ${row('Buybacks', q.buyback, big)}${row('Cash & investments', q.cash, big)}${row('Total debt', q.debt, big)}
    </tbody></table></div><div class="note" style="margin-top:6px">Gross margin and FCF margin use the quarter's own revenue.${fin ? ' Cash-flow lines are hidden for financial companies, where they are not meaningful.' : ''}</div>`;
  } else if (FIN.v === 'y') {
    const y = doc.annual; if (!y) { el.innerHTML = '<div class="empty">No annual statements.</div>'; return; }
    el.innerHTML = `<div class="scroll"><table class="dt"><thead><tr><th>Fiscal year</th>${y.y.map(x => `<th>${esc(x)}</th>`).join('')}</tr></thead><tbody>
      ${row('Revenue', y.rev, big)}${row('Revenue growth', y.rev_g, v => pct(v, 1), 1)}${row('Operating income', y.op, big, 1)}${row('Net income', y.ni, big, 1)}${row('EPS (diluted)', y.eps, v => usd(v))}${fin ? '' : row('Free cash flow', y.fcf, big, 1)}
    </tbody></table></div>`;
  } else {
    const e = doc.estimates || {}; const ks = ['0q', '+1q', '0y', '+1y'].filter(k => e[k]);
    if (!ks.length) { el.innerHTML = '<div class="empty">No estimates.</div>'; return; }
    el.innerHTML = `<div class="scroll"><table class="dt"><thead><tr><th></th>${ks.map(k => `<th>${esc(e[k].label)}</th>`).join('')}</tr></thead><tbody>
      ${row('EPS estimate', ks.map(k => e[k].eps), v => usd(v))}${row('EPS a year ago', ks.map(k => e[k].eps_ago), v => usd(v))}${row('EPS growth', ks.map(k => e[k].eps_g), v => pct(v, 0), 1)}
      ${row('Revenue estimate', ks.map(k => e[k].rev), big)}${row('Revenue growth', ks.map(k => e[k].rev_g), v => pct(v, 0), 1)}
      ${row('EPS estimate change, 30 days', ks.map(k => e[k].rev30), v => pct(v, 1), 1)}${row('EPS estimate change, 90 days', ks.map(k => e[k].rev90), v => pct(v, 1), 1)}
      ${row('Analysts raising / cutting (30d)', ks.map(k => isNum(e[k].up30) ? `${e[k].up30} / ${e[k].down30}` : null), v => v == null ? '–' : esc(v))}${row('Analysts', ks.map(k => e[k].n), v => isNum(v) ? v.toFixed(0) : '–')}
    </tbody></table></div><div class="note" style="margin-top:6px">Rising estimates usually come before rising prices; cuts are a warning even when the stock looks cheap.</div>`;
  }
}

/* ---------------------------------------------------------------- sidebar */
function renderCats(doc) {
  const c = (doc.catalysts || []).filter(e => e.impact !== 'low' || e.sessions <= 15);
  $('cats').innerHTML = c.length ? c.map(evRow).join('') : '<div class="empty">No scheduled events found.</div>';
}
function renderLevels(doc) {
  const lv = doc.levels; if (!lv || !lv.price) { $('lvls').innerHTML = '<div class="empty">Not enough history.</div>'; return; }
  const rows = [...(lv.resistances || []).slice(0, 3).reverse().map(x => ({...x, side: 'res'})), {cur: true, price: lv.price}, ...(lv.supports || []).slice(0, 5).map(x => ({...x, side: 'sup'}))];
  $('lvls').innerHTML = `<table class="lvls">${rows.map(r => r.cur ? `<tr class="cur"><td>Now</td><td class="r">${usd(r.price)}</td><td></td><td class="r"></td></tr>` :
    `<tr><td><span class="chip ${r.side === 'res' ? 'info' : 'acc'}">${r.side === 'res' ? 'Resistance' : 'Support'}</span><div class="mut" style="font-size:11.5px;margin-top:2px">${esc((r.why || []).slice(0, 3).join(' + '))}</div></td>
     <td class="r"><b>${usd(r.price)}</b></td><td class="r ${cls(r.dist)}">${pct(r.dist)}</td><td class="r" title="Chance of trading there within 10 sessions">${pct(r.p10, 0, false)}</td></tr>`).join('')}</table>
    <div class="note" style="margin-top:8px">Last column: chance of trading at that level within 2 weeks at normal volatility. RSI ${num(lv.rsi14, 0)} &middot; ${pct(lv.vs_ma && lv.vs_ma['50'], 0)} vs 50-day &middot; ${pct(lv.vs_ma && lv.vs_ma['200'], 0)} vs 200-day &middot; ${pct(lv.from_high, 0)} from 52-week high &middot; average daily range ${pct(lv.atr_pct, 1, false)}</div>`;
}
function renderAnalysts(doc) {
  const a = doc.analysts || {}, el = $('ana'), p = doc.quote.price;
  if (!isNum(a.mean)) { el.innerHTML = '<div class="empty">No analyst coverage.</div>'; return; }
  const lo = Math.min(a.low, p), hi = Math.max(a.high, p), P = v => ((v - lo) / ((hi - lo) || 1) * 100).toFixed(2) + '%';
  const d = a.dist || {}, tot = ['strongBuy', 'buy', 'hold', 'sell', 'strongSell'].reduce((s, k) => s + (d[k] || 0), 0);
  const DC = {strongBuy: ['Strong buy', '#1b64be'], buy: ['Buy', '#84b9f3'], hold: ['Hold', '#c5cbd4'], sell: ['Sell', '#f18a59'], strongSell: ['Strong sell', '#dc3c3d']};
  const l30 = a.last30 || {};
  el.innerHTML = `<div style="display:flex;justify-content:space-between;align-items:baseline"><div><span class="mut">Average target</span> <b style="font-size:18px">${usd(a.mean)}</b> <b class="${cls(a.upside)}">${pct(a.upside, 1)}</b></div><span class="mut">${num(a.n, 0)} analysts</span></div>
    <div class="rng"><div class="tr"></div>
      <div class="mk" style="left:${P(a.low)};background:#8a919c"></div><div class="mk" style="left:${P(a.high)};background:#8a919c"></div>
      <div class="mk" style="left:${P(a.mean)};background:var(--accent);width:3px"></div><div class="mk" style="left:${P(p)};background:var(--ink);height:28px;top:9px"></div>
      <div class="lab mut" style="left:${P(a.low)};top:36px">Low ${usd(a.low, 0)}</div><div class="lab mut" style="left:${P(a.high)};top:36px">High ${usd(a.high, 0)}</div>
      <div class="lab" style="left:${P(p)};top:-4px;font-weight:700">Now ${usd(p, 0)}</div></div>
    <div style="height:10px"></div>
    ${tot ? `<div class="mut" style="font-size:12px">Ratings (${tot})${a.rating ? ' &middot; consensus: ' + esc(a.rating) : ''}</div><div class="dist">${Object.keys(DC).filter(k => d[k]).map(k => `<i style="width:${d[k] / tot * 100}%;background:${DC[k][1]}" title="${DC[k][0]}: ${d[k]}"></i>`).join('')}</div>
      <div class="dleg">${Object.keys(DC).map(k => `<span><i style="background:${DC[k][1]}"></i>${DC[k][0]} ${d[k] || 0}</span>`).join('')}</div>` : ''}
    ${l30.n ? `<div class="box">Last 30 days: <b>${l30.n}</b> actions &middot; ${l30.up} upgrades, ${l30.down} downgrades &middot; targets raised ${l30.raised}, cut ${l30.cut}</div>` : ''}
    <div class="acts" style="margin-top:8px">${(a.actions || []).slice(0, 12).map(x => `<div><span><b>${esc(x.firm)}</b> <span class="mut">${esc(actionText(x))}</span></span><span>${x.pt ? usd(x.pt, 0) : ''}${x.prior && x.pt && x.prior !== x.pt ? ` <span class="${cls(x.pt - x.prior)}">${x.pt > x.prior ? '▲' : '▼'}</span>` : ''}<br><span class="mut2" style="font-size:11px">${fd(x.date, true)}</span></span></div>`).join('')}</div>`;
}
function actionText(x) {
  const a = (x.action || '').toLowerCase();
  if (a === 'up') return `upgrade to ${x.to}`; if (a === 'down') return `downgrade to ${x.to}`; if (a === 'init') return `initiated, ${x.to}`;
  return `${x.to || ''}${x.pt && x.prior && x.pt !== x.prior ? (x.pt > x.prior ? ', raised target' : ', cut target') : ''}`;
}
function renderScore(doc) {
  $('score').innerHTML = (doc.scorecard || []).map(s => `<div><i class="${esc(s.status)}">${s.status === 'good' ? '✓' : s.status === 'bad' ? '✕' : s.status === 'ok' ? '–' : '?'}</i><span>${esc(s.label)}<small>${esc(s.note)}</small></span><b class="num">${esc(s.value)}</b></div>`).join('');
}
function renderStats(doc) {
  const s = doc.stats || {}, q = doc.quote || {};
  const L = [['Market cap', big(s.mcap)], ['P/E (trailing)', num(s.pe)], ['P/E (forward)', num(s.fwd_pe)], ['PEG', num(s.peg, 2)], ['Price / sales', num(s.ps)], ['EV / EBITDA', num(s.ev_ebitda)],
    ['EPS (12m)', usd(s.eps)], ['EPS (next 12m est.)', usd(s.fwd_eps)], ['Revenue (12m)', big(s.rev_ttm)], ['Revenue growth', pct(s.rev_g)], ['Gross margin', pct(s.gm, 1, false)], ['Operating margin', pct(s.om, 1, false)],
    ['Net margin', pct(s.nm, 1, false)], ['Return on equity', pct(s.roe, 1, false)], ['Free cash flow (12m)', big(s.fcf_ttm)], ['FCF yield', pct(s.fcf_yield, 1, false)], ['Cash', big(s.cash)], ['Debt', big(s.debt)],
    ['Debt / equity', isNum(s.de) ? (s.de / 100).toFixed(2) + 'x' : '–'], ['Current ratio', num(s.cur_ratio, 2)], ['Dividend yield', pct(s.div_yield, 2, false)], ['Beta', num(s.beta, 2)],
    ['Short % of float', pct(s.short_float, 1, false)], ['Institutions own', pct(s.inst, 0, false)], ['52-week range', `${usd(q.lo52, 0)} – ${usd(q.hi52, 0)}`], ['Avg volume', isNum(s.avg_vol) ? (s.avg_vol / 1e6).toFixed(1) + 'M' : '–']];
  $('stats').innerHTML = L.map(([k, v]) => `<div><span>${k}</span><span>${v}</span></div>`).join('');
}
function renderNews(doc) {
  const n = doc.news || [];
  $('news').innerHTML = n.length ? n.map(x => `<a href="${safeUrl(x.link)}" target="_blank" rel="noopener">${esc(x.title)}<span>${esc(x.pub || '')}${x.time ? ' · ' + esc(new Date(x.time * 1000).toLocaleString([], {month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit'})) : ''}</span></a>`).join('') : '<div class="empty">No recent headlines.</div>';
}

/* ================================================================== light markdown (escaped first) */
function md(text, citations) {
  const lines = esc(text || '').split(/\n/);
  let html = '', inList = false;
  const inline = s => s.replace(/\*\*(.+?)\*\*/g, '<b>$1</b>').replace(/(^|[^*])\*([^*\n]+)\*/g, '$1<i>$2</i>')
    .replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g, '<a href="$2" target="_blank" rel="noopener">$1</a>')
    .replace(/\[(\d{1,2})\]/g, (m, k) => { const c = (citations || [])[+k - 1]; return c && c.url ? `<a href="${safeUrl(c.url)}" target="_blank" rel="noopener"><sup>${k}</sup></a>` : ''; });
  for (const raw of lines) {
    const l = raw.trim();
    const li = l.match(/^([-*•]|\d+[.)])\s+(.*)$/);
    if (li) { if (!inList) { html += '<ul>'; inList = true; } html += `<li>${inline(li[2])}</li>`; continue; }
    if (inList) { html += '</ul>'; inList = false; }
    if (!l) continue;
    const hd = l.match(/^#{1,4}\s+(.*)$/);
    html += hd ? `<p><b>${inline(hd[1])}</b></p>` : `<p>${inline(l)}</p>`;
  }
  return html + (inList ? '</ul>' : '');
}

/* ================================================================== CHAT */
const CHAT = {doc: null, hist: {}, busy: false};
const CFG_KEY = 'srd.chat.v1';
const cfg = () => { try { return JSON.parse(localStorage.getItem(CFG_KEY)) || {}; } catch (e) { return {}; } };
const PROVIDERS = {
  perplexity: {label: 'Perplexity (Sonar, live web search)', models: ['sonar-pro', 'sonar', 'sonar-reasoning-pro'], keyHint: 'pplx-...', keyUrl: 'https://www.perplexity.ai/account/api/keys'},
  anthropic: {label: 'Claude (Anthropic, with web search)', models: ['claude-opus-5-5', 'claude-sonnet-5-5'], keyHint: 'sk-ant-...', keyUrl: 'https://platform.claude.com/settings/keys'},
};
function setChat(doc) {
  CHAT.doc = doc;
  $('fab').style.display = '';
  $('fabt').textContent = doc ? `Ask about ${doc.t}` : 'Ask: what should I buy?';
  if ($('drawer').classList.contains('open')) drawChat();
}
function suggestions() {
  const d = CHAT.doc;
  if (!d) return ['Which stocks are good to buy right now?', 'Where should I place limit orders this week?', 'What market events are coming up?', 'Which stocks missed earnings?'];
  return [`Where will ${d.t} likely trade tomorrow?`, `Should I buy ${d.t} now or place a limit order?`, `What could move ${d.t} this week?`, `How did the last earnings go?`, `Why did ${d.t} move recently?`, `Is ${d.t} cheap?`];
}
function drawChat() {
  const c = cfg(), d = CHAT.doc, key = d ? d.t : '_home', hist = CHAT.hist[key] || (CHAT.hist[key] = []);
  const live = !!c.key;
  const dr = $('drawer');
  dr.innerHTML = `<header><b>${d ? `Ask about ${esc(d.t)}` : 'Ask the research desk'}</b><button class="btn" id="cfgb" style="padding:4px 9px;font-size:12px">${live ? '⚙ ' + esc(c.provider === 'anthropic' ? 'Claude' : 'Perplexity') : '⚙ Connect AI'}</button><button class="x" id="cx" aria-label="Close">×</button></header>
    <div class="cfg" id="cfg"><div><b>Live AI answers (optional)</b>. Without a key, answers come from this page's data. Your key is stored only in this browser (localStorage) and sent only to the provider you pick.</div>
      <div class="r"><select id="cp">${Object.entries(PROVIDERS).map(([k, p]) => `<option value="${k}" ${c.provider === k ? 'selected' : ''}>${esc(p.label)}</option>`).join('')}</select></div>
      <div class="r"><select id="cm"></select><input id="ck" type="password" placeholder="API key" value="${esc(c.key || '')}" autocomplete="off"></div>
      <div class="r"><button class="btn pri" id="cs">Save</button><button class="btn" id="cc">Remove key</button><a id="kl" target="_blank" rel="noopener" style="margin-left:auto;font-size:12px">Get a key</a></div></div>
    <div class="mode">${live ? `Live: ${esc(c.model)} with web search, plus this page's data.` : `Offline: answers from this page's data. <a id="cfgl">Connect Perplexity or Claude</a> for open questions and live news.`}</div>
    <div class="msgs" id="msgs">${hist.length ? '' : `<div class="msg a"><p>${d ? `Ask anything about <b>${esc(d.name)}</b>: tomorrow's likely range, whether to buy now or set a limit order, what moved it, earnings, valuation.` : 'Ask which stocks look best to buy now, where to place limit orders, or what events are coming up.'}</p></div>`}</div>
    <div class="qs" id="qs">${suggestions().map(s => `<button>${esc(s)}</button>`).join('')}</div>
    <div class="compose"><textarea id="ci" rows="1" placeholder="Ask a question…"></textarea><button class="btn pri" id="csend">Send</button></div>`;
  const msgs = $('msgs');
  hist.forEach(m => msgs.insertAdjacentHTML('beforeend', bubble(m)));
  msgs.scrollTop = msgs.scrollHeight;
  const fillModels = () => { const p = PROVIDERS[$('cp').value]; $('cm').innerHTML = p.models.map(m => `<option ${c.model === m ? 'selected' : ''}>${m}</option>`).join(''); $('ck').placeholder = p.keyHint; $('kl').href = p.keyUrl; };
  fillModels(); $('cp').onchange = fillModels;
  const tog = () => $('cfg').classList.toggle('open');
  $('cfgb').onclick = tog; if ($('cfgl')) $('cfgl').onclick = tog;
  $('cs').onclick = () => { localStorage.setItem(CFG_KEY, JSON.stringify({provider: $('cp').value, model: $('cm').value, key: $('ck').value.trim()})); drawChat(); };
  $('cc').onclick = () => { localStorage.removeItem(CFG_KEY); drawChat(); };
  $('cx').onclick = () => dr.classList.remove('open');
  $('qs').querySelectorAll('button').forEach(b => b.onclick = () => ask(b.textContent));
  const ci = $('ci');
  ci.addEventListener('keydown', e => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); ask(ci.value); } });
  ci.addEventListener('input', () => { ci.style.height = 'auto'; ci.style.height = Math.min(140, ci.scrollHeight) + 'px'; });
  $('csend').onclick = () => ask(ci.value);
  ci.focus();
}
function bubble(m) {
  if (m.role === 'user') return `<div class="msg u">${esc(m.text)}</div>`;
  const src = (m.cites || []).filter(c => c.url).slice(0, 6);
  return `<div class="msg a">${m.html || md(m.text, m.cites)}${src.length ? `<div class="src">${src.map((c, i) => `<a href="${safeUrl(c.url)}" target="_blank" rel="noopener">[${i + 1}] ${esc(c.title || c.url)}</a>`).join('')}</div>` : ''}${m.by ? `<div class="by">${esc(m.by)}</div>` : ''}</div>`;
}
async function ask(text) {
  text = (text || '').trim(); if (!text || CHAT.busy) return;
  const d = CHAT.doc, key = d ? d.t : '_home', hist = CHAT.hist[key];
  hist.push({role: 'user', text});
  const msgs = $('msgs');
  msgs.insertAdjacentHTML('beforeend', bubble(hist[hist.length - 1]));
  $('ci').value = '';
  const c = cfg();
  if (!c.key) {
    const html = offline(text, d);
    hist.push({role: 'assistant', html, text: '', by: 'From this page\'s data (offline mode)'});
    msgs.insertAdjacentHTML('beforeend', bubble(hist[hist.length - 1])); msgs.scrollTop = msgs.scrollHeight; return;
  }
  CHAT.busy = true;
  msgs.insertAdjacentHTML('beforeend', `<div class="typing" id="typing">${c.provider === 'anthropic' ? 'Claude is' : 'Perplexity is'} reading the data and searching the web…</div>`);
  msgs.scrollTop = msgs.scrollHeight;
  try {
    const r = await (c.provider === 'anthropic' ? askClaude : askPerplexity)(c, systemPrompt(d), hist);
    hist.push({role: 'assistant', text: r.text, cites: r.cites, by: c.model});
  } catch (e) {
    hist.push({role: 'assistant', html: `<p class="neg">${esc(e.message || String(e))}</p><p class="mut">Check the API key in ⚙ settings. Offline answer below:</p>` + offline(text, d), by: 'error'});
  }
  CHAT.busy = false;
  const ty = $('typing'); if (ty) ty.remove();
  msgs.insertAdjacentHTML('beforeend', bubble(hist[hist.length - 1])); msgs.scrollTop = msgs.scrollHeight;
}

function compactDoc(d) {
  const pick = (o, ks) => Object.fromEntries(ks.filter(k => o && o[k] != null).map(k => [k, o[k]]));
  return {
    ticker: d.t, name: d.name, sector: d.sector, industry: d.industry, data_as_of: d.generated, quote: d.quote,
    trade_plan: pick(d.plan, ['verdict', 'headline', 'orders', 'good_till', 'stop', 'targets', 'last_week', 'reasons', 'tomorrow', 'week', 'risk', 'vol']),
    highlights: (d.flags || []).map(f => `${f.lvl}: ${f.text}`),
    levels: pick(d.levels, ['price', 'ma', 'vs_ma', 'rsi14', 'hi52', 'lo52', 'from_high', 'ret', 'ytd', 'atr_pct', 'vol_used', 'vol_source', 'supports', 'resistances', 'ranges']),
    next_day_base_rates: d.next_day, event_day_moves: d.event_stats, options: d.options,
    upcoming_events: (d.catalysts || []).map(c => pick(c, ['date', 'title', 'detail', 'stock_note', 'move', 'move_src', 'impact'])),
    recent_moves: (d.moves || []).slice(-25).map(m => ({date: m.d, pct: m.pct, close: m.close, reason: m.reason, ai: m.ai, spy: m.spy, headlines: (m.headlines || []).map(h => h.title)})),
    earnings_history: (d.earnings || []).slice(-8), next_earnings: d.next_earnings, estimates: d.estimates,
    quarters: d.quarters && pick(d.quarters, ['q', 'rev', 'rev_yoy', 'gm', 'om', 'nm', 'eps', 'fcf', 'fcfm']), annual: d.annual,
    analysts: d.analysts && {...pick(d.analysts, ['mean', 'median', 'high', 'low', 'n', 'upside', 'rating', 'dist', 'last30']), recent_actions: (d.analysts.actions || []).slice(0, 10)},
    key_stats: d.stats, scorecard: (d.scorecard || []).map(s => `${s.label}: ${s.value} (${s.status})`), screener: d.screener,
    headlines: (d.news || []).map(n => n.title), market_backdrop: D.macro && D.macro.notes.map(n => n.text),
  };
}
function compactHome() {
  return {data_as_of: D.generated, market_backdrop: D.macro && D.macro.notes.map(n => n.text),
    macro: D.macro && D.macro.tiles.map(t => ({label: t.label, last: t.last, d1: t.d1, m1: t.m1})), upcoming_events: D.events,
    stocks: ALL.filter(r => PAGES[r.ticker]).map(r => ({t: r.ticker, name: r.name, price: r.price, today: r.chg, d5: r.r5, buy_score: r.buy_score, signal: r.signal, plan: r.plan_v,
      plan_note: r.plan_h, limit: r.plan_lp, limit_vs_now: r.plan_lpd, fill_odds_2w: r.plan_f10, analyst_upside: r.upside, rev_yoy: r.q_rev_yoy, last_eps_surprise: r.surprise_last, fwd_pe: r.fwd_pe, next_earnings: r.next_earnings}))};
}
function systemPrompt(d) {
  const ctx = JSON.stringify(d ? compactDoc(d) : compactHome());
  return `You are the research assistant inside "Stock Research Desk", a portal for long-term investors who want to know WHAT to buy and AT WHAT PRICE: buy now, or place a limit order lower, given last week's events and the events coming up.
Today is ${new Date().toDateString()}. Below is the portal's data snapshot (JSON) ${d ? `for ${d.t}` : 'for every covered stock'}. Treat it as your primary source and quote its numbers. Use web search for anything newer than the snapshot or not in it (breaking news, guidance, macro), and say when you did.
How to answer:
- Lead with the answer in one sentence, then 3-6 short bullets with specific numbers (prices, % moves, dates). Under 220 words unless asked for more.
- For "tomorrow / next days" questions: give a probabilistic view, never a certainty. Use the expected ranges, base rates, options-implied moves and scheduled events in the data; name the levels that matter (supports/resistances) and what would change the picture.
- For "buy now or wait / entry" questions: give concrete limit prices from the plan's levels, how much of the position at each, fill odds, how long to keep orders open, and the price at which to reassess.
- Highlight risks plainly (EPS misses, estimate cuts, downtrends, event risk).
- You are a research aid, not a licensed adviser: no guarantees; mention this at most once, briefly.
DATA:
${ctx}`;
}
async function askPerplexity(c, system, hist) {
  const msgs = [{role: 'system', content: system}];
  hist.forEach(m => { if (m.role === 'user') msgs.push({role: 'user', content: m.text}); else if (m.text) msgs.push({role: 'assistant', content: m.text}); });
  // Perplexity requires alternating turns after the system message: merge consecutive same-role messages.
  const merged = [msgs[0]]; msgs.slice(1).forEach(m => { const last = merged[merged.length - 1]; if (last.role === m.role) last.content += '\n\n' + m.content; else merged.push({...m}); });
  if (merged[1] && merged[1].role === 'assistant') merged.splice(1, 1);
  const r = await fetch('https://api.perplexity.ai/chat/completions', {method: 'POST', headers: {'Authorization': `Bearer ${c.key}`, 'Content-Type': 'application/json'},
    body: JSON.stringify({model: c.model || 'sonar-pro', messages: merged, max_tokens: 1200})});
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(`Perplexity error ${r.status}: ${(j.error && (j.error.message || j.error.type)) || r.statusText}`);
  let text = (j.choices && j.choices[0] && j.choices[0].message && j.choices[0].message.content) || '';
  text = text.replace(/<think>[\s\S]*?<\/think>/g, '').trim();
  const cites = (j.search_results || []).map(s => ({title: s.title, url: s.url}));
  return {text, cites: cites.length ? cites : (j.citations || []).map(u => ({url: u}))};
}
async function askClaude(c, system, hist) {
  const messages = [];
  hist.forEach(m => { if (m.role === 'user') messages.push({role: 'user', content: m.text}); else if (m.text) messages.push({role: 'assistant', content: m.text}); });
  while (messages.length && messages[0].role !== 'user') messages.shift();
  const body = {model: c.model || 'claude-opus-5-5', max_tokens: 4000, system, messages,
    tools: [{type: 'web_search_20260318', name: 'web_search', max_uses: 4}], output_config: {effort: 'low'}, fallbacks: 'default'};
  const headers = {'content-type': 'application/json', 'x-api-key': c.key, 'anthropic-version': '2026-10-21',
    'anthropic-dangerous-direct-browser-access': 'true', 'anthropic-beta': 'server-side-fallback-2026-07-01'};
  let text = '', cites = [], j;
  for (let turn = 0; turn < 4; turn++) {   // resume server-side tool loops that pause
    const r = await fetch('https://api.anthropic.com/v1/messages', {method: 'POST', headers, body: JSON.stringify(body)});
    j = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(`Claude error ${r.status}: ${(j.error && j.error.message) || r.statusText}`);
    for (const b of j.content || []) {
      if (b.type === 'text') { text += b.text; (b.citations || []).forEach(ci => { if (ci.url && !cites.some(x => x.url === ci.url)) cites.push({title: ci.title, url: ci.url}); }); }
    }
    if (j.stop_reason !== 'pause_turn') break;
    body.messages = [...body.messages, {role: 'assistant', content: j.content}];
  }
  if (j && j.stop_reason === 'refusal') throw new Error('Claude declined to answer this question.');
  return {text: text.trim() || '(no answer)', cites};
}

/* ---------------------------------------------------------------- offline answers from the page's data */
function offline(q, d) {
  const s = q.toLowerCase();
  if (!d) return offlineHome(s);
  const p = d.plan || {}, lv = d.levels || {}, t = d.t;
  const has = (...w) => w.some(x => s.includes(x));
  const out = [];
  const planHtml = () => `<p><b>${esc(p.verdict)}:</b> ${esc(p.headline)}</p><ul>${(p.orders || []).map(o => `<li>${esc(o.label)}: ${o.type === 'market' ? 'buy now ~' + usd(o.price) : `limit <b>${usd(o.price)}</b> (${pct(o.dist)}), ${o.alloc}% of the position, ${pct(o.fill10, 0, false)} fill odds in 2 weeks`}${(o.why || []).length ? ` <span class="mut">(${esc(o.why.slice(0, 2).join(' + '))})</span>` : ''}</li>`).join('')}</ul>` +
    `<p>Keep orders open until ${fdw(p.good_till)}. ${p.stop ? esc(p.stop.text) : ''}</p>`;
  if (has('tomorrow', 'next day', 'tmrw', 'today', 'next session', 'monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'this week', 'next week', 'perform', 'go up', 'go down', 'predict', 'forecast', 'lower', 'higher')) {
    const tm = p.tomorrow || {};
    out.push(`<p>Nobody can call a single day, but the data gives the odds. A normal next session for ${esc(t)} is <b>${usd(tm.lo)} to ${usd(tm.hi)}</b> (±${isNum(tm.pct) ? (tm.pct * 100).toFixed(1) : '–'}%).</p><ul>`);
    if (tm.event) out.push(`<li>${esc(tm.event)}</li>`);
    if (tm.text) out.push(`<li>${esc(tm.text)}</li>`);
    if (p.week && p.week.range) out.push(`<li>This week's normal range is ${usd(p.week.range.lo)} to ${usd(p.week.range.hi)}${isNum(p.week.move) ? `; options price ±${(p.week.move * 100).toFixed(1)}% by ${fdw(p.week.exp)}` : ''}.</li>`);
    (p.next_events || []).slice(0, 3).forEach(e => out.push(`<li>${fdw(e.date)}: ${esc(e.title)}${e.stock_note ? ` (${esc(e.stock_note)})` : ''}</li>`));
    if (lv.supports && lv.supports[0]) out.push(`<li>First support ${usd(lv.supports[0].price)} (${pct(lv.supports[0].dist)}); first resistance ${lv.resistances && lv.resistances[0] ? usd(lv.resistances[0].price) : '–'}.</li>`);
    out.push(`<li>Momentum: ${pct(lv.ret && lv.ret['5d'])} over 5 sessions, RSI ${num(lv.rsi14, 0)}.</li></ul>`);
    out.push(planHtml());
  } else if (has('buy', 'entry', 'limit', 'enter', 'wait', 'order', 'price to', 'good price', 'invest', 'dip')) {
    out.push(planHtml()); out.push(`<ul>${[p.last_week && p.last_week.text, ...(p.reasons || [])].filter(Boolean).map(r => `<li>${esc(r)}</li>`).join('')}</ul>`);
  } else if (has('earning', 'eps', 'beat', 'miss', 'report', 'guidance', 'quarter')) {
    const E = (d.earnings || []).slice(-4).reverse();
    out.push(`<ul>${E.map(e => `<li>${fd(e.date, true)}: EPS ${usd(e.act)} vs ${usd(e.est)} est. <b class="${e.beat ? 'pos' : 'neg'}">${e.beat ? 'beat' : 'miss'} ${isNum(e.sur) ? e.sur.toFixed(1) + '%' : ''}</b>, stock ${pct(e.react)} that day</li>`).join('')}</ul>`);
    const ne = d.next_earnings; if (ne) out.push(`<p>Next report ${fdw(ne.date)}: EPS estimate ${usd(ne.eps)}, revenue ${big(ne.rev)} (${pct(ne.rev_g, 0)} YoY). Expected move ±${isNum(ne.implied_move || ne.hist_move) ? ((ne.implied_move || ne.hist_move) * 100).toFixed(1) : '–'}%.</p>`);
    (d.flags || []).filter(f => f.area === 'earnings').forEach(f => out.push(`<p>${esc(f.text)}</p>`));
  } else if (has('event', 'catalyst', 'coming', 'upcoming', 'fed', 'cpi', 'calendar', 'move it')) {
    out.push(`<ul>${(d.catalysts || []).slice(0, 8).map(e => `<li>${fdw(e.date)}: <b>${esc(e.title)}</b>${isNum(e.move) ? ` (±${(e.move * 100).toFixed(1)}% ${e.move_src === 'options' ? 'options-implied' : 'typical'})` : ''}. ${esc(e.stock_note || e.detail || '')}</li>`).join('')}</ul>`);
  } else if (has('why', 'fell', 'drop', 'rose', 'jump', 'moved', 'happen', 'news', 'down', 'up')) {
    out.push(`<ul>${(d.moves || []).slice(-6).reverse().map(m => `<li>${fdw(m.d)} <b class="${cls(m.pct)}">${pct(m.pct)}</b>: ${esc(m.ai || m.reason)}</li>`).join('')}</ul>`);
    if ((d.news || []).length) out.push(`<p class="mut">Latest headline: ${esc(d.news[0].title)}</p>`);
  } else if (has('cheap', 'valu', 'p/e', 'pe ', 'expensive', 'worth', 'overvalued', 'undervalued')) {
    const st = d.stats || {}; const sc = (d.scorecard || []).find(x => x.key === 'value');
    out.push(`<p>Forward P/E ${num(st.fwd_pe)} (trailing ${num(st.pe)}), PEG ${num(st.peg, 2)}, FCF yield ${pct(st.fcf_yield, 1, false)}. ${sc ? esc(sc.note) : ''}</p><p>Analysts' average target ${usd(d.analysts && d.analysts.mean)} (${pct(d.analysts && d.analysts.upside)}).</p>`);
  } else if (has('risk', 'worry', 'bad', 'concern', 'red flag')) {
    const f = (d.flags || []).filter(x => x.lvl === 'bad' || x.lvl === 'warn');
    out.push(f.length ? `<ul>${f.map(x => `<li>${esc(x.text)}</li>`).join('')}</ul>` : '<p>No major red flags in the data.</p>');
  } else if (has('analyst', 'target', 'rating', 'upgrade', 'downgrade')) {
    const a = d.analysts || {};
    out.push(`<p>${num(a.n, 0)} analysts, average target ${usd(a.mean)} (${pct(a.upside)}), range ${usd(a.low)} to ${usd(a.high)}. Consensus: ${esc(a.rating || a.rec_key || '–')}.</p><ul>${(a.actions || []).slice(0, 5).map(x => `<li>${fd(x.date, true)} ${esc(x.firm)}: ${esc(actionText(x))}${x.pt ? ' ' + usd(x.pt, 0) : ''}</li>`).join('')}</ul>`);
  } else {
    out.push(`<p>${esc(t)} at ${usd(d.quote.price)}: <b>${esc(p.verdict)}</b>. ${esc(p.headline)}</p><ul>${(d.flags || []).slice(0, 4).map(f => `<li>${esc(f.text)}</li>`).join('')}</ul><p class="mut">For open-ended questions and live news, connect Perplexity or Claude with ⚙.</p>`);
  }
  return out.join('');
}
function offlineHome(s) {
  const plans = ALL.filter(r => PAGES[r.ticker] && r.plan_v);
  const has = (...w) => w.some(x => s.includes(x));
  if (has('event', 'coming', 'calendar', 'fed', 'cpi', 'week'))
    return `<ul>${(D.events || []).map(e => `<li>${fdw(e.date)}: <b>${esc(e.title)}</b>. ${esc(e.detail || '')}</li>`).join('')}</ul>`;
  if (has('miss'))
    return `<ul>${ALL.filter(r => isNum(r.surprise_last) && r.surprise_last < 0).map(r => `<li><a href="#/s/${esc(r.ticker)}">${esc(r.ticker)}</a> missed by ${pct(r.surprise_last)}</li>`).join('') || '<li>None of the covered stocks missed in their latest report.</li>'}</ul>`;
  if (has('limit', 'order', 'wait'))
    return `<ul>${plans.filter(r => isNum(r.plan_lp)).sort((a, b) => b.buy_score - a.buy_score).slice(0, 10).map(r => `<li><a href="#/s/${esc(r.ticker)}">${esc(r.ticker)}</a> (${esc(r.plan_v)}): limit ${usd(r.plan_lp)} (${pct(r.plan_lpd)}), ${pct(r.plan_f10, 0, false)} fill odds in 2 weeks</li>`).join('')}</ul>`;
  const top = plans.filter(r => r.plan_v === 'BUY NOW' || r.plan_v === 'SCALE IN').sort((a, b) => b.buy_score - a.buy_score).slice(0, 8);
  return `<p>Highest-scoring stocks whose plan says buy now or scale in:</p><ul>${top.map(r => `<li><a href="#/s/${esc(r.ticker)}">${esc(r.ticker)}</a> ${usd(r.price)}, Buy Score ${num(r.buy_score, 0)}, ${esc(r.plan_v)}${isNum(r.plan_lp) ? `, add at ${usd(r.plan_lp)}` : ''}</li>`).join('') || '<li>None right now.</li>'}</ul><p class="mut">Connect Perplexity or Claude with ⚙ for open-ended questions.</p>`;
}

/* ================================================================== router */
function route() {
  const m = location.hash.match(/^#\/s\/([A-Za-z0-9.\-]+)/);
  if (m) stock(m[1]); else home();
}
$('fab').onclick = () => { const dr = $('drawer'); dr.classList.add('open'); drawChat(); };
let rz; window.addEventListener('resize', () => { clearTimeout(rz); rz = setTimeout(() => { const t = (location.hash.match(/^#\/s\/(.+)/) || [])[1]; if (t && STOCKS[t.toUpperCase()]) { drawChart(STOCKS[t.toUpperCase()]); renderEarnings(STOCKS[t.toUpperCase()]); } }, 150); });
window.addEventListener('hashchange', route);
fresh(); setInterval(fresh, 60000); setupSearch(); route();
setTimeout(() => { if (!document.hidden && !$('drawer').classList.contains('open')) location.reload(); }, 30 * 60000);
})();
