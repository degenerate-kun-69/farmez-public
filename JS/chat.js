
/* ================================================================
   STATE
================================================================ */
const API = window.location.origin;
let sessionId = 'sess_' + Date.now() + '_' + Math.random().toString(36).slice(2,9);
let currentUser = null;
let chats = {};
let currentChatId = null;
let currentMessages = [];
let mediaRecorder, audioChunks = [], isRecording = false;
let sensorPollInterval = null;
let isStreaming = false;

/* ================================================================
   AUTH
================================================================ */
function switchTab(tab) {
  document.querySelectorAll('.auth-tab').forEach((t, i) => {
    t.classList.toggle('active', (i === 0 && tab === 'login') || (i === 1 && tab === 'register'));
  });
  document.getElementById('login-form').style.display    = tab === 'login'    ? 'flex' : 'none';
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
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({username_or_email: id, password: pw})
    });
    const data = await res.json();
    if (data.success) { currentUser = data.user; enterApp(); }
    else showAuthError('login', data.error || 'Login failed.');
  } catch(err) { showAuthError('login', 'Cannot reach server.'); }
  btn.disabled = false; btn.textContent = 'Sign In';
}

async function handleRegister(e) {
  e.preventDefault();
  clearAuthError('register');
  const btn = document.getElementById('register-btn');
  btn.disabled = true; btn.textContent = 'Creating…';
  const username = document.getElementById('reg-username').value.trim();
  const email    = document.getElementById('reg-email').value.trim();
  const password = document.getElementById('reg-password').value;
  try {
    const res = await fetch(`${API}/api/auth/register`, {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({username, email, password})
    });
    const data = await res.json();
    if (data.success) {
      // auto-login after register
      const lr = await fetch(`${API}/api/auth/login`, {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({username_or_email: username, password})
      });
      const ld = await lr.json();
      if (ld.success) { currentUser = ld.user; enterApp(); }
    } else showAuthError('register', data.error || 'Registration failed.');
  } catch(err) { showAuthError('register', 'Cannot reach server.'); }
  btn.disabled = false; btn.textContent = 'Create Account';
}

async function handleLogout() {
  try { await fetch(`${API}/api/auth/logout`, {method: 'POST'}); } catch(e) {}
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
  document.getElementById('user-display-name').textContent  = currentUser.username || 'User';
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
  const overlay   = document.getElementById('auth-overlay');
  const appShell  = document.getElementById('app-shell');
  appShell.classList.add('blurred');
  overlay.classList.remove('hiding');
  overlay.classList.add('active');
}

function hideAuthOverlay() {
  const overlay  = document.getElementById('auth-overlay');
  const appShell = document.getElementById('app-shell');
  // animate out
  overlay.classList.add('hiding');
  setTimeout(() => {
    overlay.classList.remove('active', 'hiding');
    appShell.classList.remove('blurred');
  }, 260); // matches CSS transition duration
}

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
  } catch(e) { /* not logged in */ }
  // no session — show overlay
  showAuthOverlay();
}

/* ================================================================
   SENSOR
================================================================ */
async function fetchSensor() {
  try {
    const res = await fetch(`${API}/api/sensor`);
    const d   = await res.json();
    if (d.success && d.data) {
      const s    = d.data;
      const temp = s.temperature?.toFixed(1) || '--';
      const hum  = s.humidity?.toFixed(1)    || '--';
      const mois = s.moisture?.toFixed(1)    || '--';
      // top bar
      document.getElementById('s-temp').textContent = temp;
      document.getElementById('s-hum').textContent  = hum;
      document.getElementById('s-mois').textContent = mois;
      document.getElementById('s-crop').textContent = s.crop_type || '--';
      // modal
      document.getElementById('m-temp').textContent = temp;
      document.getElementById('m-hum').textContent  = hum;
      document.getElementById('m-mois').textContent = mois;
      document.getElementById('m-soil').textContent = s.soil_type || '--';
      document.getElementById('m-crop').textContent = s.crop_type || '--';
      document.getElementById('m-bat').textContent  = s.battery_level || '--';
    }
  } catch(e) {}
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

/* ================================================================
   CHAT
================================================================ */
function newChat() {
  currentChatId    = 'sess_' + Date.now() + '_' + Math.random().toString(36).slice(2,9);
  currentMessages  = [];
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
        <span class="quick-prompt-label">Fertilizer</span>Recommend fertilizer for current conditions</button>
      <button class="quick-prompt-btn" onclick="quickSend('What are the current sensor readings and what do they mean for my farm?')">
        <span class="quick-prompt-label">Sensor</span>Interpret my sensor readings</button>
      <button class="quick-prompt-btn" onclick="quickSend('When is the best time to apply fertilizer this week?')">
        <span class="quick-prompt-label">Timing</span>Best time to apply fertilizer</button>
      <button class="quick-prompt-btn" onclick="quickSend('What are sustainable farming practices to reduce environmental impact?')">
        <span class="quick-prompt-label">Eco</span>Sustainable farming practices</button>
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
  currentChatId   = id;
  sessionId       = id;
  currentMessages = chats[id].messages || [];
  const inner     = document.getElementById('chat-inner');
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
  bubble.innerHTML  = sender === 'ai' ? renderMarkdown(content) : escapeHtml(content);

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
  const ta   = document.getElementById('prompt');
  const text = ta.value.trim();
  if (!text) return;
  ta.value = ''; autoResize(ta);

  appendMessage('user', text);
  const streamBubble = addStreamingBubble();
  document.getElementById('send-btn').disabled = true;
  isStreaming = true;

  try {
    const res  = await fetch(`${API}/api/chat/stream`, {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({ message: text, session_id: sessionId })
    });

    if (!res.ok || !res.body) {
      let errMsg = 'Something went wrong.';
      try {
        const data = await res.json();
        errMsg = data.error || errMsg;
      } catch (e) {}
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
  } catch(err) {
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
    const stream = await navigator.mediaDevices.getUserMedia({audio: true});
    mediaRecorder  = new MediaRecorder(stream);
    audioChunks    = [];
    isRecording    = true;
    document.getElementById('audio-btn').classList.add('recording');

    mediaRecorder.ondataavailable = e => { if (e.data.size > 0) audioChunks.push(e.data); };
    mediaRecorder.onstop = async () => {
      isRecording = false;
      stream.getTracks().forEach(t => t.stop());
      document.getElementById('audio-btn').classList.remove('recording');

      const blob = new Blob(audioChunks, {type: 'audio/webm'});
      addLoadingBubble();
      try {
        const fd = new FormData();
        fd.append('audio', blob, 'rec.webm');
        fd.append('language', 'en-IN');
        const res = await fetch(`${API}/api/transcribe`, {method: 'POST', body: fd});
        const d   = await res.json();
        removeLoadingBubble();
        if (d.success) {
          document.getElementById('prompt').value = d.text;
          autoResize(document.getElementById('prompt'));
          sendMessage();
        } else {
          appendMessage('ai', '⚠️ ' + (d.error || 'Could not transcribe audio'));
        }
      } catch(e) {
        removeLoadingBubble();
        appendMessage('ai', '⚠️ Audio transcription failed.');
      }
    };

    mediaRecorder.start();
    setTimeout(() => { if (isRecording) mediaRecorder.stop(); }, 10000);
  } catch(e) {
    alert('Microphone error: ' + e.message);
    isRecording = false;
    document.getElementById('audio-btn').classList.remove('recording');
  }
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
  const src = cleanEscapes(text).replace(/\r\n/g, '\n');
  const codeBlocks = [];

  let s = escapeHtml(src).replace(/```([\s\S]*?)```/g, (_, block) => {
    const idx = codeBlocks.length;
    codeBlocks.push(`<pre><code>${block.trim()}</code></pre>`);
    return `__CODE_BLOCK_${idx}__`;
  });

  s = s.replace(/^### (.+)$/gm, '<h3>$1</h3>');
  s = s.replace(/^## (.+)$/gm, '<h2>$1</h2>');
  s = s.replace(/^# (.+)$/gm, '<h1>$1</h1>');
  s = s.replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>');
  s = s.replace(/\*(.+?)\*/g, '<em>$1</em>');
  s = s.replace(/`([^`\n]+)`/g, '<code>$1</code>');
  s = s.replace(/^---+$/gm, '<hr>');

  const lines = s.split('\n');
  const out = [];
  let inUl = false;
  let inOl = false;

  const closeLists = () => {
    if (inUl) {
      out.push('</ul>');
      inUl = false;
    }
    if (inOl) {
      out.push('</ol>');
      inOl = false;
    }
  };

  lines.forEach(line => {
    const ulMatch = line.match(/^\s*[-*•]\s+(.+)$/);
    const olMatch = line.match(/^\s*\d+\.\s+(.+)$/);

    if (ulMatch) {
      if (!inUl) {
        if (inOl) {
          out.push('</ol>');
          inOl = false;
        }
        out.push('<ul>');
        inUl = true;
      }
      out.push(`<li>${ulMatch[1]}</li>`);
      return;
    }

    if (olMatch) {
      if (!inOl) {
        if (inUl) {
          out.push('</ul>');
          inUl = false;
        }
        out.push('<ol>');
        inOl = true;
      }
      out.push(`<li>${olMatch[1]}</li>`);
      return;
    }

    closeLists();
    if (!line.trim()) {
      out.push('');
      return;
    }

    if (/^<h[1-3]>/.test(line) || line === '<hr>' || line.startsWith('__CODE_BLOCK_')) {
      out.push(line);
      return;
    }

    out.push(`<p>${line}</p>`);
  });

  closeLists();
  let html = out.join('\n').replace(/\n{3,}/g, '\n\n');
  html = html.replace(/__CODE_BLOCK_(\d+)__/g, (_, i) => codeBlocks[Number(i)] || '');
  return html;
}

/* ================================================================
   BOOT
================================================================ */
window.addEventListener('DOMContentLoaded', checkSession);