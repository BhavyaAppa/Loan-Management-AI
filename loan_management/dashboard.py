"""
dashboard.py – Self-contained HTML dashboard for the Loan Management AI.

No build step, no external assets, no framework. It talks to the same REST API
(`/api/v1/*`) served by `loan_management/api.py` (local) and `api/index.py`
(Vercel). Served at `/` and `/ui`.

Hard policy + audit still apply to every action the UI triggers.
"""

from __future__ import annotations

DASHBOARD_HTML = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>Loan Management AI</title>
<style>
  :root{
    --bg:#0b1020; --panel:#131a2e; --panel2:#1a2340; --line:#27324f;
    --text:#e8edf7; --muted:#93a1bd; --accent:#5b8cff; --good:#35d07f;
    --warn:#f5b544; --bad:#ff6b6b; --radius:14px;
  }
  *{box-sizing:border-box}
  body{margin:0;font:14px/1.5 ui-sans-serif,system-ui,-apple-system,"Segoe UI",Roboto,Arial,sans-serif;
    background:radial-gradient(1200px 600px at 20% -10%,#1b2a52 0%,var(--bg) 55%);color:var(--text);min-height:100vh}
  a{color:var(--accent);text-decoration:none}
  header{display:flex;align-items:center;gap:14px;padding:16px 22px;border-bottom:1px solid var(--line);
    background:rgba(11,16,32,.75);backdrop-filter:blur(10px);position:sticky;top:0;z-index:10;flex-wrap:wrap}
  .logo{font-size:20px;font-weight:700;letter-spacing:.2px}
  .logo span{color:var(--accent)}
  .badge{font-size:12px;padding:3px 9px;border-radius:999px;border:1px solid var(--line);color:var(--muted);background:var(--panel)}
  .badge.ok{color:var(--good);border-color:rgba(53,208,127,.4)}
  .badge.bad{color:var(--bad);border-color:rgba(255,107,107,.4)}
  .grow{flex:1}
  .token{display:flex;gap:6px;align-items:center}
  .token input{width:190px}
  main{display:grid;grid-template-columns:210px 1fr;gap:18px;padding:18px 22px 60px;max-width:1400px;margin:0 auto}
  nav{display:flex;flex-direction:column;gap:6px;position:sticky;top:86px;align-self:start}
  nav button{all:unset;cursor:pointer;padding:10px 13px;border-radius:10px;color:var(--muted);font-weight:600}
  nav button:hover{background:var(--panel);color:var(--text)}
  nav button.active{background:linear-gradient(135deg,#24406f,#1c2c4d);color:#fff;box-shadow:inset 0 0 0 1px #33518a}
  section{display:none}
  section.active{display:block}
  h1{font-size:19px;margin:0 0 4px}
  h2{font-size:15px;margin:22px 0 10px;color:#c8d4ea}
  p.sub{color:var(--muted);margin:0 0 16px}
  .cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:12px}
  .card{background:linear-gradient(180deg,var(--panel),#101728);border:1px solid var(--line);border-radius:var(--radius);padding:14px 16px}
  .card .k{color:var(--muted);font-size:12px;text-transform:uppercase;letter-spacing:.6px}
  .card .v{font-size:24px;font-weight:700;margin-top:4px}
  .panel{background:var(--panel);border:1px solid var(--line);border-radius:var(--radius);padding:16px;margin-top:14px}
  .row{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:12px}
  label{display:block;font-size:12px;color:var(--muted);margin-bottom:5px}
  input,select,textarea,button{font:inherit}
  input,select,textarea{width:100%;padding:9px 11px;border-radius:9px;border:1px solid var(--line);
    background:#0e1526;color:var(--text);outline:none}
  input:focus,select:focus,textarea:focus{border-color:#3f63a8;box-shadow:0 0 0 3px rgba(91,140,255,.15)}
  textarea{min-height:90px;resize:vertical}
  .btn{all:unset;cursor:pointer;display:inline-flex;align-items:center;gap:7px;padding:9px 15px;border-radius:10px;
    background:var(--accent);color:#06122b;font-weight:700}
  .btn:hover{filter:brightness(1.08)}
  .btn.ghost{background:transparent;color:var(--text);box-shadow:inset 0 0 0 1px var(--line)}
  .btn.danger{background:var(--bad);color:#2a0606}
  .btn:disabled{opacity:.45;cursor:not-allowed}
  .actions{display:flex;gap:9px;flex-wrap:wrap;margin-top:12px}
  table{width:100%;border-collapse:collapse;font-size:13px}
  th,td{text-align:left;padding:9px 10px;border-bottom:1px solid var(--line);vertical-align:top}
  th{color:var(--muted);font-weight:600;font-size:12px;text-transform:uppercase;letter-spacing:.5px}
  tbody tr:hover{background:var(--panel2)}
  .pill{font-size:11px;padding:2px 8px;border-radius:999px;background:#1d2a47;color:#b9c8e6;white-space:nowrap}
  .pill.approved,.pill.active,.pill.paid_off,.pill.ok{background:rgba(53,208,127,.15);color:var(--good)}
  .pill.declined,.pill.defaulted,.pill.bad{background:rgba(255,107,107,.15);color:var(--bad)}
  .pill.review,.pill.pending,.pill.warn{background:rgba(245,181,68,.15);color:var(--warn)}
  pre{background:#0a1122;border:1px solid var(--line);border-radius:10px;padding:12px;overflow:auto;max-height:380px;font-size:12px;color:#c7d6f2}
  .muted{color:var(--muted)}
  .split{display:grid;grid-template-columns:1.15fr .85fr;gap:14px}
  @media(max-width:900px){main{grid-template-columns:1fr}nav{flex-direction:row;overflow:auto;position:static}.split{grid-template-columns:1fr}}
  .toast{position:fixed;right:18px;bottom:18px;max-width:420px;padding:12px 14px;border-radius:12px;
    background:#1b2540;border:1px solid var(--line);box-shadow:0 12px 40px rgba(0,0,0,.45);display:none;z-index:99}
  .toast.show{display:block}
  .toast.err{border-color:rgba(255,107,107,.55)}
  .toast.ok{border-color:rgba(53,208,127,.55)}
  .chat{display:flex;flex-direction:column;gap:10px;max-height:520px;overflow:auto;padding:4px}
  .msg{padding:10px 12px;border-radius:12px;max-width:80%;white-space:pre-wrap}
  .msg.user{align-self:flex-end;background:#24365c}
  .msg.ai{align-self:flex-start;background:var(--panel2);border:1px solid var(--line)}
  code{background:#0a1122;padding:1px 5px;border-radius:5px}
  .kbd{font-size:12px;color:var(--muted)}
</style>
</head>
<body>
<header>
  <div class="logo">🏦 Loan <span>Management</span> AI</div>
  <span class="badge" id="engineBadge">engine: …</span>
  <span class="badge" id="statusBadge">status: …</span>
  <div class="grow"></div>
  <div class="token">
    <input id="token" type="password" placeholder="API token (if set)" autocomplete="off" />
    <button class="btn ghost" onclick="saveToken()">Save</button>
  </div>
</header>

<main>
  <nav>
    <button class="active" data-tab="overview">Overview</button>
    <button data-tab="new">New application</button>
    <button data-tab="apps">Applications</button>
    <button data-tab="loans">Loans</button>
    <button data-tab="chat">AI assistant</button>
    <button data-tab="mcp">MCP &amp; API</button>
  </nav>

  <div>
    <!-- OVERVIEW -->
    <section id="overview" class="active">
      <h1>Portfolio overview</h1>
      <p class="sub">Autonomous lending lifecycle: intake → documents → credit → decision → origination → servicing → collections.</p>
      <div class="cards">
        <div class="card"><div class="k">Applications</div><div class="v" id="kApps">–</div></div>
        <div class="card"><div class="k">Loans</div><div class="v" id="kLoans">–</div></div>
        <div class="card"><div class="k">Outstanding</div><div class="v" id="kOutstanding">–</div></div>
        <div class="card"><div class="k">Delinquent</div><div class="v" id="kDelinq">–</div></div>
      </div>
      <div class="actions">
        <button class="btn" onclick="runAgent()">▶ Run AI agent cycle</button>
        <button class="btn ghost" onclick="runCollections()">Run collections</button>
        <button class="btn ghost" onclick="refreshAll()">Refresh</button>
      </div>
      <div class="panel">
        <h2 style="margin-top:0">Report summary</h2>
        <pre id="summary">Loading…</pre>
      </div>
    </section>

    <!-- NEW -->
    <section id="new">
      <h1>New loan application</h1>
      <p class="sub">Creates the applicant + application, then you can attach documents and let the AI decide.</p>
      <form class="panel" id="appForm" onsubmit="submitApp(event)">
        <h2 style="margin-top:0">Applicant</h2>
        <div class="row">
          <div><label>First name</label><input name="first_name" value="Jordan" required></div>
          <div><label>Last name</label><input name="last_name" value="Lee" required></div>
          <div><label>Email</label><input name="email" type="email" value="jordan.lee@example.com"></div>
          <div><label>Phone</label><input name="phone" value="+1-555-0142"></div>
          <div><label>Employment status</label>
            <select name="employment_status">
              <option>employed</option><option>self_employed</option><option>retired</option><option>unemployed</option>
            </select></div>
          <div><label>Employment years</label><input name="employment_years" type="number" step="0.5" value="4"></div>
        </div>
        <h2>Loan request</h2>
        <div class="row">
          <div><label>Loan type</label>
            <select name="loan_type">
              <option>personal</option><option>auto</option><option>mortgage</option><option>business</option><option>student</option>
            </select></div>
          <div><label>Requested amount</label><input name="requested_amount" type="number" step="100" value="15000" required></div>
          <div><label>Term (months)</label><input name="loan_term_months" type="number" value="36" required></div>
          <div><label>Purpose</label><input name="purpose" value="home_improvement" required></div>
          <div><label>Credit score</label><input name="credit_score" type="number" value="720"></div>
          <div><label>Collateral value</label><input name="collateral_value" type="number" value="0"></div>
        </div>
        <h2>Affordability</h2>
        <div class="row">
          <div><label>Monthly gross income</label><input name="monthly_gross_income" type="number" step="100" value="6500" required></div>
          <div><label>Monthly net income</label><input name="monthly_net_income" type="number" step="100" value="5000"></div>
          <div><label>Existing monthly debt</label><input name="existing_monthly_debt" type="number" step="50" value="800"></div>
          <div><label>Monthly expenses</label><input name="monthly_expenses" type="number" step="50" value="2000"></div>
          <div><label>Assets</label><input name="assets" type="number" step="100" value="20000"></div>
          <div><label>Liabilities</label><input name="liabilities" type="number" step="100" value="5000"></div>
        </div>
        <div class="actions"><button class="btn" type="submit">Create application</button></div>
      </form>
    </section>

    <!-- APPLICATIONS -->
    <section id="apps">
      <h1>Applications</h1>
      <p class="sub">Click a row to open it. Process runs documents + credit + fraud + decision.</p>
      <div class="panel"><table>
        <thead><tr><th>ID</th><th>Applicant</th><th>Type</th><th>Amount</th><th>Status</th><th>Created</th></tr></thead>
        <tbody id="appsBody"><tr><td colspan="6" class="muted">Loading…</td></tr></tbody>
      </table></div>
      <div class="panel" id="appDetail" style="display:none">
        <div class="split">
          <div>
            <h2 style="margin-top:0">Application <span id="dId" class="muted"></span></h2>
            <div id="dMeta" class="muted"></div>
            <div class="actions">
              <button class="btn" onclick="processApp()">⚙ Process with AI</button>
              <button class="btn ghost" onclick="showDecision()">View decision</button>
              <button class="btn ghost" onclick="originate()">Originate loan</button>
              <button class="btn ghost" onclick="addDoc()">Add document</button>
            </div>
          </div>
          <div><pre id="dJson">–</pre></div>
        </div>
        <h2>Documents</h2>
        <div class="row">
          <div><label>Document type</label><input id="docType" value="pay_stub"></div>
          <div><label>Filename</label><input id="docName" value="paystub.txt"></div>
        </div>
        <div style="margin-top:10px"><label>Text content</label>
          <textarea id="docText">Pay stub — Jordan Lee — monthly gross 6500 — employer Acme Corp — 2026</textarea></div>
      </div>
    </section>

    <!-- LOANS -->
    <section id="loans">
      <h1>Loans</h1>
      <p class="sub">Servicing, amortization, payments, payoff and collections.</p>
      <div class="panel"><table>
        <thead><tr><th>ID</th><th>Principal</th><th>APR</th><th>Term</th><th>Status</th><th>Balance</th><th>DPD</th></tr></thead>
        <tbody id="loansBody"><tr><td colspan="7" class="muted">Loading…</td></tr></tbody>
      </table></div>
      <div class="panel" id="loanDetail" style="display:none">
        <h2 style="margin-top:0">Loan <span id="lId" class="muted"></span></h2>
        <div class="row">
          <div><label>Payment amount</label><input id="payAmount" type="number" step="10" value="500"></div>
          <div><label>Method</label><input id="payMethod" value="ach"></div>
        </div>
        <div class="actions">
          <button class="btn" onclick="payLoan()">Record payment</button>
          <button class="btn ghost" onclick="loadSchedule()">Schedule</button>
          <button class="btn ghost" onclick="loadPayoff()">Payoff quote</button>
          <button class="btn ghost" onclick="loadPayments()">Payments</button>
        </div>
        <pre id="loanJson">–</pre>
      </div>
    </section>

    <!-- CHAT -->
    <section id="chat">
      <h1>AI assistant</h1>
      <p class="sub">Ask about applications, loans, policy or next actions. Uses the own AI engine.</p>
      <div class="panel">
        <div class="chat" id="chatLog">
          <div class="msg ai">Hi — I can explain decisions, summarize the portfolio, or tell you what to do next.</div>
        </div>
        <div style="display:flex;gap:8px;margin-top:12px">
          <input id="chatInput" placeholder="e.g. summarize the portfolio" onkeydown="if(event.key==='Enter')sendChat()">
          <button class="btn" onclick="sendChat()">Send</button>
        </div>
      </div>
    </section>

    <!-- MCP -->
    <section id="mcp">
      <h1>Connect your AI model</h1>
      <p class="sub">Same system over MCP (Streamable HTTP) and REST. Works from any MCP-capable client.</p>
      <div class="panel">
        <h2 style="margin-top:0">MCP config</h2>
        <pre id="mcpConfig">Loading…</pre>
        <div class="actions">
          <button class="btn ghost" onclick="copyMcp()">Copy config</button>
          <button class="btn ghost" onclick="testMcp()">Test POST /mcp</button>
        </div>
      </div>
      <div class="panel">
        <h2 style="margin-top:0">REST endpoints</h2>
        <pre>GET  /api/v1/health
GET  /api/v1/reports/summary
GET  /api/v1/applications
POST /api/v1/applications
GET  /api/v1/applications/{id}
POST /api/v1/applications/{id}/documents
POST /api/v1/applications/{id}/process
GET  /api/v1/applications/{id}/decision
POST /api/v1/applications/{id}/originate
GET  /api/v1/loans
GET  /api/v1/loans/{id}/schedule
POST /api/v1/loans/{id}/payments
GET  /api/v1/loans/{id}/payoff
POST /api/v1/agent/run
POST /api/v1/collections/run
POST /api/v1/chat
GET  /api/v1/audit</pre>
      </div>
    </section>
  </div>
</main>

<div class="toast" id="toast"></div>

<script>
const $ = (id) => document.getElementById(id);
let currentApp = null, currentLoan = null;

function token(){ return localStorage.getItem('loan_ai_token') || ''; }
function saveToken(){
  localStorage.setItem('loan_ai_token', $('token').value.trim());
  toast('Token saved locally', 'ok');
  refreshAll();
}
$('token').value = token();

function toast(msg, kind){
  const t = $('toast');
  t.textContent = msg;
  t.className = 'toast show ' + (kind || '');
  clearTimeout(t._t);
  t._t = setTimeout(() => t.className = 'toast', 4200);
}

async function api(path, opts){
  opts = opts || {};
  const headers = Object.assign({'Content-Type':'application/json'}, opts.headers || {});
  if (token()) headers['Authorization'] = 'Bearer ' + token();
  const res = await fetch(path, Object.assign({}, opts, {headers}));
  const text = await res.text();
  let body;
  try { body = JSON.parse(text); } catch(e) { throw new Error('Non-JSON response (' + res.status + ')'); }
  if (!res.ok || body.success === false) throw new Error(body.error || ('HTTP ' + res.status));
  return body.data;
}

function money(n){
  if (n === null || n === undefined || isNaN(n)) return '–';
  return '$' + Number(n).toLocaleString(undefined, {maximumFractionDigits: 0});
}

function pill(s){
  const v = String(s || '–');
  return '<span class="pill ' + v.toLowerCase().replace(/[^a-z_]/g,'') + '">' + v + '</span>';
}

// ── tabs ────────────────────────────────────────────────
document.querySelectorAll('nav button').forEach(b => {
  b.onclick = () => {
    document.querySelectorAll('nav button').forEach(x => x.classList.remove('active'));
    document.querySelectorAll('section').forEach(x => x.classList.remove('active'));
    b.classList.add('active');
    $(b.dataset.tab).classList.add('active');
    if (b.dataset.tab === 'apps') loadApps();
    if (b.dataset.tab === 'loans') loadLoans();
    if (b.dataset.tab === 'mcp') renderMcp();
  };
});

// ── health ──────────────────────────────────────────────
async function loadHealth(){
  try{
    const d = await api('/api/v1/health');
    $('engineBadge').textContent = 'engine: ' + (d.engine || '?');
    $('engineBadge').className = 'badge ok';
    $('statusBadge').textContent = 'status: ' + (d.status || '?');
    $('statusBadge').className = 'badge ok';
  }catch(e){
    $('statusBadge').textContent = 'offline';
    $('statusBadge').className = 'badge bad';
  }
}

async function loadSummary(){
  try{
    const s = await api('/api/v1/reports/summary');
    $('summary').textContent = JSON.stringify(s, null, 2);
    const apps = s.applications || {}, loans = s.loans || {};
    $('kApps').textContent = apps.total ?? s.total_applications ?? '–';
    $('kLoans').textContent = loans.total ?? s.total_loans ?? '–';
    $('kOutstanding').textContent = money(loans.outstanding_balance ?? s.outstanding_balance);
    $('kDelinq').textContent = loans.delinquent ?? s.delinquent ?? '–';
  }catch(e){
    $('summary').textContent = 'Could not load summary: ' + e.message;
  }
}

async function refreshAll(){ await Promise.allSettled([loadHealth(), loadSummary(), loadApps(), loadLoans()]); }

// ── applications ────────────────────────────────────────
async function loadApps(){
  try{
    const rows = await api('/api/v1/applications');
    if (!rows.length){
      $('appsBody').innerHTML = '<tr><td colspan="6" class="muted">No applications yet — create one.</td></tr>';
      return;
    }
    $('appsBody').innerHTML = rows.map(a => {
      const name = [a.first_name, a.last_name].filter(Boolean).join(' ') || a.applicant_id || '—';
      return '<tr style="cursor:pointer" onclick="openApp(\'' + a.id + '\')">' +
        '<td><code>' + a.id + '</code></td><td>' + name + '</td><td>' + (a.loan_type||'') + '</td>' +
        '<td>' + money(a.requested_amount) + '</td><td>' + pill(a.status) + '</td>' +
        '<td class="muted">' + (a.created_at || '').replace('T',' ').slice(0,19) + '</td></tr>';
    }).join('');
  }catch(e){
    $('appsBody').innerHTML = '<tr><td colspan="6" class="muted">' + e.message + '</td></tr>';
  }
}

async function submitApp(ev){
  ev.preventDefault();
  const f = new FormData($('appForm'));
  const payload = {applicant:{}};
  for (const [k, v] of f.entries()){
    if (['first_name','last_name','email','phone','employment_status','employment_years'].includes(k)){
      payload.applicant[k] = (k === 'employment_years') ? Number(v) : v;
    } else {
      payload[k] = ['requested_amount','loan_term_months','credit_score','collateral_value',
        'monthly_gross_income','monthly_net_income','existing_monthly_debt','monthly_expenses',
        'assets','liabilities'].includes(k) ? Number(v) : v;
    }
  }
  try{
    const app = await api('/api/v1/applications', {method:'POST', body: JSON.stringify(payload)});
    toast('Application created: ' + app.id, 'ok');
    document.querySelector('nav button[data-tab="apps"]').click();
    await loadApps();
    openApp(app.id);
  }catch(e){ toast('Create failed: ' + e.message, 'err'); }
}

async function openApp(id){
  currentApp = id;
  $('appDetail').style.display = 'block';
  $('dId').textContent = id;
  try{
    const a = await api('/api/v1/applications/' + encodeURIComponent(id));
    const person = a.applicant || {};
    $('dMeta').innerHTML = '<b>' + ([person.first_name, person.last_name].filter(Boolean).join(' ') || 'Applicant') + '</b>' +
      ' · ' + (a.loan_type || '') + ' · ' + money(a.requested_amount) + ' · ' + a.loan_term_months + ' months · ' + pill(a.status);
    $('dJson').textContent = JSON.stringify(a, null, 2);
  }catch(e){ toast(e.message, 'err'); }
}

async function processApp(){
  if (!currentApp) return;
  try{
    const r = await api('/api/v1/applications/' + encodeURIComponent(currentApp) + '/process', {method:'POST', body:'{}'});
    toast('Processed', 'ok');
    $('dJson').textContent = JSON.stringify(r, null, 2);
    await loadApps();
  }catch(e){ toast('Process failed: ' + e.message, 'err'); }
}

async function showDecision(){
  if (!currentApp) return;
  try{
    const d = await api('/api/v1/applications/' + encodeURIComponent(currentApp) + '/decision');
    $('dJson').textContent = JSON.stringify(d, null, 2);
  }catch(e){ toast(e.message, 'err'); }
}

async function originate(){
  if (!currentApp) return;
  try{
    const r = await api('/api/v1/applications/' + encodeURIComponent(currentApp) + '/originate', {method:'POST', body:'{}'});
    toast('Loan originated', 'ok');
    $('dJson').textContent = JSON.stringify(r, null, 2);
    await Promise.allSettled([loadApps(), loadLoans()]);
    if (r.loan_id){
      document.querySelector('nav button[data-tab="loans"]').click();
      openLoan(r.loan_id);
    }
  }catch(e){ toast('Origination blocked: ' + e.message, 'err'); }
}

async function addDoc(){
  if (!currentApp) return;
  try{
    const d = await api('/api/v1/applications/' + encodeURIComponent(currentApp) + '/documents', {
      method:'POST',
      body: JSON.stringify({filename: $('docName').value, doc_type: $('docType').value, content_text: $('docText').value})
    });
    toast('Document added', 'ok');
    $('dJson').textContent = JSON.stringify(d, null, 2);
  }catch(e){ toast('Document failed: ' + e.message, 'err'); }
}

// ── loans ───────────────────────────────────────────────
async function loadLoans(){
  try{
    const rows = await api('/api/v1/loans');
    if (!rows.length){
      $('loansBody').innerHTML = '<tr><td colspan="7" class="muted">No loans yet — originate an approved application.</td></tr>';
      return;
    }
    $('loansBody').innerHTML = rows.map(l => '<tr style="cursor:pointer" onclick="openLoan(\'' + l.id + '\')">' +
      '<td><code>' + l.id + '</code></td><td>' + money(l.principal) + '</td><td>' + (l.apr != null ? (Number(l.apr)*100).toFixed(2) + '%' : '–') + '</td>' +
      '<td>' + (l.term_months ?? '–') + '</td><td>' + pill(l.status) + '</td>' +
      '<td>' + money(l.balance) + '</td><td>' + (l.days_past_due ?? 0) + '</td></tr>').join('');
  }catch(e){
    $('loansBody').innerHTML = '<tr><td colspan="7" class="muted">' + e.message + '</td></tr>';
  }
}

async function openLoan(id){
  currentLoan = id;
  $('loanDetail').style.display = 'block';
  $('lId').textContent = id;
  try{
    const l = await api('/api/v1/loans/' + encodeURIComponent(id));
    $('loanJson').textContent = JSON.stringify(l, null, 2);
    try{
      const sched = await api('/api/v1/loans/' + encodeURIComponent(id) + '/schedule');
      if (Array.isArray(sched) && sched.length) $('payAmount').value = Math.round(sched[0].payment_due);
    }catch(e){ /* schedule is optional */ }
  }catch(e){ toast(e.message, 'err'); }
}

async function payLoan(){
  if (!currentLoan) return;
  try{
    const r = await api('/api/v1/loans/' + encodeURIComponent(currentLoan) + '/payments', {
      method:'POST', body: JSON.stringify({amount: Number($('payAmount').value), method: $('payMethod').value})
    });
    toast('Payment recorded', 'ok');
    $('loanJson').textContent = JSON.stringify(r, null, 2);
    await loadLoans();
  }catch(e){ toast('Payment failed: ' + e.message, 'err'); }
}

async function loadSchedule(){
  if (!currentLoan) return;
  try{ $('loanJson').textContent = JSON.stringify(await api('/api/v1/loans/' + encodeURIComponent(currentLoan) + '/schedule'), null, 2); }
  catch(e){ toast(e.message, 'err'); }
}
async function loadPayoff(){
  if (!currentLoan) return;
  try{ $('loanJson').textContent = JSON.stringify(await api('/api/v1/loans/' + encodeURIComponent(currentLoan) + '/payoff'), null, 2); }
  catch(e){ toast(e.message, 'err'); }
}
async function loadPayments(){
  if (!currentLoan) return;
  try{ $('loanJson').textContent = JSON.stringify(await api('/api/v1/loans/' + encodeURIComponent(currentLoan) + '/payments'), null, 2); }
  catch(e){ toast(e.message, 'err'); }
}

// ── agent / collections ─────────────────────────────────
async function runAgent(){
  try{ const r = await api('/api/v1/agent/run', {method:'POST', body:'{}'}); toast('Agent cycle complete', 'ok'); $('summary').textContent = JSON.stringify(r, null, 2); await refreshAll(); }
  catch(e){ toast('Agent failed: ' + e.message, 'err'); }
}
async function runCollections(){
  try{ const r = await api('/api/v1/collections/run', {method:'POST', body:'{}'}); toast('Collections complete', 'ok'); $('summary').textContent = JSON.stringify(r, null, 2); await refreshAll(); }
  catch(e){ toast('Collections failed: ' + e.message, 'err'); }
}

// ── chat ────────────────────────────────────────────────
async function sendChat(){
  const input = $('chatInput');
  const msg = input.value.trim();
  if (!msg) return;
  input.value = '';
  addMsg(msg, 'user');
  try{
    const r = await api('/api/v1/chat', {method:'POST', body: JSON.stringify({message: msg, application_id: currentApp, loan_id: currentLoan})});
    addMsg(r.answer, 'ai');
  }catch(e){ addMsg('Error: ' + e.message, 'ai'); }
}
function addMsg(text, who){
  const div = document.createElement('div');
  div.className = 'msg ' + who;
  div.textContent = text;
  $('chatLog').appendChild(div);
  $('chatLog').scrollTop = $('chatLog').scrollHeight;
}

// ── MCP ─────────────────────────────────────────────────
function renderMcp(){
  const base = location.origin;
  const cfg = {
    mcpServers: {
      "loan-management-ai": {
        url: base + "/mcp",
        headers: {"Authorization": "Bearer <LOAN_AI_MCP_TOKEN>", "X-Team-User": "your-name"}
      }
    }
  };
  $('mcpConfig').textContent = JSON.stringify(cfg, null, 2);
}
async function copyMcp(){
  try{ await navigator.clipboard.writeText($('mcpConfig').textContent); toast('Copied', 'ok'); }
  catch(e){ toast('Copy failed', 'err'); }
}
async function testMcp(){
  try{
    const res = await fetch('/mcp', {method:'POST', headers:{'Content-Type':'application/json'},
      body: JSON.stringify({jsonrpc:'2.0', id:1, method:'initialize', params:{clientInfo:{name:'dashboard'}}})});
    const body = await res.json();
    toast('MCP OK: ' + (body.result && body.result.serverInfo ? body.result.serverInfo.name : 'response'), 'ok');
  }catch(e){ toast('MCP test failed: ' + e.message, 'err'); }
}

refreshAll();
</script>
</body>
</html>
"""
