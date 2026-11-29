"""
dashboard.py – Clean, consumer-friendly HTML app for the Loan Management AI.

No build step, no external assets, no framework. It talks to the same REST API
(`/api/v1/*`) served by `loan_management/api.py` (local) and `api/index.py`
(Vercel). Served at `/` and `/ui`.

The UI is intentionally non-technical: no engine names, no raw JSON, no API
details. Hard policy + audit still apply to every action behind the scenes.
"""

from __future__ import annotations

DASHBOARD_HTML = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>Loan Management</title>
<style>
  :root{
    --bg:#f4f7fb; --card:#ffffff; --line:#e3e9f2; --text:#172033; --muted:#6b7a90;
    --brand:#2563eb; --brand-dark:#1d4ed8; --good:#0f9d58; --good-bg:#e8f7ee;
    --warn:#b45309; --warn-bg:#fff4e0; --bad:#dc2626; --bad-bg:#fdeaea;
    --radius:16px; --shadow:0 8px 28px rgba(23,32,51,.07);
  }
  *{box-sizing:border-box}
  body{margin:0;background:var(--bg);color:var(--text);
    font:15px/1.55 ui-sans-serif,system-ui,-apple-system,"Segoe UI",Roboto,Arial,sans-serif}
  a{color:var(--brand);text-decoration:none}
  header{background:#fff;border-bottom:1px solid var(--line);position:sticky;top:0;z-index:20}
  .bar{max-width:1080px;margin:0 auto;padding:14px 20px;display:flex;align-items:center;gap:22px}
  .brand{font-size:18px;font-weight:750;letter-spacing:-.2px;white-space:nowrap}
  .brand span{color:var(--brand)}
  nav{display:flex;gap:4px;flex-wrap:wrap;margin-left:auto}
  nav button{all:unset;cursor:pointer;padding:8px 13px;border-radius:999px;color:var(--muted);font-weight:600;font-size:14px}
  nav button:hover{background:#eef3fb;color:var(--text)}
  nav button.active{background:#e8f0ff;color:var(--brand-dark)}
  main{max-width:1080px;margin:0 auto;padding:28px 20px 70px}
  section{display:none}
  section.active{display:block}
  h1{font-size:26px;letter-spacing:-.4px;margin:0 0 6px}
  h2{font-size:18px;letter-spacing:-.2px;margin:28px 0 12px}
  h3{font-size:15px;margin:0 0 8px}
  p{margin:0 0 12px}
  .muted{color:var(--muted)}
  .hero{background:linear-gradient(135deg,#2563eb,#4f8cff);color:#fff;border-radius:22px;
    padding:28px;display:flex;gap:20px;align-items:center;flex-wrap:wrap;box-shadow:var(--shadow)}
  .hero h2{color:#fff;font-size:24px;margin:0 0 6px}
  .hero p{color:#dbe8ff;margin:0;max-width:520px}
  .hero .spacer{flex:1}
  .btn{all:unset;cursor:pointer;display:inline-flex;align-items:center;justify-content:center;gap:8px;
    padding:11px 18px;border-radius:12px;background:var(--brand);color:#fff;font-weight:700;font-size:14px}
  .btn:hover{background:var(--brand-dark)}
  .btn.light{background:#fff;color:var(--brand-dark)}
  .btn.ghost{background:#fff;color:var(--text);box-shadow:inset 0 0 0 1px var(--line)}
  .btn.ghost:hover{background:#f7f9fd}
  .btn.small{padding:8px 13px;font-size:13px}
  .btn:disabled{opacity:.5;cursor:not-allowed}
  .grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:14px}
  .card{background:var(--card);border:1px solid var(--line);border-radius:var(--radius);padding:18px;box-shadow:var(--shadow)}
  .stat .label{color:var(--muted);font-size:13px;font-weight:600}
  .stat .value{font-size:28px;font-weight:750;letter-spacing:-.5px;margin-top:4px}
  .list{display:flex;flex-direction:column;gap:10px}
  .item{background:#fff;border:1px solid var(--line);border-radius:14px;padding:15px 17px;
    display:flex;align-items:center;gap:14px;flex-wrap:wrap;cursor:pointer;transition:.15s}
  .item:hover{border-color:#c9d8f2;transform:translateY(-1px);box-shadow:var(--shadow)}
  .item .grow{flex:1;min-width:150px}
  .item .title{font-weight:700}
  .item .sub{color:var(--muted);font-size:13px;margin-top:2px}
  .chip{font-size:12px;font-weight:700;padding:5px 11px;border-radius:999px;background:#eef2f8;color:#41506a;white-space:nowrap}
  .chip.good{background:var(--good-bg);color:var(--good)}
  .chip.warn{background:var(--warn-bg);color:var(--warn)}
  .chip.bad{background:var(--bad-bg);color:var(--bad)}
  .empty{background:#fff;border:1px dashed #cfdaea;border-radius:16px;padding:34px;text-align:center;color:var(--muted)}
  form .row{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:14px;margin-bottom:14px}
  label{display:block;font-size:13px;font-weight:650;margin-bottom:6px;color:#33415c}
  input,select,textarea{width:100%;padding:11px 13px;border:1px solid var(--line);border-radius:11px;
    background:#fbfcfe;color:var(--text);font:inherit;outline:none}
  input:focus,select:focus,textarea:focus{border-color:#93b4f5;background:#fff;box-shadow:0 0 0 3px rgba(37,99,235,.12)}
  textarea{min-height:86px;resize:vertical}
  details{margin:8px 0 16px}
  summary{cursor:pointer;color:var(--brand);font-weight:650;font-size:14px;padding:6px 0}
  .steps{display:flex;gap:8px;flex-wrap:wrap;margin:16px 0 22px}
  .step{flex:1;min-width:130px;background:#fff;border:1px solid var(--line);border-radius:12px;padding:12px 14px;color:var(--muted);font-size:13px}
  .step b{display:block;color:#41506a;font-size:14px;margin-bottom:2px}
  .step.done{border-color:#bfe3cd;background:var(--good-bg)}
  .step.done b{color:var(--good)}
  .step.current{border-color:#bcd0f7;background:#eef4ff}
  .step.current b{color:var(--brand-dark)}
  .notice{background:#f8fafd;border:1px solid var(--line);border-radius:14px;padding:16px}
  .notice.good{background:var(--good-bg);border-color:#c7e8d4}
  .notice.warn{background:var(--warn-bg);border-color:#f4dfb5}
  .notice.bad{background:var(--bad-bg);border-color:#f3c7c7}
  .kv{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:14px;margin-top:10px}
  .kv .k{color:var(--muted);font-size:12px;font-weight:650;text-transform:uppercase;letter-spacing:.4px}
  .kv .v{font-size:17px;font-weight:700;margin-top:2px}
  .actions{display:flex;gap:10px;flex-wrap:wrap;margin-top:16px}
  table{width:100%;border-collapse:collapse;font-size:14px}
  th,td{text-align:left;padding:10px 8px;border-bottom:1px solid var(--line)}
  th{color:var(--muted);font-size:12px;text-transform:uppercase;letter-spacing:.4px}
  .chat{display:flex;flex-direction:column;gap:10px;min-height:280px;max-height:460px;overflow:auto;padding:4px}
  .msg{padding:11px 14px;border-radius:14px;max-width:82%;white-space:pre-wrap}
  .msg.user{align-self:flex-end;background:#e8f0ff;color:#173a7a}
  .msg.ai{align-self:flex-start;background:#f5f7fb;border:1px solid var(--line)}
  .chatbar{display:flex;gap:9px;margin-top:14px}
  .back{all:unset;cursor:pointer;color:var(--muted);font-weight:650;font-size:14px;margin-bottom:12px;display:inline-block}
  .back:hover{color:var(--text)}
  .toast{position:fixed;left:50%;transform:translateX(-50%);bottom:22px;background:#172033;color:#fff;
    padding:12px 18px;border-radius:12px;box-shadow:0 14px 40px rgba(0,0,0,.25);display:none;z-index:99;max-width:90vw}
  .toast.show{display:block}
  footer{max-width:1080px;margin:0 auto;padding:0 20px 40px;color:#93a1b5;font-size:12px;text-align:center}
  @media(max-width:720px){
    .bar{flex-wrap:wrap;gap:10px}
    nav{margin-left:0;width:100%}
    .hero{padding:22px}
    h1{font-size:23px}
  }
</style>
</head>
<body>
<header>
  <div class="bar">
    <div class="brand">🏦 Loan <span>Management</span></div>
    <nav>
      <button class="active" data-tab="home">Home</button>
      <button data-tab="apply">Apply</button>
      <button data-tab="apps">My applications</button>
      <button data-tab="loans">My loans</button>
      <button data-tab="chat">Help</button>
    </nav>
  </div>
</header>

<main>
  <!-- HOME -->
  <section id="home" class="active">
    <h1 id="greeting">Welcome</h1>
    <p class="muted">Apply for a loan, track your application, and manage repayments — all in one place.</p>

    <div class="hero" style="margin-top:18px">
      <div>
        <h2>Need a loan?</h2>
        <p>Get a decision in minutes. No paperwork to mail, no branch visit.</p>
      </div>
      <div class="spacer"></div>
      <button class="btn light" onclick="go('apply')">Start an application</button>
    </div>

    <div class="grid" style="margin-top:20px">
      <div class="card stat"><div class="label">Applications</div><div class="value" id="statApps">0</div></div>
      <div class="card stat"><div class="label">Active loans</div><div class="value" id="statLoans">0</div></div>
      <div class="card stat"><div class="label">Amount due</div><div class="value" id="statDue">$0</div></div>
    </div>

    <h2>Recent activity</h2>
    <div class="list" id="recent"><div class="empty">Nothing yet. Start your first application above.</div></div>
  </section>

  <!-- APPLY -->
  <section id="apply">
    <h1>Apply for a loan</h1>
    <p class="muted">Tell us a little about you and what you need. It takes about 2 minutes.</p>

    <form id="applyForm" onsubmit="submitApplication(event)" style="margin-top:18px">
      <div class="card">
        <h3>About you</h3>
        <div class="row">
          <div><label for="first_name">First name</label><input id="first_name" name="first_name" value="Jordan" required></div>
          <div><label for="last_name">Last name</label><input id="last_name" name="last_name" value="Lee" required></div>
          <div><label for="email">Email</label><input id="email" name="email" type="email" value="jordan.lee@example.com" required></div>
          <div><label for="phone">Phone</label><input id="phone" name="phone" value="+1-555-0142"></div>
        </div>
      </div>

      <div class="card" style="margin-top:14px">
        <h3>Your loan</h3>
        <div class="row">
          <div><label for="requested_amount">How much do you need?</label><input id="requested_amount" name="requested_amount" type="number" min="500" step="100" value="15000" required></div>
          <div><label for="loan_term_months">Repayment period</label>
            <select id="loan_term_months" name="loan_term_months">
              <option value="12">12 months</option>
              <option value="24">24 months</option>
              <option value="36" selected>36 months</option>
              <option value="48">48 months</option>
              <option value="60">60 months</option>
            </select></div>
          <div><label for="loan_type">Loan type</label>
            <select id="loan_type" name="loan_type">
              <option value="personal" selected>Personal loan</option>
              <option value="auto">Auto loan</option>
              <option value="student">Student loan</option>
              <option value="business">Business loan</option>
            </select></div>
          <div><label for="purpose">What is it for?</label>
            <select id="purpose" name="purpose">
              <option value="home_improvement" selected>Home improvement</option>
              <option value="debt_consolidation">Debt consolidation</option>
              <option value="medical">Medical expenses</option>
              <option value="education">Education</option>
              <option value="vehicle">Vehicle</option>
              <option value="business">Business</option>
              <option value="other">Other</option>
            </select></div>
        </div>
      </div>

      <div class="card" style="margin-top:14px">
        <h3>Your finances</h3>
        <div class="row">
          <div><label for="monthly_gross_income">Monthly income before tax</label><input id="monthly_gross_income" name="monthly_gross_income" type="number" min="0" step="100" value="6500" required></div>
          <div><label for="existing_monthly_debt">Monthly debt payments</label><input id="existing_monthly_debt" name="existing_monthly_debt" type="number" min="0" step="50" value="800"></div>
          <div><label for="credit_score">Credit score (optional)</label><input id="credit_score" name="credit_score" type="number" min="300" max="850" value="720"></div>
        </div>
        <details>
          <summary>Add more details (optional)</summary>
          <div class="row" style="margin-top:10px">
            <div><label for="employment_status">Employment</label>
              <select id="employment_status" name="employment_status">
                <option value="employed" selected>Employed</option>
                <option value="self_employed">Self-employed</option>
                <option value="retired">Retired</option>
                <option value="unemployed">Not currently working</option>
              </select></div>
            <div><label for="employment_years">Years in current job</label><input id="employment_years" name="employment_years" type="number" min="0" step="0.5" value="4"></div>
            <div><label for="monthly_expenses">Monthly living expenses</label><input id="monthly_expenses" name="monthly_expenses" type="number" min="0" step="50" value="2000"></div>
            <div><label for="assets">Savings and assets</label><input id="assets" name="assets" type="number" min="0" step="100" value="20000"></div>
            <div><label for="liabilities">Other liabilities</label><input id="liabilities" name="liabilities" type="number" min="0" step="100" value="5000"></div>
          </div>
        </details>
      </div>

      <div class="actions">
        <button class="btn" type="submit" id="applyBtn">Submit application</button>
        <button class="btn ghost" type="button" onclick="go('home')">Cancel</button>
      </div>
      <p class="muted" style="font-size:12px;margin-top:12px">By submitting you agree to a soft check. This demo system is not a regulated lender.</p>
    </form>
  </section>

  <!-- APPLICATIONS -->
  <section id="apps">
    <div id="appsList">
      <h1>My applications</h1>
      <p class="muted">Track progress and see your decision.</p>
      <div class="list" id="appsBody" style="margin-top:16px"></div>
    </div>

    <div id="appDetail" style="display:none">
      <button class="back" onclick="showAppsList()">← Back to applications</button>
      <h1 id="appTitle">Application</h1>
      <div id="appStatus"></div>
      <div class="steps" id="appSteps"></div>
      <div id="appDecision"></div>

      <div class="card" style="margin-top:16px">
        <h3>Documents</h3>
        <p class="muted" style="font-size:13px">Add the documents we need so we can finish your review.</p>
        <div id="docList" class="list" style="margin:12px 0"></div>
        <div class="row">
          <div><label for="docType">Document type</label>
            <select id="docType">
              <option value="identity">ID or passport</option>
              <option value="income">Proof of income</option>
              <option value="bank_statement">Bank statement</option>
              <option value="tax_return">Tax return</option>
              <option value="property_appraisal">Property appraisal</option>
            </select></div>
          <div><label for="docName">File name</label><input id="docName" value="document.txt"></div>
        </div>
        <div style="margin-top:12px"><label for="docText">Document details</label>
          <textarea id="docText" placeholder="Paste the key details from the document"></textarea></div>
        <div class="actions"><button class="btn small" onclick="uploadDocument()">Add document</button></div>
      </div>

      <div class="actions" id="appActions"></div>
    </div>
  </section>

  <!-- LOANS -->
  <section id="loans">
    <div id="loansList">
      <h1>My loans</h1>
      <p class="muted">See your balance, make a payment, or view your schedule.</p>
      <div class="list" id="loansBody" style="margin-top:16px"></div>
    </div>

    <div id="loanDetail" style="display:none">
      <button class="back" onclick="showLoansList()">← Back to loans</button>
      <h1 id="loanTitle">Loan</h1>
      <div class="grid" style="margin-top:14px">
        <div class="card stat"><div class="label">Balance</div><div class="value" id="loanBalance">–</div></div>
        <div class="card stat"><div class="label">Monthly payment</div><div class="value" id="loanPayment">–</div></div>
        <div class="card stat"><div class="label">Next payment</div><div class="value" id="loanNext" style="font-size:20px">–</div></div>
      </div>

      <div class="card" style="margin-top:16px">
        <h3>Make a payment</h3>
        <div class="row">
          <div><label for="payAmount">Amount</label><input id="payAmount" type="number" min="1" step="10" value="500"></div>
          <div><label for="payMethod">Payment method</label>
            <select id="payMethod">
              <option value="ach">Bank transfer</option>
              <option value="card">Debit card</option>
              <option value="wire">Wire transfer</option>
            </select></div>
        </div>
        <div class="actions"><button class="btn" onclick="makePayment()">Pay now</button></div>
      </div>

      <div class="card" style="margin-top:16px">
        <h3>Payoff</h3>
        <p class="muted" style="font-size:13px">Pay the loan off early and save on remaining interest.</p>
        <div class="actions"><button class="btn ghost small" onclick="showPayoff()">See payoff amount</button></div>
        <div id="payoffBox" style="margin-top:12px"></div>
      </div>

      <div class="card" style="margin-top:16px">
        <h3>Payment history</h3>
        <div id="paymentsBox" class="list" style="margin-top:10px"></div>
      </div>

      <div class="card" style="margin-top:16px">
        <details>
          <summary>Repayment schedule</summary>
          <div id="scheduleBox" style="margin-top:10px"></div>
        </details>
      </div>
    </div>
  </section>

  <!-- CHAT -->
  <section id="chat">
    <h1>How can we help?</h1>
    <p class="muted">Ask about your application, loan balance, payments, or next steps.</p>
    <div class="card" style="margin-top:16px">
      <div class="chat" id="chatLog">
        <div class="msg ai">Hi! I can help with your application, balance, payments, or documents. What would you like to know?</div>
      </div>
      <div class="chatbar">
        <input id="chatInput" placeholder="Type your question…" onkeydown="if(event.key==='Enter'){sendChat()}">
        <button class="btn" onclick="sendChat()">Send</button>
      </div>
    </div>
  </section>
</main>

<footer>Loan Management AI · Demo system, not a regulated lender or financial advice.</footer>
<div class="toast" id="toast"></div>

<script>
const $ = (id) => document.getElementById(id);
const state = { apps: [], loans: [], app: null, loan: null, schedule: [] };

function token(){
  const url = new URLSearchParams(location.search);
  return url.get('token') || localStorage.getItem('loan_ai_token') || '';
}
function saveTokenFromUrl(){
  const t = new URLSearchParams(location.search).get('token');
  if (t) localStorage.setItem('loan_ai_token', t);
}
saveTokenFromUrl();

function toast(msg){
  const t = $('toast');
  t.textContent = msg;
  t.className = 'toast show';
  clearTimeout(t._t);
  t._t = setTimeout(() => t.className = 'toast', 3600);
}

async function api(path, opts){
  opts = opts || {};
  const headers = Object.assign({'Content-Type':'application/json'}, opts.headers || {});
  if (token()) headers['Authorization'] = 'Bearer ' + token();
  const res = await fetch(path, Object.assign({}, opts, {headers}));
  const text = await res.text();
  let body;
  try { body = JSON.parse(text); } catch(e) { throw new Error('Please try again in a moment.'); }
  if (!res.ok || body.success === false) throw new Error(body.error || 'Please try again in a moment.');
  return body.data;
}

function money(n){
  if (n === null || n === undefined || isNaN(n)) return '–';
  return '$' + Number(n).toLocaleString(undefined, {maximumFractionDigits: 0});
}
function money2(n){
  if (n === null || n === undefined || isNaN(n)) return '–';
  return '$' + Number(n).toLocaleString(undefined, {minimumFractionDigits: 2, maximumFractionDigits: 2});
}
function date(s){
  if (!s) return '–';
  const d = new Date(s);
  if (isNaN(d)) return String(s).slice(0,10);
  return d.toLocaleDateString(undefined, {year:'numeric', month:'short', day:'numeric'});
}
function ref(id){
  if (!id) return '—';
  return '#' + String(id).replace(/^[a-z]+_/,'').slice(0,6).toUpperCase();
}
const STATUS = {
  submitted: ['Received','warn'],
  processing: ['In review','warn'],
  manual_review: ['In review','warn'],
  approved: ['Approved','good'],
  conditional: ['Approved with conditions','good'],
  declined: ['Not approved','bad'],
  disbursed: ['Funded','good'],
  current: ['Active','good'],
  active: ['Active','good'],
  delinquent: ['Payment overdue','bad'],
  paid_off: ['Paid off','good'],
  closed: ['Closed','']
};
function statusChip(s){
  const m = STATUS[String(s||'').toLowerCase()] || [s || '—',''];
  return '<span class="chip ' + m[1] + '">' + m[0] + '</span>';
}

function go(tab){
  document.querySelectorAll('nav button').forEach(b => b.classList.toggle('active', b.dataset.tab === tab));
  document.querySelectorAll('section').forEach(s => s.classList.toggle('active', s.id === tab));
  if (tab === 'apps') { showAppsList(); loadApps(); }
  if (tab === 'loans') { showLoansList(); loadLoans(); }
  if (tab === 'home') loadHome();
  window.scrollTo({top:0, behavior:'smooth'});
}
document.querySelectorAll('nav button').forEach(b => b.onclick = () => go(b.dataset.tab));

// ── home ────────────────────────────────────────────────
async function loadHome(){
  try{
    const [apps, loans] = await Promise.all([api('/api/v1/applications'), api('/api/v1/loans')]);
    state.apps = apps; state.loans = loans;
    $('statApps').textContent = apps.length;
    const active = loans.filter(l => !['paid_off','closed'].includes(String(l.status)));
    $('statLoans').textContent = active.length;
    const due = active.reduce((sum, l) => sum + (Number(l.balance) || 0), 0);
    $('statDue').textContent = money(due);

    if (!apps.length && !loans.length){
      $('recent').innerHTML = '<div class="empty">Nothing yet. Start your first application above.</div>';
      return;
    }
    const rows = [];
    apps.slice(0,4).forEach(a => rows.push(appRow(a)));
    loans.slice(0,3).forEach(l => rows.push(loanRow(l)));
    $('recent').innerHTML = rows.join('');
  }catch(e){
    $('recent').innerHTML = '<div class="empty">We could not load your activity right now. Please refresh.</div>';
  }
}

// ── applications ────────────────────────────────────────
function appRow(a){
  const name = a.loan_type ? a.loan_type.charAt(0).toUpperCase() + a.loan_type.slice(1) + ' loan' : 'Loan application';
  return '<div class="item" onclick="openApp(\'' + a.id + '\')">' +
    '<div class="grow"><div class="title">' + name + ' · ' + money(a.requested_amount) + '</div>' +
    '<div class="sub">Reference ' + ref(a.id) + ' · ' + date(a.created_at) + '</div></div>' +
    statusChip(a.status) + '</div>';
}
async function loadApps(){
  try{
    state.apps = await api('/api/v1/applications');
    $('appsBody').innerHTML = state.apps.length
      ? state.apps.map(appRow).join('')
      : '<div class="empty">No applications yet.<br><br><button class="btn small" onclick="go(\'apply\')">Start an application</button></div>';
  }catch(e){
    $('appsBody').innerHTML = '<div class="empty">We could not load your applications. Please refresh.</div>';
  }
}
function showAppsList(){
  $('appsList').style.display = 'block';
  $('appDetail').style.display = 'none';
  state.app = null;
}

async function submitApplication(ev){
  ev.preventDefault();
  const btn = $('applyBtn');
  btn.disabled = true;
  const f = new FormData($('applyForm'));
  const applicant = {};
  const payload = {applicant};
  const applicantFields = ['first_name','last_name','email','phone','employment_status','employment_years'];
  const numberFields = ['requested_amount','loan_term_months','credit_score','monthly_gross_income',
    'existing_monthly_debt','monthly_expenses','assets','liabilities'];
  for (const [k, v] of f.entries()){
    if (applicantFields.includes(k)) applicant[k] = (k === 'employment_years') ? Number(v) : v;
    else payload[k] = numberFields.includes(k) ? Number(v) : v;
  }
  try{
    const app = await api('/api/v1/applications', {method:'POST', body: JSON.stringify(payload)});
    toast('Application received — reference ' + ref(app.id));
    await loadHome();
    go('apps');
    openApp(app.id);
  }catch(e){
    toast('We could not submit your application. ' + e.message);
  }finally{
    btn.disabled = false;
  }
}

function requiredDocs(type){
  const map = {
    personal: ['identity','income','bank_statement'],
    auto: ['identity','income','bank_statement'],
    student: ['identity','income'],
    business: ['identity','income','tax_return','bank_statement'],
    home: ['identity','income','tax_return','bank_statement','property_appraisal']
  };
  return map[type] || map.personal;
}
const DOC_LABEL = {identity:'ID or passport', income:'Proof of income', bank_statement:'Bank statement',
  tax_return:'Tax return', property_appraisal:'Property appraisal', other:'Other document'};

async function openApp(id){
  try{
    const app = await api('/api/v1/applications/' + encodeURIComponent(id));
    state.app = app;
    $('appsList').style.display = 'none';
    $('appDetail').style.display = 'block';

    const type = (app.loan_type || 'personal');
    const prettyType = type.charAt(0).toUpperCase() + type.slice(1);
    $('appTitle').textContent = prettyType + ' loan · ' + money(app.requested_amount);
    $('appStatus').innerHTML = '<p class="muted">Reference ' + ref(app.id) + ' · Submitted ' + date(app.created_at) + '</p>';

    const status = String(app.status || '').toLowerCase();
    const docs = app.documents || [];
    const decisions = app.decisions || [];
    const decision = decisions[0];
    const needs = requiredDocs(type);
    const have = new Set(docs.map(d => d.doc_type));
    const docsDone = needs.every(n => have.has(n));

    const funded = ['disbursed'].includes(status) || !!app.loan_id;
    const decided = !!decision;
    const step1 = 'done';
    const step2 = docsDone ? 'done' : 'current';
    const step3 = decided ? 'done' : (docsDone ? 'current' : '');
    $('appSteps').innerHTML =
      '<div class="step ' + step1 + '"><b>1. Received</b>We have your application.</div>' +
      '<div class="step ' + step2 + '"><b>2. Documents</b>' + (docsDone ? 'All documents received.' : 'Waiting for ' + needs.filter(n => !have.has(n)).length + ' document(s).') + '</div>' +
      '<div class="step ' + step3 + '"><b>3. Decision</b>' + (decided ? 'Decision ready.' : 'Not reviewed yet.') + '</div>' +
      (funded ? '<div class="step done"><b>4. Funded</b>Money sent to your account.</div>' : '');

    let approved = false;
    if (decision){
      approved = ['approve','approved','conditional'].includes(String(decision.decision).toLowerCase());
      const cls = approved ? 'good' : 'bad';
      let html = '<div class="notice ' + cls + '"><h3>' +
        (approved ? 'You are approved 🎉' : 'We could not approve this application') + '</h3>';
      if (approved){
        html += '<div class="kv">' +
          '<div><div class="k">Approved amount</div><div class="v">' + money(decision.approved_amount) + '</div></div>' +
          '<div><div class="k">Rate (APR)</div><div class="v">' + (decision.apr != null ? (Number(decision.apr)*100).toFixed(2) + '%' : '–') + '</div></div>' +
          '<div><div class="k">Term</div><div class="v">' + (decision.term_months || app.loan_term_months) + ' months</div></div>' +
          '</div>';
      }
      const reasons = Array.isArray(decision.reasons) ? decision.reasons : [];
      if (reasons.length) html += '<p style="margin-top:12px"><b>Why:</b> ' + reasons.join(' ') + '</p>';
      const conditions = Array.isArray(decision.conditions) ? decision.conditions : [];
      if (conditions.length) html += '<p><b>Conditions:</b> ' + conditions.join(' ') + '</p>';
      html += '</div>';
      $('appDecision').innerHTML = html;
    } else {
      $('appDecision').innerHTML = '<div class="notice"><h3>What happens next</h3>' +
        '<p class="muted" style="margin:0">Add the documents below, then tap “Submit for review”. We will review your application and show the decision here.</p></div>';
    }

    $('docList').innerHTML = docs.length
      ? docs.map(d => '<div class="item" style="cursor:default"><div class="grow"><div class="title">' + (DOC_LABEL[d.doc_type] || d.doc_type || 'Document') + '</div>' +
          '<div class="sub">' + (d.filename || '') + ' · ' + date(d.created_at) + '</div></div>' +
          '<span class="chip good">Received</span></div>').join('')
      : '<div class="empty" style="padding:18px">No documents added yet.</div>';

    const missing = needs.filter(n => !have.has(n));
    let actions = '';
    if (missing.length){
      actions += '<button class="btn" onclick="submitForReview()">Submit for review</button>';
    } else if (!decision){
      actions += '<button class="btn" onclick="submitForReview()">Submit for review</button>';
    } else if (approved && !funded){
      actions += '<button class="btn" onclick="acceptOffer()">Accept offer and get funds</button>';
    } else if (funded){
      actions += '<button class="btn" onclick="go(\'loans\')">View my loan</button>';
    }
    $('appActions').innerHTML = actions;
    $('appDecision').dataset.approved = approved ? '1' : '0';
    state.approved = approved;
    state.funded = funded;
  }catch(e){
    toast('We could not open this application.');
  }
}

async function uploadDocument(){
  if (!state.app) return;
  const text = $('docText').value.trim();
  if (!text){ toast('Please add the document details first.'); return; }
  try{
    await api('/api/v1/applications/' + encodeURIComponent(state.app.id) + '/documents', {
      method:'POST',
      body: JSON.stringify({filename: $('docName').value || 'document.txt', doc_type: $('docType').value, content_text: text})
    });
    $('docText').value = '';
    toast('Document added');
    openApp(state.app.id);
  }catch(e){ toast('We could not add that document. ' + e.message); }
}

async function submitForReview(){
  if (!state.app) return;
  try{
    await api('/api/v1/applications/' + encodeURIComponent(state.app.id) + '/process', {method:'POST', body:'{}'});
    toast('Review complete');
    openApp(state.app.id);
    loadHome();
  }catch(e){ toast('We could not complete the review. ' + e.message); }
}

async function acceptOffer(){
  if (!state.app) return;
  try{
    const r = await api('/api/v1/applications/' + encodeURIComponent(state.app.id) + '/originate', {method:'POST', body:'{}'});
    toast('Funds are on the way 🎉');
    await loadHome();
    go('loans');
    if (r.loan_id) openLoan(r.loan_id);
  }catch(e){ toast('We could not accept the offer. ' + e.message); }
}

// ── loans ───────────────────────────────────────────────
function loanRow(l){
  const name = 'Loan ' + ref(l.id);
  return '<div class="item" onclick="openLoan(\'' + l.id + '\')">' +
    '<div class="grow"><div class="title">' + name + ' · ' + money(l.principal) + '</div>' +
    '<div class="sub">Balance ' + money(l.balance) + ' · ' + (l.term_months || '–') + ' months</div></div>' +
    statusChip(l.status) + '</div>';
}
async function loadLoans(){
  try{
    state.loans = await api('/api/v1/loans');
    $('loansBody').innerHTML = state.loans.length
      ? state.loans.map(loanRow).join('')
      : '<div class="empty">No loans yet.<br><br><button class="btn small" onclick="go(\'apply\')">Apply for a loan</button></div>';
  }catch(e){
    $('loansBody').innerHTML = '<div class="empty">We could not load your loans. Please refresh.</div>';
  }
}
function showLoansList(){
  $('loansList').style.display = 'block';
  $('loanDetail').style.display = 'none';
  state.loan = null;
}

async function openLoan(id){
  try{
    const loan = await api('/api/v1/loans/' + encodeURIComponent(id));
    state.loan = loan;
    $('loansList').style.display = 'none';
    $('loanDetail').style.display = 'block';
    $('loanTitle').textContent = 'Loan ' + ref(loan.id);
    $('loanBalance').textContent = money(loan.balance);
    $('payoffBox').innerHTML = '';
    $('paymentsBox').innerHTML = '<p class="muted">Loading…</p>';
    $('scheduleBox').innerHTML = '<p class="muted">Loading…</p>';

    let schedule = [];
    try{ schedule = await api('/api/v1/loans/' + encodeURIComponent(id) + '/schedule'); }catch(e){}
    state.schedule = Array.isArray(schedule) ? schedule : [];
    const next = state.schedule.find(i => !i.paid);
    $('loanPayment').textContent = next ? money2(next.payment_due) : '–';
    $('loanNext').textContent = next ? date(next.due_date) : 'Paid off';
    if (next) $('payAmount').value = Math.round(next.payment_due);

    let payments = [];
    try{ payments = await api('/api/v1/loans/' + encodeURIComponent(id) + '/payments'); }catch(e){}
    $('paymentsBox').innerHTML = (payments && payments.length)
      ? payments.map(p => '<div class="item" style="cursor:default"><div class="grow"><div class="title">' + money2(p.amount) + '</div>' +
          '<div class="sub">' + date(p.paid_at) + ' · ' + (p.method || 'payment') + '</div></div><span class="chip good">Paid</span></div>').join('')
      : '<p class="muted" style="margin:0">No payments yet.</p>';

    $('scheduleBox').innerHTML = state.schedule.length
      ? '<table><thead><tr><th>#</th><th>Due</th><th>Payment</th><th>Status</th></tr></thead><tbody>' +
        state.schedule.map(i => '<tr><td>' + i.seq + '</td><td>' + date(i.due_date) + '</td><td>' + money2(i.payment_due) + '</td>' +
          '<td>' + (i.paid ? '<span class="chip good">Paid</span>' : '<span class="chip">Upcoming</span>') + '</td></tr>').join('') +
        '</tbody></table>'
      : '<p class="muted">No schedule available.</p>';
  }catch(e){
    toast('We could not open this loan.');
  }
}

async function makePayment(){
  if (!state.loan) return;
  const amount = Number($('payAmount').value);
  if (!amount || amount <= 0){ toast('Please enter a payment amount.'); return; }
  try{
    await api('/api/v1/loans/' + encodeURIComponent(state.loan.id) + '/payments', {
      method:'POST', body: JSON.stringify({amount, method: $('payMethod').value})
    });
    toast('Payment received — thank you');
    openLoan(state.loan.id);
    loadHome();
  }catch(e){ toast('We could not process the payment. ' + e.message); }
}

async function showPayoff(){
  if (!state.loan) return;
  try{
    const q = await api('/api/v1/loans/' + encodeURIComponent(state.loan.id) + '/payoff');
    $('payoffBox').innerHTML = '<div class="notice"><div class="kv">' +
      '<div><div class="k">Payoff amount</div><div class="v">' + money2(q.payoff_total_estimate) + '</div></div>' +
      '<div><div class="k">Remaining principal</div><div class="v">' + money2(q.remaining_principal) + '</div></div>' +
      '</div></div>';
  }catch(e){ toast('We could not get a payoff quote right now.'); }
}

// ── chat ────────────────────────────────────────────────
async function sendChat(){
  const input = $('chatInput');
  const msg = input.value.trim();
  if (!msg) return;
  input.value = '';
  addMsg(msg, 'user');
  try{
    const r = await api('/api/v1/chat', {method:'POST', body: JSON.stringify({
      message: msg, application_id: state.app ? state.app.id : null, loan_id: state.loan ? state.loan.id : null
    })});
    addMsg(r.answer, 'ai');
  }catch(e){ addMsg('Sorry, I could not answer that right now. Please try again.', 'ai'); }
}
function addMsg(text, who){
  const div = document.createElement('div');
  div.className = 'msg ' + who;
  div.textContent = text;
  $('chatLog').appendChild(div);
  $('chatLog').scrollTop = $('chatLog').scrollHeight;
}

// ── boot ────────────────────────────────────────────────
loadHome();
</script>
</body>
</html>
"""
