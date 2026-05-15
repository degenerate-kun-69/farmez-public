//chat.js
/* ================================================================
   STATE
================================================================ */
const API = window.location.origin;
async function checkSession() {
  try {
    const res = await fetch(`${API}/api/auth/me`);
    const data = await res.json();
    if (data.success && data.user) { currentUser = data.user; enterApp(); }
    else showAuthOverlay();
  } catch(e) { showAuthOverlay(); }
}
let sessionId = 'sess_' + Date.now() + '_' + Math.random().toString(36).slice(2, 9);
let currentUser = null;
let chats = {};
let currentChatId = null;
let currentMessages = [];
let mediaRecorder, audioChunks = [], isRecording = false;
let sensorPollInterval = null;
let isStreaming = false;
let ragSetupLoaded = false;
let userLocation = null;
let weatherFillInProgress = false;
let lastWeatherFetchAt = 0;
const TTS_STORAGE_KEY = 'farmez_tts_enabled';
let ttsEnabled = true;

/* ================================================================
   AUTH
================================================================ */
function switchTab(tab) {
  document.querySelectorAll('.auth-tab').forEach((t, i) => {
    t.classList.toggle('active', (i === 0 && tab === 'login') || (i === 1 && tab === 'register'));
  });
  document.getElementById('login-form').style.display = tab === 'login' ? 'flex' : 'none';
  document.getElementById('register-form').style.display = tab === 'register' ? 'flex' : 'none';
}

function showAuthError(formName, msg) {
  const el = document.getElementById(formName + '-error');
  el.textContent = msg; el.classList.add('show');
}

function clearAuthError(formName) {
  document.getElementById(formName + '-error').classList.remove('show');
}

async function handleLogin(e) {
  e.preventDefault();
  clearAuthError('login');
  const btn = document.getElementById('login-btn');
  btn.disabled = true; btn.textContent = 'Signing in…';
  const id = document.getElementById('login-id').value.trim();
  const pw = document.getElementById('login-password').value;
  try {
    const res = await fetch(`${API}/api/auth/login`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ username_or_email: id, password: pw })
    });
    const data = await res.json();
    if (data.success) { currentUser = data.user; enterApp(); }
    else showAuthError('login', data.error || 'Login failed.');
  } catch (err) { showAuthError('login', 'Cannot reach server.'); }
  btn.disabled = false; btn.textContent = 'Sign In';
}

async function handleRegister(e) {
  e.preventDefault();
  clearAuthError('register');
  const btn = document.getElementById('register-btn');
  btn.disabled = true; btn.textContent = 'Creating…';
  const username = document.getElementById('reg-username').value.trim();
  const email = document.getElementById('reg-email').value.trim();
  const password = document.getElementById('reg-password').value;
  const cropName = document.getElementById('reg-crop').value.trim();
  const plantDate = document.getElementById('reg-plant-date').value;
  const soilType = document.getElementById('reg-soil').value;
  try {
    const res = await fetch(`${API}/api/auth/register`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        username,
        email,
        password,
        crop_name: cropName,
        plant_date: plantDate,
        soil_type: soilType
      })
    });
    const data = await res.json();
    if (data.success) {
      // auto-login after register
      const lr = await fetch(`${API}/api/auth/login`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ username_or_email: username, password })
      });
      const ld = await lr.json();
      if (ld.success) { currentUser = ld.user; enterApp(); }
    } else showAuthError('register', data.error || 'Registration failed.');
  } catch (err) { showAuthError('register', 'Cannot reach server.'); }
  btn.disabled = false; btn.textContent = 'Create Account';
}

async function handleLogout() {
  try { await fetch(`${API}/api/auth/logout`, { method: 'POST' }); } catch (e) { }
  currentUser = null;
  if (sensorPollInterval) clearInterval(sensorPollInterval);
  // show overlay with blur
  showAuthOverlay();
}

function enterApp() {
  // hide overlay + remove blur
  hideAuthOverlay();
  // set user info in sidebar
  const initial = (currentUser.username || '?')[0].toUpperCase();
  document.getElementById('user-avatar-letter').textContent = initial;
  document.getElementById('user-display-name').textContent = currentUser.username || 'User';
  requestLocationPermission();
  // start sensor polling
  fetchSensor();
  sensorPollInterval = setInterval(fetchSensor, 60000);
  loadSavedChats();
}

async function loadSavedChats() {
  try {
    const res = await fetch(`${API}/api/history`);
    const data = await res.json();
    if (!data.success || !data.sessions) {
      newChat();
      return;
    }

    chats = {};
    const sessionEntries = Object.entries(data.sessions);
    sessionEntries.forEach(([sid, msgs]) => {
      const mapped = (msgs || []).map(m => ({
        sender: m.sender,
        content: m.content,
        timestamp: m.timestamp
      }));

      const firstUser = mapped.find(m => m.sender === 'user');
      const titleText = firstUser?.content || 'New Chat';
      chats[sid] = {
        title: titleText.slice(0, 40) + (titleText.length > 40 ? '…' : ''),
        messages: mapped,
        updatedAt: mapped[mapped.length - 1]?.timestamp || ''
      };
    });

    if (sessionEntries.length === 0) {
      newChat();
      return;
    }

    const sortedIds = Object.keys(chats).sort((a, b) => {
      const ta = chats[a].updatedAt || '';
      const tb = chats[b].updatedAt || '';
      return tb.localeCompare(ta);
    });

    loadChat(sortedIds[0]);
    updateChatList();
  } catch (e) {
    newChat();
  }
}

function showAuthOverlay() {
  const overlay = document.getElementById('auth-overlay');
  const appShell = document.getElementById('app-shell');
  appShell.classList.add('blurred');
  overlay.classList.remove('hiding');
  overlay.classList.add('active');
}

function hideAuthOverlay() {
  const overlay = document.getElementById('auth-overlay');
  const appShell = document.getElementById('app-shell');
  // animate out
  overlay.classList.add('hiding');
  setTimeout(() => {
    overlay.classList.remove('active', 'hiding');
    appShell.classList.remove('blurred');
  }, 260); // matches CSS transition duration
}
/*  IMP IMP UNCOMMENT LATER LABUBU /
// Check existing session on page load
async function checkSession() {
  try {
    const res  = await fetch(`${API}/api/auth/me`);
    const data = await res.json();
    if (data.success && data.user) {
      currentUser = data.user;
      enterApp();   // already logged in — skip overlay
      return;
    }
  } catch(e) { /* not logged in / }
  // no session — show overlay
  showAuthOverlay();
}*/
/* ================================================================
   SENSOR
================================================================ */
async function fetchSensor(forceNew = false) {
  try {
    const url = forceNew ? `${API}/api/sensor?force_new=true` : `${API}/api/sensor`;
    const res = await fetch(url);
    const d = await res.json();
    if (d.success && d.data) {
      const s = d.data;
      const temp = s.temperature?.toFixed(1) || '--';
      const hum = s.humidity?.toFixed(1) || '--';
      const mois = s.moisture?.toFixed(1) || '--';
      // top bar
      document.getElementById('s-temp').textContent = temp;
      document.getElementById('s-hum').textContent = hum;
      document.getElementById('s-mois').textContent = mois;
      document.getElementById('s-crop').textContent = s.crop_type || '--';
      // modal
      document.getElementById('m-temp').textContent = temp;
      document.getElementById('m-hum').textContent = hum;
      document.getElementById('m-mois').textContent = mois;
      document.getElementById('m-soil').textContent = s.soil_type || '--';
      document.getElementById('m-crop').textContent = s.crop_type || '--';
      document.getElementById('m-bat').textContent = s.battery_level || '--';

      updateNpkDisplay(s);

      const missing = Array.isArray(s.missing_fields) ? s.missing_fields : [];
      const npkMissing = s.npk_requires_manual_input || missing.includes('npk');
      if (npkMissing) {
        showNpkWarning(s.npk_warning || 'Sensor not working, please check');
      } else {
        hideNpkWarning();
      }

      const weatherFilled = await autoFillMissingFromWeather(missing, s);
      const remainingMissing = missing.filter((field) => field !== 'npk' && !weatherFilled.includes(field));
      if (s.requires_manual_input && remainingMissing.length > 0) {
        showManualSensorModal(remainingMissing);
      }
    }
  } catch (e) { }
}

function showSensorModal() {
  fetchSensor();
  document.getElementById('sensor-modal-overlay').classList.add('show');
}
function closeSensorModalBtn() {
  document.getElementById('sensor-modal-overlay').classList.remove('show');
}
function closeSensorModal(e) {
  if (e.target === document.getElementById('sensor-modal-overlay')) closeSensorModalBtn();
}

function requestLocationPermission() {
  if (!navigator.geolocation) return;
  navigator.geolocation.getCurrentPosition(
    (pos) => {
      userLocation = {
        lat: pos.coords.latitude,
        lon: pos.coords.longitude
      };
    },
    () => { },
    { enableHighAccuracy: false, timeout: 8000, maximumAge: 600000 }
  );
}

async function fetchWeatherForLocation() {
  if (!userLocation) return null;
  const { lat, lon } = userLocation;
  const url = `https://api.open-meteo.com/v1/forecast?latitude=${encodeURIComponent(lat)}&longitude=${encodeURIComponent(lon)}&current=temperature_2m,relative_humidity_2m&hourly=soil_temperature_0cm,soil_moisture_0_7cm&forecast_days=1&timezone=auto`;
  try {
    const res = await fetch(url);
    if (!res.ok) return null;
    return await res.json();
  } catch (e) {
    return null;
  }
}

async function autoFillMissingFromWeather(missingFields, sensorData) {
  if (!userLocation || weatherFillInProgress) return [];
  const targets = missingFields.filter((field) => field === 'soil_temp' || field === 'soil_moisture');
  if (!Number.isFinite(sensorData?.humidity)) {
    targets.push('humidity');
  }
  if (targets.length === 0) return [];

  const now = Date.now();
  if (now - lastWeatherFetchAt < 120000) return [];

  weatherFillInProgress = true;
  lastWeatherFetchAt = now;

  const payload = await fetchWeatherForLocation();
  weatherFillInProgress = false;
  if (!payload) return [];

  const values = {};
  const current = payload.current || {};
  const hourly = payload.hourly || {};
  const hourlyTemp = Array.isArray(hourly.soil_temperature_0cm) ? hourly.soil_temperature_0cm[0] : null;
  const hourlyMoisture = Array.isArray(hourly.soil_moisture_0_7cm) ? hourly.soil_moisture_0_7cm[0] : null;

  if (targets.includes('soil_temp')) {
    const tempValue = Number.isFinite(hourlyTemp) ? hourlyTemp : current.temperature_2m;
    if (Number.isFinite(tempValue)) values.soil_temp = Number(tempValue);
  }

  if (targets.includes('soil_moisture') && Number.isFinite(hourlyMoisture)) {
    values.soil_moisture = Number(hourlyMoisture);
  }

  if (targets.includes('humidity')) {
    const humidityValue = current.relative_humidity_2m;
    if (Number.isFinite(humidityValue)) values.humidity = Number(humidityValue);
  }

  if (Object.keys(values).length === 0) return [];

  try {
    const res = await fetch(`${API}/api/sensor/manual-input`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ values })
    });
    const data = await res.json();
    if (data.success) {
      setTimeout(() => fetchSensor(true), 2000);
      return Object.keys(values);
    }
  } catch (e) { }

  return [];
}

function showManualSensorModal(missingFields) {
  const overlay = document.getElementById('manual-sensor-modal');
  const form = document.getElementById('manual-sensor-form');
  form.innerHTML = '';
  missingFields.forEach((field) => {
    const label = document.createElement('label');
    label.className = 'field-label';
    label.textContent = field.replace(/_/g, ' ');

    const input = document.createElement('input');
    input.className = 'field-input';
    input.type = 'number';
    input.step = 'any';
    input.required = true;
    input.name = field;

    const group = document.createElement('div');
    group.className = 'field-group';
    group.appendChild(label);
    group.appendChild(input);
    form.appendChild(group);
  });

  const submit = document.createElement('button');
  submit.className = 'auth-btn';
  submit.type = 'submit';
  submit.textContent = 'Submit Values';
  form.appendChild(submit);

  overlay.classList.add('show');
}

function updateNpkDisplay(sensorData) {
  const npk = sensorData?.npk || {};
  const nVal = Number.isFinite(npk.nitrogen) ? npk.nitrogen.toFixed(1) : '--';
  const pVal = Number.isFinite(npk.phosphorus) ? npk.phosphorus.toFixed(1) : '--';
  const kVal = Number.isFinite(npk.potassium) ? npk.potassium.toFixed(1) : '--';
  document.getElementById('npk-values').textContent = `N: ${nVal}  P: ${pVal}  K: ${kVal}`;
}

function showNpkWarning(message) {
  const warning = document.getElementById('npk-warning');
  const form = document.getElementById('npk-form');
  warning.textContent = `⚠ ${message}`;
  warning.classList.add('active');
  form.classList.add('active');
}

function hideNpkWarning() {
  const warning = document.getElementById('npk-warning');
  const form = document.getElementById('npk-form');
  warning.textContent = '';
  warning.classList.remove('active');
  form.classList.remove('active');
}

async function submitNpk(e) {
  e.preventDefault();
  const nVal = document.getElementById('npk-n').value;
  const pVal = document.getElementById('npk-p').value;
  const kVal = document.getElementById('npk-k').value;
  if (nVal === '' || pVal === '' || kVal === '') return;

  try {
    const res = await fetch(`${API}/api/sensor/npk`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        nitrogen: Number(nVal),
        phosphorus: Number(pVal),
        potassium: Number(kVal)
      })
    });
    const data = await res.json();
    if (data.success) {
      document.getElementById('npk-n').value = '';
      document.getElementById('npk-p').value = '';
      document.getElementById('npk-k').value = '';
      hideNpkWarning();
      fetchSensor();
    }
  } catch (e) { }
}

function closeManualSensorModalBtn() {
  document.getElementById('manual-sensor-modal').classList.remove('show');
}

function closeManualSensorModal(e) {
  if (e.target === document.getElementById('manual-sensor-modal')) closeManualSensorModalBtn();
}

async function submitManualSensorInput(e) {
  e.preventDefault();
  const form = document.getElementById('manual-sensor-form');
  const values = {};
  Array.from(form.elements).forEach((el) => {
    if (el.name) values[el.name] = el.value === '' ? null : Number(el.value);
  });

  try {
    const res = await fetch(`${API}/api/sensor/manual-input`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ values })
    });
    const data = await res.json();
    if (data.success) {
      closeManualSensorModalBtn();
      setTimeout(() => fetchSensor(true), 2000);
    }
  } catch (e) { }
}

/* ================================================================
   RAG METRICS MODAL
================================================================ */
function openRagMetricsModal() {
  document.getElementById('rag-metrics-modal-overlay').classList.add('show');
  if (!ragSetupLoaded) {
    loadRagMetricsSetup();
  }
}

function closeRagMetricsModalBtn() {
  document.getElementById('rag-metrics-modal-overlay').classList.remove('show');
}

function closeRagMetricsModal(e) {
  if (e.target === document.getElementById('rag-metrics-modal-overlay')) {
    closeRagMetricsModalBtn();
  }
}

async function loadRagMetricsSetup() {
  const meta = document.getElementById('rag-meta');
  const select = document.getElementById('rag-model-select');
  meta.textContent = 'Loading hardcoded prompt and scenario...';
  try {
    const res = await fetch(`${API}/api/rag-metrics/setup`);
    const payload = await res.json();
    if (!payload.success) {
      meta.textContent = payload.error || 'Could not load RAG setup.';
      return;
    }

    const setup = payload.data || {};
    const models = setup.available_models || [setup.default_model || 'gpt-oss:20b'];
    const defaultModel = setup.default_model || models[0];
    select.innerHTML = '';
    models.forEach((model) => {
      const opt = document.createElement('option');
      opt.value = model;
      opt.textContent = model;
      if (model === defaultModel) opt.selected = true;
      select.appendChild(opt);
    });

    const s = setup.scenario || {};
    meta.textContent = `Prompt hardcoded for Wheat | NPK ${s.nitrogen ?? '-'},${s.phosphorous ?? '-'},${s.potassium ?? '-'} | Temp ${s.temperature ?? '-'}C | Humidity ${s.humidity ?? '-'}% | Moisture ${s.moisture ?? '-'}%`;
    ragSetupLoaded = true;
    await runRagEvaluation();
  } catch (err) {
    meta.textContent = 'Could not connect to RAG metrics endpoints.';
  }
}

function renderRagSummary(summary = {}) {
  const metrics = [
    ['Hallucination Rate', summary.avg_hallucination_rate],
    ['Tool-Value Score', summary.avg_tool_value_score],
    ['Faithfulness', summary.avg_faithfulness],
    ['Answer Relevancy', summary.avg_answer_relevancy],
    ['Context Precision', summary.avg_context_precision],
    ['Context Recall', summary.avg_context_recall],
  ];

  const grid = document.getElementById('rag-summary-grid');
  grid.innerHTML = metrics
    .map(([name, value]) => {
      const num = Number(value);
      const shown = Number.isFinite(num) ? num.toFixed(3) : 'N/A';
      return `<div class="rag-kpi"><div class="rag-kpi-label">${escapeHtml(name)}</div><div class="rag-kpi-value">${shown}</div></div>`;
    })
    .join('');
}

async function runRagEvaluation() {
  const btn = document.getElementById('rag-run-btn');
  const meta = document.getElementById('rag-meta');
  const model = document.getElementById('rag-model-select').value;

  btn.disabled = true;
  btn.textContent = 'Running...';
  meta.textContent = `Evaluating model ${model}...`;

  try {
    const res = await fetch(`${API}/api/rag-metrics/evaluate`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ model, refresh: true })
    });
    const payload = await res.json();
    if (!payload.success) {
      meta.textContent = payload.error || 'Evaluation failed.';
      return;
    }

    const data = payload.data || {};
    renderRagSummary(data.summary || {});
    meta.textContent = `Model ${model} | RAGAS status: ${data.ragas_status || 'unknown'} | Generated: ${data.generated_at || '-'}`;

    const ts = Date.now();
    document.getElementById('rag-quality-chart').src = `${API}/api/rag-metrics/quality.png?model=${encodeURIComponent(model)}&refresh=true&t=${ts}`;
    document.getElementById('rag-token-chart').src = `${API}/api/rag-metrics/tokens.png?model=${encodeURIComponent(model)}&refresh=false&t=${ts}`;
  } catch (err) {
    meta.textContent = 'Evaluation failed. Please ensure Ollama is running and model exists.';
  } finally {
    btn.disabled = false;
    btn.textContent = 'Run Evaluation';
  }
}

/* ================================================================
   CHAT
================================================================ */
function newChat() {
  currentChatId = 'sess_' + Date.now() + '_' + Math.random().toString(36).slice(2, 9);
  currentMessages = [];
  chats[currentChatId] = { title: 'New Chat', messages: [], updatedAt: new Date().toISOString() };
  sessionId = currentChatId;
  document.getElementById('chat-inner').innerHTML = buildEmptyState();
  updateChatList();
}

function buildEmptyState() {
  return `<div class="empty-state" id="empty-state">
    <div class="empty-icon">
      <svg width="28" height="28" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5"><path d="M12 2C6.48 2 2 6.48 2 12s4.48 10 10 10 10-4.48 10-10S17.52 2 12 2z"/><path d="M12 6v6l4 2"/></svg>
    </div>
    <div class="empty-title">What can I help with?</div>
    <div class="empty-sub">Ask about fertilizers, soil health, crop stages, or get real-time sensor insights.</div>
    <div class="quick-prompts">
      <button class="quick-prompt-btn" onclick="quickSend('What fertilizer should I use for my current crop and soil conditions?')">
        <span class="quick-prompt-label">Fertilizer</span></button>
      <button class="quick-prompt-btn" onclick="quickSend('What are the current sensor readings and what do they mean for my farm?')">
        <span class="quick-prompt-label">Sensor</span></button>
      <button class="quick-prompt-btn" onclick="quickSend('When is the best time to apply fertilizer this week?')">
        <span class="quick-prompt-label">Timing</span></button>
      <button class="quick-prompt-btn" onclick="quickSend('What are sustainable farming practices to reduce environmental impact?')">
        <span class="quick-prompt-label">Sustainability</span></button>
    </div>
  </div>`;
}

function quickSend(text) {
  document.getElementById('prompt').value = text;
  sendMessage();
}

function updateChatList() {
  const ul = document.getElementById('chat-list');
  ul.innerHTML = '';
  Object.entries(chats)
    .sort((a, b) => (b[1].updatedAt || '').localeCompare(a[1].updatedAt || ''))
    .forEach(([id, chat]) => {
      const li = document.createElement('li');
      li.className = 'chat-history-item' + (id === currentChatId ? ' active' : '');
      li.innerHTML = `<span class="chat-dot"></span>${escapeHtml(chat.title)}`;
      li.onclick = () => loadChat(id);
      ul.appendChild(li);
    });
}

function loadChat(id) {
  currentChatId = id;
  sessionId = id;
  currentMessages = chats[id].messages || [];
  const inner = document.getElementById('chat-inner');
  inner.innerHTML = '';
  currentMessages.forEach(m => appendMessage(m.sender, m.content, false));
  updateChatList();
  scrollToBottom();
}

function appendMessage(sender, content, save = true) {
  const empty = document.getElementById('empty-state');
  if (empty) empty.remove();

  const wrapper = document.createElement('div');
  wrapper.className = `message-wrapper ${sender}`;

  const avatar = document.createElement('div');
  avatar.className = `msg-avatar ${sender === 'ai' ? 'ai' : 'user-av'}`;
  avatar.textContent = sender === 'ai'
    ? '✦'
    : (currentUser?.username?.[0]?.toUpperCase() || 'U');

  const bubble = document.createElement('div');
  bubble.className = `message-bubble ${sender === 'ai' ? 'ai' : 'user'}`;
  bubble.innerHTML = sender === 'ai' ? renderMarkdown(content) : escapeHtml(content);

  wrapper.appendChild(avatar);
  wrapper.appendChild(bubble);
  document.getElementById('chat-inner').appendChild(wrapper);

  if (save) {
    currentMessages.push({ sender, content });
    if (chats[currentChatId]) {
      chats[currentChatId].messages = currentMessages;
      chats[currentChatId].updatedAt = new Date().toISOString();
      if (currentMessages.filter(m => m.sender === 'user').length === 1 && sender === 'user') {
        chats[currentChatId].title = content.slice(0, 40) + (content.length > 40 ? '…' : '');
        updateChatList();
      }
    }
  }
  scrollToBottom();
  if (sender === 'ai' && save) {
    speakText(content);
  }
  return wrapper;
}

function addLoadingBubble() {
  const empty = document.getElementById('empty-state');
  if (empty) empty.remove();

  const wrapper = document.createElement('div');
  wrapper.className = 'message-wrapper ai';
  wrapper.id = 'loading-bubble';

  const avatar = document.createElement('div');
  avatar.className = 'msg-avatar ai';
  avatar.textContent = '✦';

  const bubble = document.createElement('div');
  bubble.className = 'message-bubble ai';
  bubble.innerHTML = `<div class="typing-indicator"><span></span><span></span><span></span></div>`;

  wrapper.appendChild(avatar);
  wrapper.appendChild(bubble);
  document.getElementById('chat-inner').appendChild(wrapper);
  scrollToBottom();
}

function removeLoadingBubble() {
  const b = document.getElementById('loading-bubble');
  if (b) b.remove();
}

function addStreamingBubble() {
  const empty = document.getElementById('empty-state');
  if (empty) empty.remove();

  const wrapper = document.createElement('div');
  wrapper.className = 'message-wrapper ai';

  const avatar = document.createElement('div');
  avatar.className = 'msg-avatar ai';
  avatar.textContent = '✦';

  const bubble = document.createElement('div');
  bubble.className = 'message-bubble ai';
  bubble.innerHTML = '<p><em>Thinking...</em></p>';

  wrapper.appendChild(avatar);
  wrapper.appendChild(bubble);
  document.getElementById('chat-inner').appendChild(wrapper);
  scrollToBottom();
  return bubble;
}

function scrollToBottom() {
  const vp = document.getElementById('chat-viewport');
  vp.scrollTop = vp.scrollHeight;
}

async function sendMessage() {
  if (isStreaming) return;
  const ta = document.getElementById('prompt');
  const text = ta.value.trim();
  if (!text) return;
  ta.value = ''; autoResize(ta);

  appendMessage('user', text);
  const streamBubble = addStreamingBubble();
  document.getElementById('send-btn').disabled = true;
  isStreaming = true;

  try {
    const res = await fetch(`${API}/api/chat/stream`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ message: text, session_id: sessionId })
    });

    if (!res.ok || !res.body) {
      let errMsg = 'Something went wrong.';
      try {
        const data = await res.json();
        errMsg = data.error || errMsg;
      } catch (e) { }
      streamBubble.innerHTML = renderMarkdown('⚠️ Error: ' + errMsg);
      currentMessages.push({ sender: 'ai', content: '⚠️ Error: ' + errMsg });
      return;
    }

    const reader = res.body.getReader();
    const decoder = new TextDecoder('utf-8');
    let buffer = '';
    let fullText = '';

    while (true) {
      const { done, value } = await reader.read();
      if (done) break;

      buffer += decoder.decode(value, { stream: true });
      const events = buffer.split('\n\n');
      buffer = events.pop() || '';

      events.forEach(evt => {
        const dataLine = evt.split('\n').find(line => line.startsWith('data: '));
        if (!dataLine) return;

        try {
          const payload = JSON.parse(dataLine.slice(6));
          if (payload.type === 'token') {
            fullText += payload.token || '';
            streamBubble.innerHTML = renderMarkdown(fullText);
            scrollToBottom();
          } else if (payload.type === 'error') {
            fullText = '⚠️ Error: ' + (payload.error || 'Streaming failed.');
            streamBubble.innerHTML = renderMarkdown(fullText);
          }
        } catch (e) {
          // Ignore malformed event chunks.
        }
      });
    }

    if (!fullText.trim()) {
      fullText = 'No response received.';
      streamBubble.innerHTML = renderMarkdown(fullText);
    }

    currentMessages.push({ sender: 'ai', content: fullText });
    if (chats[currentChatId]) {
      chats[currentChatId].messages = currentMessages;
      chats[currentChatId].updatedAt = new Date().toISOString();
    }
    updateChatList();
    speakText(fullText);
  } catch (err) {
    streamBubble.innerHTML = renderMarkdown('⚠️ Cannot connect to server. Make sure Flask is running.');
    currentMessages.push({ sender: 'ai', content: '⚠️ Cannot connect to server. Make sure Flask is running.' });
  } finally {
    isStreaming = false;
    document.getElementById('send-btn').disabled = false;
  }
}

/* ================================================================
   RECOMMENDATION SHORTCUT
================================================================ */
async function getRecommendation() {
  if (!currentChatId) newChat();
  quickSend('Give me a fertilizer recommendation based on my current sensor readings.');
}

/* ================================================================
   VOICE
================================================================ */
async function startRecording() {
  if (isRecording) { mediaRecorder?.stop(); return; }

  if (!window.isSecureContext &&
    window.location.hostname !== 'localhost' &&
    window.location.hostname !== '127.0.0.1') {
    alert('Microphone requires HTTPS on network. Access via https:// or localhost.');
    return;
  }
  if (!navigator.mediaDevices?.getUserMedia) {
    alert('Microphone not available in this browser/context.'); return;
  }

  try {
    const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    mediaRecorder = new MediaRecorder(stream);
    audioChunks = [];
    isRecording = true;

    document.getElementById('audio-btn').classList.add('recording');

    document
      .getElementById('recording-backdrop')
      .classList.add('show');

    mediaRecorder.ondataavailable = e => { if (e.data.size > 0) audioChunks.push(e.data); };
    mediaRecorder.onstop = async () => {
      isRecording = false;
      stream.getTracks().forEach(t => t.stop());
      document.getElementById('audio-btn').classList.remove('recording');

      document
        .getElementById('recording-backdrop')
        .classList.remove('show');

      const blob = new Blob(audioChunks, { type: 'audio/webm' });
      addLoadingBubble();
      try {
        const fd = new FormData();
        fd.append('audio', blob, 'rec.webm');
        fd.append('language', 'en-IN');
        const res = await fetch(`${API}/api/transcribe`, { method: 'POST', body: fd });
        const d = await res.json();
        removeLoadingBubble();
        if (d.success) {
          document.getElementById('prompt').value = d.text;
          autoResize(document.getElementById('prompt'));
          sendMessage();
        } else {
          appendMessage('ai', '⚠️ ' + (d.error || 'Could not transcribe audio'));
        }
      } catch (e) {
        removeLoadingBubble();
        appendMessage('ai', '⚠️ Audio transcription failed.');
      }
    };

    mediaRecorder.start();
    setTimeout(() => { if (isRecording) mediaRecorder.stop(); }, 30000);
  } catch (e) {
    alert('Microphone error: ' + e.message);
    isRecording = false;
    document.getElementById('audio-btn').classList.remove('recording');

    document
      .getElementById('recording-backdrop')
      .classList.remove('show');
  }
}

function speakText(text) {
  if (!ttsEnabled || !window.speechSynthesis || !text) return;
  const clean = normalizeTtsText(text);
  if (!clean) return;
  const chunks = splitTtsText(clean, 220);
  const utterances = chunks.map((chunk) => {
    const utterance = new SpeechSynthesisUtterance(chunk);
    utterance.lang = 'en-IN';
    utterance.rate = 1.0;
    utterance.pitch = 1.0;
    return utterance;
  });

  window.speechSynthesis.cancel();
  for (let i = 0; i < utterances.length; i++) {
    window.speechSynthesis.speak(utterances[i]);
  }
}

function normalizeTtsText(text) {
  let clean = String(text);
  clean = clean.replace(/```[\s\S]*?```/g, '');
  clean = clean.replace(/`([^`]+)`/g, '$1');
  clean = clean.replace(/!\[[^\]]*\]\([^)]*\)/g, '');
  clean = clean.replace(/\[([^\]]+)\]\([^)]*\)/g, '$1');
  clean = clean.replace(/^\s*[-*+]\s+/gm, '');
  clean = clean.replace(/^\s*\d+\.\s+/gm, '');
  clean = clean.replace(/[#>*_~]+/g, '');
  clean = clean.replace(/[-_,.]+/g, ' ');
  clean = clean.replace(/\|/g, ' ');
  clean = clean.replace(/[ \t]+/g, ' ');
  clean = clean.replace(/\n{3,}/g, '\n\n');
  return clean.replace(/\s+/g, ' ').trim();
}

function splitTtsText(text, maxLen) {
  const words = text.split(' ');
  const chunks = [];
  let current = '';

  words.forEach((word) => {
    if (!word) return;
    const next = current ? `${current} ${word}` : word;
    if (next.length > maxLen && current) {
      chunks.push(current);
      current = word;
    } else {
      current = next;
    }
  });

  if (current) chunks.push(current);
  return chunks;
}

function toggleTts() {
  ttsEnabled = !ttsEnabled;
  localStorage.setItem(TTS_STORAGE_KEY, String(ttsEnabled));
  updateTtsButton();
  if (!ttsEnabled && window.speechSynthesis) {
    window.speechSynthesis.cancel();
  }
}

function updateTtsButton() {
  const btn = document.getElementById('tts-btn');
  if (!btn) return;
  btn.classList.toggle('active', ttsEnabled);
  btn.setAttribute('aria-pressed', String(ttsEnabled));
  btn.title = ttsEnabled ? 'Text to speech: on' : 'Text to speech: off';
  btn.textContent = ttsEnabled ? '🔊' : '🔇';
}

function loadTtsPreference() {
  const saved = localStorage.getItem(TTS_STORAGE_KEY);
  if (saved === 'true' || saved === 'false') {
    ttsEnabled = saved === 'true';
  }
  updateTtsButton();
}

/* ================================================================
   UTILITIES
================================================================ */
function handleKey(e) {
  if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); sendMessage(); }
}

function autoResize(el) {
  el.style.height = 'auto';
  el.style.height = Math.min(el.scrollHeight, 160) + 'px';
}

function escapeHtml(s) {
  if (!s) return '';
  return String(s)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

function extractAIResponse(raw) {
  if (!raw) return 'No response received.';
  if (typeof raw === 'string') {
    const m = raw.match(/AIMessage\([^)]*?content\s*=\s*['"`]([\s\S]*?)['"`]/);
    if (m) return cleanEscapes(m[1]);
    const m2 = raw.match(/content\s*[:=]\s*['"`]([\s\S]{10,})['"`]/);
    if (m2) return cleanEscapes(m2[1]);
    return cleanEscapes(raw);
  }
  if (raw.messages && Array.isArray(raw.messages)) {
    for (let i = raw.messages.length - 1; i >= 0; i--) {
      const msg = raw.messages[i];
      if (msg?.content) return cleanEscapes(String(msg.content));
    }
  }
  if (typeof raw.response === 'string') return cleanEscapes(raw.response);
  return JSON.stringify(raw);
}

function cleanEscapes(s) {
  if (!s) return '';
  return String(s)
    .replace(/\\n/g, '\n')
    .replace(/\\t/g, '\t')
    .replace(/\\\\/g, '\\');
}

function renderMarkdown(text) {
  if (!text) return '';

  // ── 1. Normalise escape sequences ──────────────────────────────
  // The LLM stream sends literal "\n" (two chars), not a real newline.
  // Fix that first, before anything else touches the string.
  let src = String(text)
    .replace(/\\r\\n|\\r/g, '\n')
    .replace(/\\n/g, '\n')
    .replace(/\\t/g, '\t')
    .replace(/\\\\/g, '\\')
    .replace(/\r\n|\r/g, '\n');

  // ── 2. Lift fenced code blocks out ─────────────────────────────
  // Pull them into a side-array so markdown inside code isn't parsed.
  const codeBlocks = [];
  src = src.replace(/```([^\n]*)\n([\s\S]*?)```/g, (_, lang, code) => {
    const idx = codeBlocks.length;
    const langAttr = lang.trim()
      ? ` class="language-${escapeHtml(lang.trim())}"`
      : '';
    codeBlocks.push(
      `<pre><code${langAttr}>${escapeHtml(code.trimEnd())}</code></pre>`
    );
    return `\x00CODE${idx}\x00`;
  });

  // ── 3. Line-by-line processing ──────────────────────────────────
  // IMPORTANT: we escape HTML *per token* (inside inlineFormat / renderTable),
  // NOT on the whole string up front.  That's what the old code got wrong —
  // escaping first turns "**bold**" into "**bold**" and the bold
  // regex never matches.
  const lines = src.split('\n');
  const output = [];
  let inUl = false;
  let inOl = false;

  const flushLists = () => {
    if (inUl) { output.push('</ul>'); inUl = false; }
    if (inOl) { output.push('</ol>'); inOl = false; }
  };

  for (let i = 0; i < lines.length; i++) {
    const line = lines[i].trimEnd();

    // Code-block placeholder — restore later
    if (/^\x00CODE\d+\x00$/.test(line.trim())) {
      flushLists();
      output.push(line.trim());
      continue;
    }

    // Setext H1  (underlined with ===)
    if (i + 1 < lines.length && /^=+\s*$/.test(lines[i + 1]) && line.trim()) {
      flushLists();
      output.push(`<h1>${inlineFormat(escapeHtml(line))}</h1>`);
      i++; continue;
    }

    // Setext H2  (underlined with ---)
    if (i + 1 < lines.length && /^-+\s*$/.test(lines[i + 1]) && line.trim()) {
      flushLists();
      output.push(`<h2>${inlineFormat(escapeHtml(line))}</h2>`);
      i++; continue;
    }

    // ATX headings  # … ######
    const hMatch = line.match(/^(#{1,6})\s+(.*)/);
    if (hMatch) {
      flushLists();
      const lvl = hMatch[1].length;
      output.push(`<h${lvl}>${inlineFormat(escapeHtml(hMatch[2].trimEnd()))}</h${lvl}>`);
      continue;
    }

    // Horizontal rule  --- / *** / ___ (3+ chars)
    if (/^(\s*[-*_]){3,}\s*$/.test(line)) {
      flushLists();
      output.push('<hr>');
      continue;
    }

    // Unordered list  - / * / + / • / ✓
    const ulMatch = line.match(/^(\s*)[-*+•✓]\s+(.*)/);
    if (ulMatch) {
      if (!inUl) {
        if (inOl) { output.push('</ol>'); inOl = false; }
        output.push('<ul>');
        inUl = true;
      }
      output.push(`<li>${inlineFormat(escapeHtml(ulMatch[2]))}</li>`);
      continue;
    }

    // Ordered list  1. / 2) etc.
    const olMatch = line.match(/^(\s*)\d+[.)]\s+(.*)/);
    if (olMatch) {
      if (!inOl) {
        if (inUl) { output.push('</ul>'); inUl = false; }
        output.push('<ol>');
        inOl = true;
      }
      output.push(`<li>${inlineFormat(escapeHtml(olMatch[2]))}</li>`);
      continue;
    }

    // Pipe table  |…|…|
    if (/^\s*\|/.test(line)) {
      flushLists();
      const tableLines = [line];
      while (i + 1 < lines.length && /^\s*\|/.test(lines[i + 1])) {
        i++;
        tableLines.push(lines[i]);
      }
      output.push(renderTable(tableLines));
      continue;
    }

    // Blank line → paragraph break
    if (line.trim() === '') {
      flushLists();
      output.push('');
      continue;
    }

    // Regular paragraph
    flushLists();
    output.push(`<p>${inlineFormat(escapeHtml(line))}</p>`);
  }

  flushLists();

  // ── 4. Tidy up & restore code blocks ───────────────────────────
  let html = output.join('\n').replace(/(\n\s*){3,}/g, '\n\n');
  html = html.replace(/\x00CODE(\d+)\x00/g, (_, i) => codeBlocks[Number(i)] || '');
  return html;
}

// ── Inline formatter ────────────────────────────────────────────
// Runs AFTER escapeHtml so the source is already safe;
// we only add controlled HTML tags here.
function inlineFormat(s) {
  if (!s) return '';
  // inline code  `…`
  s = s.replace(/`([^`]+)`/g, '<code>$1</code>');
  // bold + italic  ***…***
  s = s.replace(/\*\*\*(.+?)\*\*\*/g, '<strong><em>$1</em></strong>');
  // bold  **…**  or  __…__
  s = s.replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>');
  s = s.replace(/__(.+?)__/g, '<strong>$1</strong>');
  // italic  *…*  (not **)
  s = s.replace(/(?<!\*)\*(?!\*)(.+?)(?<!\*)\*(?!\*)/g, '<em>$1</em>');
  // italic  _…_  (not __)
  s = s.replace(/(?<!_)_(?!_)(.+?)(?<!_)_(?!_)/g, '<em>$1</em>');
  // bare URLs
  s = s.replace(
    /(https?:\/\/[^\s<>"]+)/g,
    '<a href="$1" target="_blank" rel="noopener">$1</a>'
  );
  return s;
}

// ── Pipe-table renderer ─────────────────────────────────────────
function renderTable(tableLines) {
  const parseRow = (line) =>
    line.trim().replace(/^\||\|$/g, '').split('|').map(c => c.trim());

  // Separator row index (contains ---)
  const sepIdx = tableLines.findIndex(l => /^\s*\|[\s\-:|]+\|\s*$/.test(l));

  let html = '<table>';

  if (sepIdx > 0) {
    html += '<thead>';
    for (let i = 0; i < sepIdx; i++) {
      html += '<tr>' +
        parseRow(tableLines[i])
          .map(c => `<th>${inlineFormat(escapeHtml(c))}</th>`)
          .join('') +
        '</tr>';
    }
    html += '</thead><tbody>';
    for (let i = sepIdx + 1; i < tableLines.length; i++) {
      html += '<tr>' +
        parseRow(tableLines[i])
          .map(c => `<td>${inlineFormat(escapeHtml(c))}</td>`)
          .join('') +
        '</tr>';
    }
    html += '</tbody>';
  } else {
    html += '<tbody>';
    tableLines.forEach(l => {
      html += '<tr>' +
        parseRow(l)
          .map(c => `<td>${inlineFormat(escapeHtml(c))}</td>`)
          .join('') +
        '</tr>';
    });
    html += '</tbody>';
  }

  return html + '</table>';
}

/* ================================================================
   BOOT
================================================================ */
window.addEventListener('DOMContentLoaded', () => {
  checkSession();
  loadTtsPreference();
  const regForm = document.getElementById('register-form');
  if (regForm) regForm.addEventListener('submit', handleRegister);
  const loginForm = document.getElementById('login-form');
  if (loginForm) loginForm.addEventListener('submit', handleLogin);
});
