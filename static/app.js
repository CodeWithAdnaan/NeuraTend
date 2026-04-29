// NeuraTend AI - frontend
const $ = (s, r=document) => r.querySelector(s);

const $$ = (s, r=document) => Array.from(r.querySelectorAll(s));
const api = async (url, opts={}) => {
  const r = await fetch(url, {headers:{'Content-Type':'application/json'},credentials:'same-origin',...opts});
  let d = {}; try{ d = await r.json(); }catch(_){}
  if(!r.ok && d.error) throw new Error(d.error);
  return d;
};
const toast = (msg, type='ok') => {
  const t = document.createElement('div');
  t.className = 'toast ' + (type==='err'?'err':type==='warn'?'warn':'ok');
  t.innerHTML = `<b>${type==='err'?'Action needed':type==='warn'?'Notice':'Success'}</b><span>${escapeHtml(msg)}</span>`;
  $('#toast').appendChild(t);
  setTimeout(()=>{t.style.opacity='0';t.style.transform='translateX(20px)'; setTimeout(()=>t.remove(),250);}, 3500);
};
const escapeHtml = value => String(value ?? '').replace(/[&<>"']/g, ch => ({
  '&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;'
}[ch]));
const setBusy = (button, busy, label='Working...') => {
  if(!button) return;
  if(busy){
    button.dataset.label = button.textContent;
    button.disabled = true;
    button.innerHTML = `<span class="spinner"></span>${label}`;
  } else {
    button.disabled = false;
    button.textContent = button.dataset.label || button.textContent;
  }
};
const metricBar = value => `<div class="metric-bar"><span style="width:${Math.max(0, Math.min(100, Number(value)||0))}%"></span></div>`;
const performanceClass = value => Number(value) >= 75 ? 'green' : Number(value) >= 50 ? 'amber' : 'red';
const trustClass = value => Number(value) >= 75 ? 'green' : Number(value) >= 50 ? 'amber' : 'red';
const riskBadge = label => `<span class="badge ${label==='High Risk'?'red':label==='Watch'?'amber':'green'}">${escapeHtml(label)}</span>`;
const riskReasons = student => Array.isArray(student?.reasons)
  ? student.reasons.join(', ')
  : (student?.explanation || `${student?.percent ?? student?.attendance_percent ?? 0}% attendance`);
const openModal = (title, html) => {
  $('#modal-title').textContent = title; $('#modal-body').innerHTML = html; $('#modal').classList.remove('hidden');
};
$('#modal-close').onclick = () => $('#modal').classList.add('hidden');
$('#modal').onclick = e => { if(e.target.id==='modal') $('#modal').classList.add('hidden'); };

let ME = null, SETTINGS = null, CAMPUS = null;

// ---- Auth tabs ----
$$('.tab').forEach(t => t.onclick = () => {
  $$('.tab').forEach(x=>x.classList.remove('active')); t.classList.add('active');
  $('#login-form').classList.toggle('hidden', t.dataset.tab!=='login');
  $('#register-form').classList.toggle('hidden', t.dataset.tab!=='register');
});

$('#login-form').onsubmit = async e => {
  e.preventDefault();
  const btn = e.target.querySelector('button[type="submit"]');
  const fd = Object.fromEntries(new FormData(e.target));
  setBusy(btn, true, 'Signing in...');
  try{ await api('/api/login',{method:'POST',body:JSON.stringify(fd)}); await boot(); toast('Signed in successfully'); }
  catch(err){ toast(err.message,'err'); }
  finally{ setBusy(btn, false); }
};
$('#register-form').onsubmit = async e => {
  e.preventDefault();
  const btn = e.target.querySelector('button[type="submit"]');
  const fd = Object.fromEntries(new FormData(e.target));
  setBusy(btn, true, 'Creating...');
  try{ await api('/api/register',{method:'POST',body:JSON.stringify(fd)}); await boot(); toast('Account created'); }
  catch(err){ toast(err.message,'err'); }
  finally{ setBusy(btn, false); }
};

// ---- Clock ----
setInterval(()=>{ const d=new Date(); $('#clock').textContent = d.toLocaleTimeString(); },1000);

// ---- Boot ----
async function boot(){
  const me = await api('/api/me');
  if(!me.user){ $('#auth-view').classList.remove('hidden'); $('#app-view').classList.add('hidden'); return; }
  ME = me.user; SETTINGS = me.settings; CAMPUS = me.campus;
  $('#auth-view').classList.add('hidden'); $('#app-view').classList.remove('hidden');
  renderShell(me.emergency);
  navigate('dashboard');
}
boot();

$('#logout-btn').onclick = async ()=>{ await api('/api/logout',{method:'POST'}); location.reload(); };

// ---- SOS ----
$('#sos-btn').onclick = async ()=>{
  if(!confirm('Send SOS to admin?')) return;
  try{
    const pos = await getLocation().catch(()=>({coords:{latitude:null,longitude:null}}));
    const r = await api('/api/sos',{method:'POST',body:JSON.stringify({lat:pos.coords.latitude,lng:pos.coords.longitude,message:'Emergency'})});
    toast(r.message || 'SOS sent. Admin notified.');
  }catch(e){ toast(e.message,'err'); }
};

// ---- AI Chat ----
const AI_CHAT_KEY = 'ai_chat_history';
let aiChatHistory = [];

function loadChatHistory(){
  try{ aiChatHistory = JSON.parse(localStorage.getItem(AI_CHAT_KEY)) || []; }catch(e){ aiChatHistory = []; }
}
function saveChatHistory(){
  try{ localStorage.setItem(AI_CHAT_KEY, JSON.stringify(aiChatHistory)); }catch(e){}
}

function renderChatMessages(){
  const container = $('#ai-chat-messages');
  if(!container) return;
  container.innerHTML = aiChatHistory.map(m => `
    <div class="chat-message ${m.role}">
      <div class="chat-bubble">${escapeHtml(m.content)}</div>
      <div class="chat-time">${m.timestamp || ''}</div>
    </div>
  `).join('');
  container.scrollTop = container.scrollHeight;
}

function openAiChat(){
  loadChatHistory();
  $('#ai-chat-modal').classList.remove('hidden');
  renderChatMessages();
  if(aiChatHistory.length === 0){
    const welcomeMsg = {role:'assistant',content:'Hello! I\'m your campus AI assistant. Ask me about attendance, events, your academic status, or anything else about campus!',timestamp:new Date().toLocaleTimeString()};
    aiChatHistory.push(welcomeMsg);
    renderChatMessages();
  }
  $('#ai-chat-input').focus();
}

function closeAiChat(){
  $('#ai-chat-modal').classList.add('hidden');
}

$('#ai-chat-btn').onclick = openAiChat;
$('#ai-chat-close').onclick = closeAiChat;
$('#ai-chat-modal').onclick = e => { if(e.target.id==='ai-chat-modal') closeAiChat(); };

$('#ai-chat-form').onsubmit = async e => {
  e.preventDefault();
  const input = $('#ai-chat-input');
  const message = input.value.trim();
  if(!message) return;
  
  // Add user message
  const userMsg = {role:'user',content:message,timestamp:new Date().toLocaleTimeString()};
  aiChatHistory.push(userMsg);
  input.value = '';
  renderChatMessages();
  saveChatHistory();
  
  // Show loading
  const loadingMsg = {role:'assistant',content:'<span class="spinner"></span> Thinking...',timestamp:''};
  aiChatHistory.push(loadingMsg);
  renderChatMessages();
  
  try{
    const r = await api('/api/ai-chat',{method:'POST',body:JSON.stringify({message})});
    // Replace loading with response
    aiChatHistory.pop();
    const assistantMsg = {role:'assistant',content:r.response,timestamp:new Date().toLocaleTimeString()};
    aiChatHistory.push(assistantMsg);
    renderChatMessages();
    saveChatHistory();
  }catch(err){
    aiChatHistory.pop();
    const errorMsg = {role:'assistant',content:'Sorry, I encountered an error. Please try again.',timestamp:new Date().toLocaleTimeString()};
    aiChatHistory.push(errorMsg);
    renderChatMessages();
    toast(err.message,'err');
  }
};

$$('.suggestion-btn').forEach(btn => {
  btn.onclick = () => {
    const msg = btn.dataset.msg;
    $('#ai-chat-input').value = msg;
    $('#ai-chat-form').dispatchEvent(new Event('submit'));
  };
});

// ---- Shell / nav ----
function renderShell(emergency){
  const nav = $('#nav'); nav.innerHTML='';
  const items = [
    {id:'dashboard', label:'Dashboard', roles:['student','teacher','admin']},
    {id:'attendance', label:'Attendance', roles:['student','teacher','admin']},
    {id:'events', label:'Events', roles:['student','teacher','admin']},
    {id:'complaints', label:'Complaints', roles:['student','teacher','admin']},
    {id:'sos', label:'SOS Alerts', roles:['teacher','admin']},
    {id:'wellness', label:'Wellness', roles:['teacher','admin']},
    {id:'academics', label:'Academics', roles:['admin']},
    {id:'security', label:'Security', roles:['admin']},
    {id:'emergency', label:'Emergency Mode', roles:['admin']},
    {id:'settings', label:'Settings', roles:['admin']},
  ];
  items.filter(i=>i.roles.includes(ME.role)).forEach(i=>{
    const el = document.createElement('div'); el.className='nav-item'; el.dataset.page=i.id;
    el.innerHTML = `<span class="dot"></span><span>${i.label}</span>`;
    el.onclick = ()=>navigate(i.id);
    nav.appendChild(el);
  });
  $('#me-card').innerHTML = `<b>${escapeHtml(ME.name)}</b><span class="muted">${escapeHtml(ME.email)}</span><br/><span class="role">${ME.role}</span>`;
  if(emergency){
    $('#emergency-banner').classList.remove('hidden');
    $('#emergency-banner').innerHTML = `<b>EMERGENCY MODE ACTIVE</b> - ${escapeHtml(emergency.message)}`;
  }
}

function navigate(page){
  $$('.nav-item').forEach(n=>n.classList.toggle('active', n.dataset.page===page));
  const titles = {dashboard:'Dashboard', attendance:'Attendance', events:'Events & Conferences',
    complaints:'Complaints', sos:'SOS Alerts', wellness:'Wellness', security:'Security & Anomalies',
    academics:'Academic Marks', emergency:'Emergency Mode', settings:'Settings'};
  $('#page-title').textContent = titles[page]||page;
  const subs = {dashboard:'Overview of campus today', attendance:'Verify identity, location & time',
    events:'Conferences and event check-in', complaints:'Submit and resolve complaints',
    sos:'Active and resolved emergency requests', wellness:'Health alerts and student status',
    academics:'Marks, trust scores, and explainable academic risk',
    security:'Anomaly detection and audit log', emergency:'Global campus alert', settings:'System configuration'};
  $('#page-sub').textContent = subs[page]||'';
  const root = $('#page');
  root.classList.remove('page-ready');
  root.innerHTML = '<div class="loading-card"><span class="spinner"></span>Loading workspace</div>';
  setTimeout(async ()=>{
    try{
      await ({dashboard:pageDashboard, attendance:pageAttendance, events:pageEvents, complaints:pageComplaints,
        sos:pageSos, wellness:pageWellness, academics:pageAcademics, security:pageSecurity,
        emergency:pageEmergency, settings:pageSettings})[page]();
      requestAnimationFrame(()=>root.classList.add('page-ready'));
    }catch(err){
      root.innerHTML = `<div class="card"><h3>Unable to load</h3><p class="muted">${escapeHtml(err.message)}</p></div>`;
      toast(err.message, 'err');
    }
  }, 80);
}

// ---- Geo helper ----
function getLocation(){
  return new Promise((res,rej)=>{
    if(!navigator.geolocation) return rej(new Error('No geolocation'));
    navigator.geolocation.getCurrentPosition(res, e=>rej(new Error(e.message)), {enableHighAccuracy:true,timeout:8000});
  });
}

// ---- Dashboard ----
async function pageDashboard(){
  const root = $('#page');
  if(ME.role==='student'){
    const [att, academicData] = await Promise.all([api('/api/attendance/me'), api('/api/marks/me')]);
    const academic = academicData.academic;
    const todayMarked = (att.records || []).find(r=>r.date===new Date().toISOString().slice(0,10));
    root.innerHTML = `
      <div class="grid kpis">
        <div class="card kpi"><h3>Today</h3><div class="value">${todayMarked?'Present':'Not marked'}</div><div class="sub">${todayMarked?todayMarked.time:'Window 09:00-09:15'}</div></div>
        <div class="card kpi"><h3>Total Days</h3><div class="value">${(att.records || []).length}</div><div class="sub">last 60 records</div></div>
        <div class="card kpi"><h3>Marks</h3><div class="value ${performanceClass(academic.marks)}-text">${academic.marks}%</div><div class="sub">academic performance</div>${metricBar(academic.marks)}</div>
        <div class="card kpi"><h3>Trust Score</h3><div class="value ${trustClass(academic.trust_score)}-text">${academic.trust_score}</div><div class="sub">${escapeHtml(academic.risk_label)}</div>${metricBar(academic.trust_score)}</div>
        <div class="card kpi"><h3>AI Risk</h3><div class="value ${academic.ai_risk_level==='High'?'red':academic.ai_risk_level==='Medium'?'amber':'green'}-text">${escapeHtml(academic.ai_risk_level)}</div><div class="sub">${escapeHtml(academic.ai_explanation)}</div></div>
        <div class="card kpi"><h3>Wellness</h3><div class="value" style="font-size:18px;color:${ME.wellness==='Normal'?'var(--green)':'var(--amber)'}">${ME.wellness}</div></div>
      </div>
      <div class="card risk-card ${academic.high_risk?'risk-high':''}" style="margin-top:14px">
        <h3>Explainable Insight</h3>
        <div class="risk-line">${riskBadge(academic.risk_label)}<span>${escapeHtml(academic.explanation)}</span></div>
      </div>
      <div class="card" style="margin-top:14px">
        <h3>Recent Attendance</h3>
        <table><thead><tr><th>Date</th><th>Time</th><th>Status</th><th>Distance</th></tr></thead>
        <tbody>${(att.records || []).map(r=>`<tr><td>${r.date}</td><td>${r.time}</td><td><span class="badge green">${r.status}</span></td><td>${r.distance_m?Math.round(r.distance_m)+' m':'-'}</td></tr>`).join('')||'<tr><td colspan="4" class="muted">No records yet</td></tr>'}</tbody></table>
      </div>`;
    return;
  }
  const a = await api('/api/analytics');
  root.innerHTML = `
    <div class="card ai-panel">
      <h3>AI Insights</h3>
      <div class="ai-list">${(a.ai_insights||[]).map(x=>`<div>${escapeHtml(x)}</div>`).join('')}</div>
    </div>
    <div class="insight-strip">
      ${(a.insights||[]).map(x=>`<div class="insight">${escapeHtml(x)}</div>`).join('')}
    </div>
    <div class="grid kpis">
      <div class="card kpi"><h3>Total Students</h3><div class="value">${a.total_students}</div></div>
      <div class="card kpi"><h3>Present Today</h3><div class="value">${a.present_today}</div><div class="sub">${a.attendance_percent}% of campus</div>${metricBar(a.attendance_percent)}</div>
      <div class="card kpi"><h3>Week Trend</h3><div class="value ${a.trend_delta<0?'danger-text':'good-text'}">${a.trend_delta>0?'+':''}${a.trend_delta}%</div><div class="sub">vs previous week</div>${metricBar(a.week_attendance_percent)}</div>
      <div class="card kpi"><h3>Average Marks</h3><div class="value ${performanceClass(a.average_marks)}-text">${a.average_marks}%</div><div class="sub">student performance</div>${metricBar(a.average_marks)}</div>
      <div class="card kpi"><h3>Trust Score</h3><div class="value ${trustClass(a.average_trust_score)}-text">${a.average_trust_score}</div><div class="sub">attendance + marks + security</div>${metricBar(a.average_trust_score)}</div>
      <div class="card kpi"><h3>High Risk</h3><div class="value danger-text">${(a.high_risk||[]).length}</div><div class="sub">low marks + low attendance</div></div>
      <div class="card kpi"><h3>At-Risk Students</h3><div class="value" style="color:var(--amber)">${(a.at_risk||[]).length}</div><div class="sub">attendance &lt; 75%</div></div>
      <div class="card kpi"><h3>Health Alerts</h3><div class="value" style="color:var(--amber)">${(a.health_alerts||[]).length}</div></div>
      <div class="card kpi"><h3>Open SOS</h3><div class="value" style="color:var(--red)">${a.sos_open}</div></div>
      <div class="card kpi"><h3>Anomalies</h3><div class="value" style="color:var(--red)">${(a.anomalies||[]).length}</div></div>
    </div>
    <div class="grid cols-2" style="margin-top:14px">
      <div class="card"><h3>At-risk students</h3>${(a.at_risk||[]).length?`<table><thead><tr><th>Name</th><th>Attendance</th><th>Marks</th><th>Trust</th><th>Reason</th></tr></thead><tbody>${(a.at_risk||[]).map(s=>`<tr><td>${escapeHtml(s.name)}</td><td>${metricBar(s.attendance_percent ?? s.percent)}<span class="badge amber">${s.attendance_percent ?? s.percent}%</span></td><td><span class="badge ${performanceClass(s.marks ?? 0)}">${s.marks ?? 0}%</span></td><td><span class="badge ${trustClass(s.trust_score ?? 0)}">${s.trust_score ?? '-'}</span></td><td>${riskBadge(s.risk_label || (Number(s.percent) < 50 ? 'High Risk' : 'Watch'))} ${escapeHtml(riskReasons(s))}</td></tr>`).join('')}</tbody></table>`:'<div class="empty-state">No attendance risk detected.</div>'}</div>
      <div class="card"><h3>Health alerts</h3>${(a.health_alerts||[]).length?`<table><tbody>${(a.health_alerts||[]).map(h=>`<tr><td>${escapeHtml(h.name)}</td><td><span class="badge amber">${h.wellness}</span></td></tr>`).join('')}</tbody></table>`:'<div class="empty-state">All wellness indicators normal.</div>'}</div>
    </div>`;
}

// ---- Attendance ----
async function pageAttendance(){
  const root = $('#page');
  if(ME.role!=='student'){
    if(ME.role === 'admin'){
      const data = await api('/api/attendance/admin');
      const today = new Date().toISOString().slice(0,10);
      root.innerHTML = `
        <div class="grid cols-2">
          <div class="card">
            <h3>Manual Attendance Correction</h3>
            <form id="att-admin-form" class="form">
              <label>Student<select name="user_id" required>${(data.students||[]).map(s=>`<option value="${s.id}">${escapeHtml(s.name)} - ${escapeHtml(s.email)}</option>`).join('')}</select></label>
              <div class="row">
                <label>Date<input type="date" name="date" value="${today}" required /></label>
                <label>Time<input type="time" name="time" value="09:05" required /></label>
              </div>
              <button class="btn glow" type="submit">Mark / Correct Present</button>
            </form>
          </div>
          <div class="card ai-panel">
            <h3>Admin Control</h3>
            <div class="ai-list"><div>Manual edits are logged in attendance records immediately.</div><div>Use corrections only for verified classroom exceptions.</div></div>
          </div>
        </div>
        <div class="card" style="margin-top:14px"><h3>Attendance Records</h3><table><thead><tr><th>Student</th><th>Date</th><th>Time</th><th>Status</th><th>Action</th></tr></thead><tbody>
          ${(data.records||[]).map(r=>`<tr><td>${escapeHtml(r.user_name)}</td><td>${r.date}</td><td>${r.time}</td><td><span class="badge green">${r.status}</span></td><td><button class="btn small" data-adel="${r.user_id}|${r.date}">Remove</button></td></tr>`).join('') || '<tr><td colspan="5" class="muted">No attendance records</td></tr>'}
        </tbody></table></div>`;
      $('#att-admin-form').onsubmit = async ev=>{
        ev.preventDefault();
        const btn = ev.target.querySelector('button');
        const fd = Object.fromEntries(new FormData(ev.target));
        setBusy(btn, true, 'Saving...');
        try{ await api('/api/attendance/admin',{method:'POST',body:JSON.stringify(fd)}); toast('Attendance corrected'); pageAttendance(); }
        catch(e){ toast(e.message,'err'); }
        finally{ setBusy(btn, false); }
      };
      $$('[data-adel]').forEach(btn=>btn.onclick=async()=>{
        const [uid, day] = btn.dataset.adel.split('|');
        if(!confirm('Remove this attendance entry?')) return;
        await api(`/api/attendance/admin/${uid}/${day}`,{method:'DELETE'});
        toast('Attendance entry removed','warn');
        pageAttendance();
      });
      return;
    }
    const users = await api('/api/users');
    const students = (users.items || []).filter(u=>u.role==='student');
    root.innerHTML = ME.role === 'admin'
      ? `<div class="card"><h3>Students</h3><table><thead><tr><th>Name</th><th>Email</th><th>Wellness</th><th>Marks</th><th>Attendance</th><th>Trust</th><th>Risk</th></tr></thead><tbody>${(students || []).map(s=>`<tr><td>${escapeHtml(s.name)}</td><td>${escapeHtml(s.email)}</td><td><span class="badge ${s.wellness==='Normal'?'green':'amber'}">${s.wellness}</span></td><td><span class="badge ${performanceClass(s.marks)}">${s.marks}%</span></td><td>${s.attendance_percent}%</td><td><span class="badge ${trustClass(s.trust_score)}">${s.trust_score}</span></td><td>${riskBadge(s.risk_label)}</td></tr>`).join('')}</tbody></table></div>`
      : `<div class="card"><h3>Students</h3><table><thead><tr><th>Name</th><th>Email</th><th>Wellness</th></tr></thead><tbody>${(students || []).map(s=>`<tr><td>${escapeHtml(s.name)}</td><td>${escapeHtml(s.email)}</td><td><span class="badge ${s.wellness==='Normal'?'green':'amber'}">${s.wellness}</span></td></tr>`).join('')}</tbody></table></div>`;
    return;
  }
  root.innerHTML = `
    <div class="scan-stage">
      <div>
        <div class="video-wrap"><video id="cam" autoplay muted playsinline></video><div id="scan-ring" class="scan-ring"></div><canvas id="snap" class="hidden"></canvas></div>
        <div style="margin-top:10px" class="row">
          <button id="start-cam" class="btn">Start Camera</button>
          <button id="scan-now" class="btn glow">Scan Face & Mark Attendance</button>
        </div>
        <div id="scan-status" class="scan-status muted">Ready for verification.</div>
      </div>
      <div>
        <div class="card">
          <h3>Verification</h3>
          <div class="verification-steps">
            <div class="check step" data-step="face"><span class="step-num">1</span><div><b>Identity Verified</b><small id="s-face-text">Pending face match</small></div><span id="s-face" class="dotind pending"></span></div>
            <div class="check step" data-step="loc"><span class="step-num">2</span><div><b>Location Verified</b><small id="s-loc-text">Waiting for GPS</small></div><span id="s-loc" class="dotind pending"></span></div>
            <div class="check step" data-step="time"><span class="step-num">3</span><div><b>Time Verified</b><small id="s-time-text">Window 09:00-09:15</small></div><span id="s-time" class="dotind pending"></span></div>
          </div>
        </div>
        <div class="card campus-card" style="margin-top:14px"><h3>Campus Boundary</h3><div class="muted">Government Degree College Anantnag<br/>${CAMPUS.lat}, ${CAMPUS.lng} - radius ${CAMPUS.radius}m</div></div>
        <div id="scan-result-panel" class="card result-panel" style="margin-top:14px">
          <h3>Scan Result</h3>
          <div class="muted">Run a scan to view the final verification result.</div>
        </div>
      </div>
    </div>
    <div class="card" style="margin-top:16px"><h3>My Attendance</h3><div id="myatt"></div></div>`;
  const refresh = async ()=>{
    const a = await api('/api/attendance/me');
    $('#myatt').innerHTML = `<table><thead><tr><th>Date</th><th>Time</th><th>Status</th><th>Distance</th></tr></thead><tbody>${(a.records || []).map(r=>`<tr><td>${r.date}</td><td>${r.time}</td><td><span class="badge green">${r.status}</span></td><td>${r.distance_m?Math.round(r.distance_m)+' m':'-'}</td></tr>`).join('')||'<tr><td colspan="4" class="muted">No records</td></tr>'}</tbody></table>`;
  };
  refresh();
  let stream=null;
  $('#start-cam').onclick = async ()=>{
    try{ stream = await navigator.mediaDevices.getUserMedia({video:true}); $('#cam').srcObject = stream; toast('Camera started'); }
    catch(e){ toast('Camera unavailable: '+e.message,'warn'); }
  };
  $('#scan-now').onclick = async ()=>{
    const scanButton = $('#scan-now');
    const ring = $('#scan-ring');
    const status = $('#scan-status');
    const setDot=(id,cls,text)=>{
      $('#s-'+id).className='dotind '+cls;
      $('#s-'+id+'-text').textContent=text;
      const row = $(`[data-step="${id}"]`);
      if(row) row.className = 'check step ' + cls;
    };
    const applyVerification = result => {
      const v = result.verification || {};
      setDot('face', v.identity ? 'ok' : 'bad', v.identity ? 'Matched: '+ME.name : 'Not verified');
      setDot('loc', v.location ? 'ok' : 'bad', v.location ? `${Math.round(v.distance_m || 0)} m from campus center` : result.reason || 'Location failed');
      setDot('time', v.time ? 'ok' : 'bad', v.time ? 'Within window' : result.reason || 'Time failed');
      $('#scan-result-panel').innerHTML = `
        <h3>Scan Result</h3>
        <div class="result-grid">
          <div>${v.identity?'<span class="badge green">Identity Verified</span>':'<span class="badge red">Identity Failed</span>'}</div>
          <div>${v.location?'<span class="badge green">Location Verified</span>':'<span class="badge red">Location Failed</span>'}</div>
          <div>${v.time?'<span class="badge green">Time Verified</span>':'<span class="badge red">Time Failed</span>'}</div>
          <div>${result.ok?'<span class="badge green">Final Result: Marked</span>':`<span class="badge ${result.duplicate?'amber':'red'}">Final Result: ${escapeHtml(result.duplicate?'Duplicate Blocked':'Rejected')}</span>`}</div>
        </div>
        <p class="muted">${escapeHtml(result.message || result.reason || v.note || '')}</p>
        <div class="ai-note">${escapeHtml(result.ai_face_analysis || 'AI face analysis unavailable.')}</div>
        ${(result.warnings||[]).length?`<div class="warning-box">${escapeHtml(result.warnings.join(' '))}</div>`:''}`;
    };
    setBusy(scanButton, true, 'Verifying...');
    ring.classList.add('active');
    status.textContent = 'Capturing identity and checking campus rules...';
    let faceOk=false;
    if(stream){
      const v=$('#cam'),c=$('#snap');c.width=v.videoWidth||320;c.height=v.videoHeight||240;
      c.getContext('2d').drawImage(v,0,0,c.width,c.height);
      faceOk=true;
    } else {
      faceOk=true; // simulated identity = logged-in user
    }
    setDot('face', faceOk?'ok':'bad', faceOk?'Matched: '+ME.name:'No face detected');
    let lat=null,lng=null;
    try{ const p = await getLocation(); lat=p.coords.latitude; lng=p.coords.longitude; setDot('loc','pending','Checking GPS...'); }
    catch(e){ setDot('loc','bad','GPS unavailable'); }
    setDot('time','pending','Checking clock...');
    try{
      const r = await api('/api/attendance/scan',{method:'POST',body:JSON.stringify({lat,lng,face_ok:faceOk})});
      if(r.ok){
        applyVerification(r);
        status.textContent = 'Attendance completed with all checks verified.';
        toast(r.message); refresh();
      } else {
        applyVerification(r);
        status.textContent = r.duplicate ? 'Duplicate attempt blocked.' : r.reason;
        if(r.suspicious || (r.warnings||[]).length) toast((r.warnings||[r.reason]).join(' '),'warn');
        else toast(r.reason,'err');
      }
    }catch(e){ status.textContent = e.message; toast(e.message,'err'); }
    finally{
      ring.classList.remove('active');
      setBusy(scanButton, false);
    }
  };
}

// ---- Events ----
async function pageEvents(){
  const root = $('#page');
  const data = await api('/api/events');
  const canCreate = ME.role!=='student';
  root.innerHTML = `
    <div class="toolbar">
      <div class="muted">${(data.items||[]).length} event(s)</div>
      ${canCreate?'<button id="new-evt" class="btn glow">New Event</button>':''}
    </div>
    <div class="grid cols-2">
      ${(data.items||[]).map(e=>`
        <div class="card">
          <h3>${escapeHtml(e.title)}</h3>
          <div><b>${e.event_date}</b> - ${escapeHtml(e.location||'-')}</div>
          <p class="muted">${escapeHtml(e.description||'')}</p>
          <div class="row" style="margin-top:8px">
            <span class="badge gray">${e.registered} registered</span>
            ${e.me_registered?'<span class="badge green">You: registered</span>':''}
            ${e.me_checked_in?'<span class="badge green">Checked-in</span>':''}
          </div>
          <div class="row" style="margin-top:10px">
            ${!e.me_registered?`<button class="btn small" data-reg="${e.id}">Register</button>`:''}
            ${e.me_registered && !e.me_checked_in?`<button class="btn small glow" data-chk="${e.id}">Check-in</button>`:''}
          </div>
        </div>`).join('') || '<div class="muted">No events yet.</div>'}
    </div>`;
  if(canCreate) $('#new-evt').onclick = ()=>{
    openModal('Create Event', `
      <form id="ef" class="form">
        <label>Title<input name="title" required/></label>
        <label>Date<input type="date" name="event_date" required/></label>
        <label>Location<input name="location"/></label>
        <label>Description<textarea name="description"></textarea></label>
        <button class="btn glow" type="submit">Create</button>
      </form>`);
    $('#ef').onsubmit = async ev=>{ev.preventDefault();
      const fd=Object.fromEntries(new FormData(ev.target));
      await api('/api/events',{method:'POST',body:JSON.stringify(fd)});
      $('#modal').classList.add('hidden'); toast('Event created'); pageEvents();
    };
  };
  $$('[data-reg]').forEach(b=>b.onclick=async()=>{await api(`/api/events/${b.dataset.reg}/register`,{method:'POST'});toast('Registered');pageEvents();});
  $$('[data-chk]').forEach(b=>b.onclick=async()=>{
    let lat=null,lng=null; try{const p=await getLocation();lat=p.coords.latitude;lng=p.coords.longitude;}catch(_){}
    const r=await api(`/api/events/${b.dataset.chk}/checkin`,{method:'POST',body:JSON.stringify({lat,lng,face_ok:true})});
    if(r.ok){toast('Checked in');pageEvents();}else toast(r.reason,'err');
  });
}

// ---- Complaints ----
async function pageComplaints(){
  const root = $('#page');
  const d = await api('/api/complaints');
  root.innerHTML = `
    <div class="toolbar">
      <div class="muted">${(d.items||[]).length} complaint(s)</div>
      <button id="new-c" class="btn glow">New Complaint</button>
    </div>
    <div class="list">
      ${(d.items||[]).map(c=>`
        <div class="list-row">
          <div><b>${escapeHtml(c.subject)}</b><div class="meta">${c.user_name?escapeHtml(c.user_name)+' - ':''}${c.created_at}</div><div style="margin-top:4px">${escapeHtml(c.body)}</div><div class="row" style="margin-top:8px"><span class="badge gray">AI: ${escapeHtml(c.category||'Personal')}</span><span class="badge ${(c.priority||'Low')==='High'?'red':(c.priority||'Low')==='Medium'?'amber':'green'}">${escapeHtml(c.priority||'Low')}</span><span class="muted">${escapeHtml(c.ai_summary||'')}</span></div></div>
          <div class="row">
            <span class="badge ${c.status==='resolved'?'green':'amber'}">${c.status}</span>
            ${ME.role!=='student' && c.status!=='resolved'?`<button class="btn small" data-res="${c.id}">Resolve</button>`:''}
          </div>
        </div>`).join('') || '<div class="muted">No complaints yet.</div>'}
    </div>`;
  $('#new-c').onclick = ()=>{
    openModal('Submit Complaint',`<form id="cf" class="form"><label>Subject<input name="subject" required/></label><label>Details<textarea name="body" required></textarea></label><button class="btn glow">Submit</button></form>`);
    $('#cf').onsubmit = async ev=>{ev.preventDefault();
      const fd=Object.fromEntries(new FormData(ev.target));
      const r = await api('/api/complaints',{method:'POST',body:JSON.stringify(fd)});
      $('#modal').classList.add('hidden'); toast(`Classified as ${r.category} / ${r.priority}`); pageComplaints();
    };
  };
  $$('[data-res]').forEach(b=>b.onclick=async()=>{await api(`/api/complaints/${b.dataset.res}/resolve`,{method:'POST'});toast('Resolved');pageComplaints();});
}

// ---- SOS ----
async function pageSos(){
  const root = $('#page');
  const d = await api('/api/sos');
  root.innerHTML = `<div class="card"><h3>SOS Requests</h3><table><thead><tr><th>User</th><th>Time</th><th>AI Alert</th><th>Location</th><th>Status</th><th></th></tr></thead><tbody>
    ${(d.items||[]).map(s=>`<tr><td>${escapeHtml(s.user_name)}</td><td>${s.created_at}</td><td>${escapeHtml(s.message||'Emergency')}</td><td>${s.lat?s.lat.toFixed(4)+', '+s.lng.toFixed(4):'-'}</td><td><span class="badge ${s.resolved?'green':'red'}">${s.resolved?'resolved':'OPEN'}</span></td><td>${!s.resolved?`<button class="btn small" data-sres="${s.id}">Resolve</button>`:''}</td></tr>`).join('')||'<tr><td colspan="6" class="muted">No SOS</td></tr>'}
    </tbody></table></div>`;
  $$('[data-sres]').forEach(b=>b.onclick=async()=>{await api(`/api/sos/${b.dataset.sres}/resolve`,{method:'POST'});toast('Resolved');pageSos();});
}

// ---- Wellness ----
async function pageWellness(){
  const u = await api('/api/users');
  $('#page').innerHTML = `<div class="card"><h3>Student Wellness</h3><table><thead><tr><th>Name</th><th>Email</th><th>Status</th><th>Update</th></tr></thead><tbody>
    ${(u.items||[]).filter(x=>x.role==='student').map(s=>`<tr><td>${escapeHtml(s.name)}</td><td>${escapeHtml(s.email)}</td><td><span class="badge ${s.wellness==='Normal'?'green':'amber'}">${s.wellness}</span></td>
      <td><select data-wid="${s.id}"><option ${s.wellness==='Normal'?'selected':''}>Normal</option><option ${s.wellness!=='Normal'?'selected':''}>Potentially Unwell</option></select></td></tr>`).join('')}
    </tbody></table></div>`;
  $$('[data-wid]').forEach(sel=>sel.onchange=async()=>{await api('/api/wellness/'+sel.dataset.wid,{method:'POST',body:JSON.stringify({status:sel.value})});toast('Updated');});
}

// ---- Academics ----
async function pageAcademics(){
  const u = await api('/api/users');
  const students = (u.items||[]).filter(x=>x.role==='student');
  $('#page').innerHTML = `
    <div class="card">
      <h3>Marks & Academic Risk</h3>
      <table><thead><tr><th>Student</th><th>Marks</th><th>Attendance</th><th>Trust</th><th>Risk</th><th>Reason</th><th>Admin Update</th></tr></thead><tbody>
      ${(students || []).map(s=>`<tr>
        <td><b>${escapeHtml(s.name)}</b><div class="meta">${escapeHtml(s.email)}</div></td>
        <td><span class="badge ${performanceClass(s.marks)}">${s.marks}%</span>${metricBar(s.marks)}</td>
        <td>${s.attendance_percent}%</td>
        <td><span class="badge ${trustClass(s.trust_score)}">${s.trust_score}</span>${metricBar(s.trust_score)}</td>
        <td>${riskBadge(s.risk_label)}</td>
        <td>${escapeHtml(s.explanation)}</td>
        <td><div class="marks-edit"><input type="number" min="0" max="100" value="${s.marks}" data-mid="${s.id}" /><button class="btn small" data-msave="${s.id}">Save</button><span class="muted" data-mmsg="${s.id}"></span></div></td>
      </tr>`).join('')}
      </tbody></table>
    </div>`;
  $$('[data-msave]').forEach(btn=>btn.onclick=async()=>{
    const input = $(`[data-mid="${btn.dataset.msave}"]`);
    const msg = $(`[data-mmsg="${btn.dataset.msave}"]`);
    const value = Number(input.value);
    if(!Number.isFinite(value) || value < 0 || value > 100){
      input.focus();
      if(msg) msg.textContent = '0-100 only';
      toast('Marks must be between 0 and 100','err');
      return;
    }
    setBusy(btn, true, 'Saving...');
    try{
      const r = await api(`/api/marks/${btn.dataset.msave}`,{method:'POST',body:JSON.stringify({marks:input.value})});
      if(msg) msg.textContent = 'Saved';
      toast(`Marks updated to ${r.academic.marks}%`);
      pageAcademics();
    }catch(e){ toast(e.message,'err'); }
    finally{ setBusy(btn, false); }
  });
}

// ---- Security ----
async function pageSecurity(){
  const a = await api('/api/analytics');
  const rapid = a.anomalies.filter(s=>s.suspicious).length;
  const failed = a.anomalies.filter(s=>s.result==='fail').length;
  $('#page').innerHTML = `
    <div class="grid kpis">
      <div class="card kpi"><h3>Suspicious Attempts</h3><div class="value danger-text">${rapid}</div><div class="sub">rapid scans, distant GPS, spoof risk</div></div>
      <div class="card kpi"><h3>Failed Verifications</h3><div class="value danger-text">${failed}</div><div class="sub">identity/location/time failures</div></div>
    </div>
    <div class="card" style="margin-top:14px"><h3>Anomaly & Audit Log</h3><table><thead><tr><th>Time</th><th>User</th><th>Result</th><th>Reason</th><th>Flag</th></tr></thead><tbody>
    ${(a.anomalies||[]).map(s=>`<tr><td>${s.created_at}</td><td>${escapeHtml(s.user_name)}</td><td><span class="badge ${s.result==='success'?'green':s.result==='duplicate'?'amber':'red'}">${s.result}</span></td><td>${escapeHtml(s.reason||'')}</td><td>${s.suspicious?'<span class="badge red">SUSPICIOUS</span>':'<span class="badge gray">Logged</span>'}</td></tr>`).join('')||'<tr><td colspan="5" class="muted">Nothing flagged</td></tr>'}
    </tbody></table></div>`;
}

// ---- Emergency ----
async function pageEmergency(){
  const s = await api('/api/emergency/status');
  $('#page').innerHTML = `
    <div class="card">
      <h3>Global Alert</h3>
      <div class="ai-note">${escapeHtml(s.ai_summary || '')}</div>
      <div class="row">
        ${s.active?`<span class="badge red">ACTIVE</span><div>${escapeHtml(s.message||'')}</div><button id="e-stop" class="btn">Stop Emergency</button>`
        :`<input id="e-msg" placeholder="Emergency message"/><button id="e-start" class="btn danger">Trigger Emergency</button>`}
      </div>
    </div>
    <div class="grid cols-2" style="margin-top:14px">
      <div class="card"><h3>Present Today (${(s.present||[]).length})</h3><div class="list">${(s.present||[]).map(p=>`<div class="list-row"><b>${escapeHtml(p.name)}</b><span class="badge green">Present</span></div>`).join('')||'<div class="muted">None</div>'}</div></div>
      <div class="card"><h3>Missing (${(s.missing||[]).length})</h3><div class="list">${(s.missing||[]).map(p=>`<div class="list-row"><b>${escapeHtml(p.name)}</b><span class="badge red">Missing</span></div>`).join('')||'<div class="muted">All accounted for</div>'}</div></div>
    </div>`;
  if(s.active) $('#e-stop').onclick=async()=>{await api('/api/emergency/stop',{method:'POST'});toast('Emergency cleared');location.reload();};
  else $('#e-start').onclick=async()=>{await api('/api/emergency/start',{method:'POST',body:JSON.stringify({message:$('#e-msg').value||'Campus emergency'})});toast('Emergency triggered');location.reload();};
}

// ---- Settings ----
async function pageSettings(){
  const me = await api('/api/me');
  SETTINGS = me.settings;
  $('#page').innerHTML = `
    <div class="card">
      <h3>Dev Toggles</h3>
      <div class="row">
        <label class="switch"><input type="checkbox" id="geo" ${SETTINGS.geo_bypass?'checked':''}/> Bypass geofence</label>
        <label class="switch"><input type="checkbox" id="time" ${SETTINGS.time_bypass?'checked':''}/> Bypass time window</label>
      </div>
      <p class="muted" style="margin-top:10px">Use only for testing. Real attendance requires being within 250m of campus during 09:00-09:15.</p>
    </div>`;
  const save = async ()=>{ await api('/api/settings',{method:'POST',body:JSON.stringify({geo_bypass:$('#geo').checked,time_bypass:$('#time').checked})}); toast('Saved'); };
  $('#geo').onchange = save; $('#time').onchange = save;
}
