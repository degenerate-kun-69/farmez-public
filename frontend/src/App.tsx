import React, { useState, useEffect, useRef, useCallback } from 'react';
import './App.css';
import { AuthOverlay } from './components/AuthOverlay';
import { PermissionPopups } from './components/PermissionPopups';
import { SensorModal } from './components/SensorModal';
import { useGeolocationPermission } from './hooks/useGeolocationPermission';
import { useSerialPermission, type SerialSensorPayload } from './hooks/useSerialPermission';
import { renderMarkdown } from './utils/markdown';
import type { ChatMessage, ChatSession, SensorReadings, UserProfile } from './types';

const DEFAULT_READINGS: SensorReadings = {
  crop: 'wheat',
  soil_type: 'loam',
  stage: 'vegetative',
  city: '',
  latitude: null,
  longitude: null,
  temperature: null,
  humidity: null,
  moisture: null,
  rainfall_24h: null,
  wind_speed: null,
  N: 50,
  P: 30,
  K: 40,
  pH: 6.5,
  serialConnected: false,
};

const QUICK_PROMPTS = [
  {
    label: 'Fertilizer',
    text: 'Best fertilizer for my soil?',
    prompt: 'What fertilizer should I use for my current crop and soil conditions?',
  },
  {
    label: 'Sensor',
    text: 'Check my live farm sensors',
    prompt: 'What are the current sensor readings and what do they mean for my farm?',
  },
  {
    label: 'Timing',
    text: 'When should I apply fertilizer?',
    prompt: 'When is the best time to apply fertilizer this week?',
  },
  {
    label: 'Sustainability',
    text: 'Eco-friendly soil tips',
    prompt: 'What are sustainable farming practices to reduce environmental impact?',
  },
];

const TTS_STORAGE_KEY = 'farmez_tts_enabled';
const SPEECH_LANG_STORAGE_KEY = 'farmez_speech_lang';

const SPEECH_LANGUAGES = [
  { code: 'en-IN', label: 'EN (IN)' },
  { code: 'hi-IN', label: 'हिन्दी (HI)' },
  { code: 'pa-IN', label: 'ਪੰਜਾਬੀ (PA)' },
  { code: 'mr-IN', label: 'मराठी (MR)' },
  { code: 'ta-IN', label: 'தமிழ் (TA)' },
  { code: 'te-IN', label: 'తెలుగు (TE)' },
  { code: 'bn-IN', label: 'বাংলা (BN)' },
  { code: 'gu-IN', label: 'ગુજરાતી (GU)' },
  { code: 'kn-IN', label: 'ಕನ್ನಡ (KN)' },
  { code: 'ml-IN', label: 'മലയാളം (ML)' },
];

function splitTtsText(text: string, maxLen = 220): string[] {
  const words = text.split(' ');
  const chunks: string[] = [];
  let current = '';
  for (const word of words) {
    if (!word) continue;
    const next = current ? `${current} ${word}` : word;
    if (next.length > maxLen && current) {
      chunks.push(current);
      current = word;
    } else {
      current = next;
    }
  }
  if (current) chunks.push(current);
  return chunks;
}

function normalizeTtsText(text: string): string {
  return String(text)
    .replace(/```[\s\S]*?```/g, '')
    .replace(/`([^`]+)`/g, '$1')
    .replace(/!\[[^\]]*\]\([^)]*\)/g, '')
    .replace(/\[([^\]]+)\]\([^)]*\)/g, '$1')
    .replace(/[#>*_~|-]+/g, ' ')
    .replace(/\s+/g, ' ')
    .trim();
}

export default function App() {
  const [user, setUser] = useState<UserProfile | null>(null);
  const [authChecked, setAuthChecked] = useState(false);
  const [sidebarOpen, setSidebarOpen] = useState(false);

  const [sessions, setSessions] = useState<Record<string, ChatSession>>({});
  const [currentChatId, setCurrentChatId] = useState<string>(() => `sess_${Date.now()}`);
  const [promptInput, setPromptInput] = useState('');
  const [isStreaming, setIsStreaming] = useState(false);

  const [readings, setReadings] = useState<SensorReadings>(DEFAULT_READINGS);
  const [sensorModalOpen, setSensorModalOpen] = useState(false);
  const [activePopup, setActivePopup] = useState<'location' | 'serial' | null>(null);
  const [weatherSummary, setWeatherSummary] = useState<string | null>(null);

  const [ttsEnabled, setTtsEnabled] = useState<boolean>(() => {
    const saved = localStorage.getItem(TTS_STORAGE_KEY);
    return saved === null ? true : saved === 'true';
  });
  const [speechLang, setSpeechLang] = useState<string>(() => {
    return localStorage.getItem(SPEECH_LANG_STORAGE_KEY) || 'en-IN';
  });
  const [isRecording, setIsRecording] = useState(false);
  const [isTranscribing, setIsTranscribing] = useState(false);

  const chatViewportRef = useRef<HTMLDivElement | null>(null);
  const textareaRef = useRef<HTMLTextAreaElement | null>(null);
  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const audioChunksRef = useRef<Blob[]>([]);
  const promptedPermissionsRef = useRef(false);

  const handleSerialData = useCallback((payload: SerialSensorPayload) => {
    setReadings((prev) => ({
      ...prev,
      ...(payload.N !== undefined ? { N: payload.N } : {}),
      ...(payload.P !== undefined ? { P: payload.P } : {}),
      ...(payload.K !== undefined ? { K: payload.K } : {}),
      ...(payload.pH !== undefined ? { pH: payload.pH } : {}),
      ...(payload.moisture !== undefined ? { moisture: payload.moisture } : {}),
      ...(payload.temperature !== undefined ? { temperature: payload.temperature } : {}),
      ...(payload.humidity !== undefined ? { humidity: payload.humidity } : {}),
      serialConnected: true,
    }));
  }, []);

  const geo = useGeolocationPermission();
  const serial = useSerialPermission(handleSerialData);

  const currentMessages = sessions[currentChatId]?.messages ?? [];

  const scrollToBottom = useCallback(() => {
    const vp = chatViewportRef.current;
    if (vp) {
      vp.scrollTop = vp.scrollHeight;
    }
  }, []);

  useEffect(() => {
    scrollToBottom();
  }, [currentMessages.length, isStreaming, scrollToBottom]);

  const speakText = useCallback(
    (text: string, forceSpeak = false, langOverride?: string) => {
      if ((!ttsEnabled && !forceSpeak) || typeof window === 'undefined' || !window.speechSynthesis || !text) {
        return;
      }
      const clean = normalizeTtsText(text);
      if (!clean) return;

      const targetLang = langOverride || speechLang || 'en-IN';
      const langPrefix = targetLang.split('-')[0].toLowerCase();
      const voices = window.speechSynthesis.getVoices();
      const matchedVoice =
        voices.find((v) => v.lang.toLowerCase() === targetLang.toLowerCase()) ||
        voices.find((v) => v.lang.toLowerCase().startsWith(langPrefix)) ||
        null;

      window.speechSynthesis.cancel();
      const chunks = splitTtsText(clean, 220);
      for (const chunk of chunks) {
        const utterance = new SpeechSynthesisUtterance(chunk);
        utterance.lang = targetLang;
        if (matchedVoice) utterance.voice = matchedVoice;
        utterance.rate = 1.0;
        utterance.pitch = 1.0;
        window.speechSynthesis.speak(utterance);
      }
    },
    [ttsEnabled, speechLang]
  );

  const createNewChat = useCallback(() => {
    const id = `sess_${Date.now()}_${Math.random().toString(36).slice(2, 9)}`;
    setSessions((prev) => ({
      ...prev,
      [id]: {
        id,
        title: 'New Chat',
        messages: [],
        updatedAt: new Date().toISOString(),
      },
    }));
    setCurrentChatId(id);
    setSidebarOpen(false);
  }, []);

  const loadSavedChats = useCallback(async () => {
    try {
      const res = await fetch('/api/history');
      if (!res.ok) {
        createNewChat();
        return;
      }
      const data = await res.json();
      if (!data.success || !data.sessions) {
        createNewChat();
        return;
      }

      const loaded: Record<string, ChatSession> = {};
      const entries = Object.entries(data.sessions as Record<string, Array<Record<string, unknown>>>);
      for (const [sid, msgs] of entries) {
        const mapped: ChatMessage[] = (msgs || []).map((m, idx) => ({
          id: `${sid}_${idx}`,
          sender: m.sender === 'user' ? 'user' : 'ai',
          content: String(m.content || ''),
          timestamp: String(m.timestamp || new Date().toISOString()),
        }));
        const firstUser = mapped.find((m) => m.sender === 'user');
        const titleRaw = firstUser?.content || 'New Chat';
        loaded[sid] = {
          id: sid,
          title: titleRaw.slice(0, 40) + (titleRaw.length > 40 ? '…' : ''),
          messages: mapped,
          updatedAt: mapped[mapped.length - 1]?.timestamp || new Date().toISOString(),
        };
      }

      if (Object.keys(loaded).length === 0) {
        createNewChat();
        return;
      }

      const sortedIds = Object.keys(loaded).sort((a, b) =>
        loaded[b].updatedAt.localeCompare(loaded[a].updatedAt)
      );
      setSessions(loaded);
      setCurrentChatId(sortedIds[0]);
    } catch {
      createNewChat();
    }
  }, [createNewChat]);

  const handleEnterApp = useCallback(
    (authenticatedUser: UserProfile) => {
      setUser(authenticatedUser);
      setReadings((prev) => ({
        ...prev,
        ...(authenticatedUser.crop_name ? { crop: authenticatedUser.crop_name } : {}),
        ...(authenticatedUser.soil_type ? { soil_type: authenticatedUser.soil_type } : {}),
      }));
      void loadSavedChats();
      if (!promptedPermissionsRef.current) {
        promptedPermissionsRef.current = true;
        setActivePopup('location');
      }
    },
    [loadSavedChats]
  );

  useEffect(() => {
    let cancelled = false;
    fetch('/api/auth/me')
      .then((res) => (res.ok ? res.json() : null))
      .then((data) => {
        if (cancelled) return;
        if (data?.success && data.user) {
          handleEnterApp(data.user);
        }
        setAuthChecked(true);
      })
      .catch(() => {
        if (!cancelled) setAuthChecked(true);
      });
    return () => {
      cancelled = true;
    };
  }, [handleEnterApp]);

  const handleAllowLocation = async () => {
    const filled = await geo.requestPositionAndAutofill();
    if (!filled) return;

    setReadings((prev) => ({
      ...prev,
      latitude: filled.latitude,
      longitude: filled.longitude,
      city: filled.city || prev.city,
      temperature: filled.temperature ?? prev.temperature,
      humidity: filled.humidity ?? prev.humidity,
      moisture: filled.moisture ?? prev.moisture,
      rainfall_24h: filled.rainfall_24h ?? prev.rainfall_24h,
      wind_speed: filled.wind_speed ?? prev.wind_speed,
      weatherSource: 'Open-Meteo',
    }));

    const parts = [
      filled.city || `${filled.latitude.toFixed(2)}, ${filled.longitude.toFixed(2)}`,
      filled.temperature !== null ? `${filled.temperature.toFixed(1)}°C` : null,
      filled.humidity !== null ? `${filled.humidity.toFixed(0)}% RH` : null,
      filled.moisture !== null ? `Soil ${filled.moisture.toFixed(1)}%` : null,
    ].filter(Boolean);
    setWeatherSummary(parts.join(' • '));

    // Persist autofilled weather/soil values if backend supports /api/sensor/manual-input
    void fetch('/api/sensor/manual-input', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        values: {
          ...(filled.temperature !== null ? { soil_temp: filled.temperature } : {}),
          ...(filled.humidity !== null ? { humidity: filled.humidity } : {}),
          ...(filled.moisture !== null ? { soil_moisture: filled.moisture } : {}),
        },
      }),
    }).catch(() => {});
  };

  const handleAllowSerial = async () => {
    const connected = await serial.requestAndConnect();
    if (connected) {
      setReadings((prev) => ({ ...prev, serialConnected: true }));
    }
  };

  const handleLogout = async () => {
    try {
      await fetch('/api/auth/logout', { method: 'POST' });
    } catch {
      // Ignore network errors on logout
    }
    setUser(null);
    promptedPermissionsRef.current = false;
    setActivePopup(null);
  };

  const sendMessage = async (overrideText?: string, viaStt = false) => {
    const text = (overrideText ?? promptInput).trim();
    if (!text || isStreaming) return;

    const targetChatId = sessions[currentChatId] ? currentChatId : `sess_${Date.now()}`;
    if (!overrideText) {
      setPromptInput('');
      if (textareaRef.current) textareaRef.current.style.height = 'auto';
    }

    const userMsg: ChatMessage = {
      id: `u_${Date.now()}`,
      sender: 'user',
      content: text,
      timestamp: new Date().toISOString(),
    };

    const aiMsgId = `a_${Date.now()}`;
    const aiPlaceholder: ChatMessage = {
      id: aiMsgId,
      sender: 'ai',
      content: '',
      timestamp: new Date().toISOString(),
    };

    setSessions((prev) => {
      const existing = prev[targetChatId] || {
        id: targetChatId,
        title: 'New Chat',
        messages: [],
        updatedAt: new Date().toISOString(),
      };
      const isFirstUser = existing.messages.every((m) => m.sender !== 'user');
      return {
        ...prev,
        [targetChatId]: {
          ...existing,
          title: isFirstUser ? text.slice(0, 40) + (text.length > 40 ? '…' : '') : existing.title,
          messages: [...existing.messages, userMsg, aiPlaceholder],
          updatedAt: new Date().toISOString(),
        },
      };
    });
    setCurrentChatId(targetChatId);
    setIsStreaming(true);

    const updateAiContent = (content: string) => {
      setSessions((prev) => {
        const chat = prev[targetChatId];
        if (!chat) return prev;
        return {
          ...prev,
          [targetChatId]: {
            ...chat,
            updatedAt: new Date().toISOString(),
            messages: chat.messages.map((m) => (m.id === aiMsgId ? { ...m, content } : m)),
          },
        };
      });
    };

    try {
      const res = await fetch('/api/chat/stream', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          message: text,
          session_id: targetChatId,
          sensor_context: readings,
        }),
      });

      if (!res.ok) {
        let errMsg = `HTTP ${res.status}`;
        try {
          const errJson = await res.json();
          errMsg = errJson.error || errJson.detail || errMsg;
        } catch {
          // Ignore parse error
        }
        updateAiContent(`⚠️ Error: ${errMsg}`);
        return;
      }

      const contentType = res.headers.get('content-type') || '';
      if (contentType.includes('application/json') || !res.body) {
        const data = await res.json();
        const reply = data.response || data.reply || data.advisory || 'No response received.';
        updateAiContent(reply);
        speakText(reply, viaStt, speechLang);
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

        for (const evt of events) {
          const dataLine = evt.split('\n').find((line) => line.startsWith('data: '));
          if (!dataLine) continue;
          const raw = dataLine.slice(6).trim();
          if (raw === '[DONE]') continue;
          try {
            const payload = JSON.parse(raw);
            if (payload.type === 'token') {
              fullText += payload.token || '';
              updateAiContent(fullText);
            } else if (payload.type === 'advisory_chunk') {
              fullText += payload.content || '';
              updateAiContent(fullText);
            } else if (payload.type === 'complete' && payload.final_state?.final_advisory) {
              fullText = payload.final_state.final_advisory;
              updateAiContent(fullText);
            } else if (payload.type === 'error') {
              fullText = `⚠️ Error: ${payload.error || 'Streaming failed.'}`;
              updateAiContent(fullText);
            }
          } catch {
            // Ignore malformed SSE event chunks
          }
        }
      }

      const finalText = fullText.trim() || 'No response received.';
      updateAiContent(finalText);
      speakText(finalText, viaStt, speechLang);
    } catch {
      updateAiContent('⚠️ Cannot connect to chat backend right now.');
    } finally {
      setIsStreaming(false);
    }
  };

  const toggleTts = () => {
    setTtsEnabled((prev) => {
      const next = !prev;
      localStorage.setItem(TTS_STORAGE_KEY, String(next));
      if (!next && window.speechSynthesis) {
        window.speechSynthesis.cancel();
      }
      return next;
    });
  };

  const startRecording = async () => {
    if (isRecording) {
      mediaRecorderRef.current?.stop();
      return;
    }
    if (isTranscribing) return;

    if (!navigator.mediaDevices?.getUserMedia) {
      alert('Microphone not available in this browser/context.');
      return;
    }

    // Unlock speechSynthesis during user gesture so STT reply dictation is never blocked
    if (typeof window !== 'undefined' && window.speechSynthesis) {
      window.speechSynthesis.cancel();
    }

    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const preferredMime = ['audio/webm;codecs=opus', 'audio/webm', 'audio/ogg;codecs=opus', 'audio/mp4'].find(
        (m) => typeof MediaRecorder.isTypeSupported === 'function' && MediaRecorder.isTypeSupported(m)
      );
      const recorder = preferredMime
        ? new MediaRecorder(stream, { mimeType: preferredMime })
        : new MediaRecorder(stream);
      mediaRecorderRef.current = recorder;
      audioChunksRef.current = [];
      setIsRecording(true);

      recorder.ondataavailable = (e) => {
        if (e.data.size > 0) audioChunksRef.current.push(e.data);
      };

      recorder.onstop = async () => {
        setIsRecording(false);
        stream.getTracks().forEach((t) => t.stop());
        const mimeType = recorder.mimeType || 'audio/webm';
        const blob = new Blob(audioChunksRef.current, { type: mimeType });
        if (blob.size === 0) return;

        setIsTranscribing(true);
        try {
          const ext = mimeType.includes('ogg') ? 'ogg' : mimeType.includes('mp4') ? 'm4a' : 'webm';
          const fd = new FormData();
          fd.append('audio', blob, `rec.${ext}`);
          fd.append('language', speechLang);
          const res = await fetch('/api/transcribe', { method: 'POST', body: fd });
          const data = await res.json();
          if (data.success && data.text) {
            void sendMessage(data.text, true);
          } else {
            alert(data.error || 'Could not transcribe audio. Please speak clearly and try again.');
          }
        } catch {
          alert('Audio transcription request failed. Please try again.');
        } finally {
          setIsTranscribing(false);
        }
      };

      recorder.start();
      setTimeout(() => {
        if (recorder.state === 'recording') recorder.stop();
      }, 30000);
    } catch (err: unknown) {
      setIsRecording(false);
      alert(`Microphone error: ${err instanceof Error ? err.message : 'Access denied'}`);
    }
  };

  const sortedSessions = Object.values(sessions).sort((a, b) =>
    b.updatedAt.localeCompare(a.updatedAt)
  );

  const authVisible = authChecked && !user;

  return (
    <>
      <div id="app-shell" className={authVisible ? 'blurred' : ''}>
        <div
          className={`sidebar-overlay ${sidebarOpen ? 'show' : ''}`}
          onClick={() => setSidebarOpen(false)}
        />

        <aside className={`sidebar ${sidebarOpen ? 'show' : ''}`}>
          <div className="sidebar-header">
            <div className="logo-row">
              <div className="logo">
                <div className="logo-icon">🌾</div>
                Farm<span>EZ</span>
              </div>

              <div className="user-chip">
                <div className="user-chip-avatar">
                  {(user?.username?.[0] || '?').toUpperCase()}
                </div>
                <span>{user?.username || 'User'}</span>
              </div>
            </div>

            <button type="button" className="new-chat-btn" onClick={createNewChat}>
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="3">
                <line x1="12" y1="5" x2="12" y2="19" />
                <line x1="5" y1="12" x2="19" y2="12" />
              </svg>
              New Chat
            </button>
          </div>

          <div className="sidebar-section-label">Recent Chats</div>

          <div className="chat-history-list">
            <ul className="chat-list">
              {sortedSessions.map((chat) => (
                <li key={chat.id}>
                  <button
                    type="button"
                    className={`chat-history-item ${chat.id === currentChatId ? 'active' : ''}`}
                    onClick={() => {
                      setCurrentChatId(chat.id);
                      setSidebarOpen(false);
                    }}
                  >
                    <span className="chat-dot" />
                    <span>{chat.title}</span>
                  </button>
                </li>
              ))}
            </ul>
          </div>

          <div className="sidebar-footer">
            <button
              type="button"
              className="sidebar-footer-btn"
              onClick={() => {
                setSensorModalOpen(true);
                setSidebarOpen(false);
              }}
            >
              <span className="btn-icon">📡</span>
              Sensor Readings
            </button>

            <button
              type="button"
              className="sidebar-footer-btn"
              onClick={() => {
                setActivePopup('location');
                setSidebarOpen(false);
              }}
            >
              <span className="btn-icon">📍</span>
              Location & Serial
            </button>

            <button
              type="button"
              className="sidebar-footer-btn"
              onClick={() => {
                setSidebarOpen(false);
                void sendMessage('Give me a fertilizer recommendation based on my current sensor readings.');
              }}
            >
              <span className="btn-icon">✅</span>
              Quick Recommendation
            </button>

            <button type="button" className="sidebar-footer-btn danger" onClick={() => void handleLogout()}>
              <span className="btn-icon">🚪</span>
              Sign Out
            </button>
          </div>
        </aside>

        <div className="main-area">
          <div className="top-bar">
            <button
              type="button"
              className="hamburger-btn"
              onClick={() => setSidebarOpen(true)}
              aria-label="Open menu"
            >
              ☰
            </button>

            <div className="model-badge">
              <div className="model-dot" />
              <span>gemini-3.6-flash</span>
            </div>

            <div className="sensor-strip">
              <span
                className={`sensor-item ${readings.temperature !== null ? 'loaded' : ''}`}
                onClick={() => setSensorModalOpen(true)}
              >
                <span className="sensor-img-emoji">🌡️</span>
                <span className="sensor-label">Temp</span>
                <span className="sensor-value">
                  {readings.temperature !== null ? `${readings.temperature.toFixed(1)}°` : '--'}
                </span>
              </span>

              <span
                className={`sensor-item ${readings.humidity !== null ? 'loaded' : ''}`}
                onClick={() => setSensorModalOpen(true)}
              >
                <span className="sensor-img-emoji">💧</span>
                <span className="sensor-label">Humidity</span>
                <span className="sensor-value">
                  {readings.humidity !== null ? `${readings.humidity.toFixed(0)}%` : '--'}
                </span>
              </span>

              <span
                className={`sensor-item ${readings.moisture !== null ? 'loaded' : ''}`}
                onClick={() => setSensorModalOpen(true)}
              >
                <span className="sensor-img-emoji">🌱</span>
                <span className="sensor-label">Soil</span>
                <span className="sensor-value">
                  {readings.moisture !== null ? `${readings.moisture.toFixed(1)}%` : '--'}
                </span>
              </span>

              <span
                className={`sensor-item ${readings.crop ? 'loaded' : ''}`}
                onClick={() => setSensorModalOpen(true)}
              >
                <span className="sensor-img-emoji">🌾</span>
                <span className="sensor-label">Crop</span>
                <span className="sensor-value">{readings.crop || '--'}</span>
              </span>
            </div>

            <div className="perm-pill-row">
              <button
                type="button"
                className={`perm-pill ${geo.permissionState === 'granted' ? 'granted' : ''}`}
                onClick={() => setActivePopup('location')}
                title="Location & Weather Autofill"
              >
                📍 {readings.city || (geo.permissionState === 'granted' ? 'Located' : 'Location')}
              </button>
              <button
                type="button"
                className={`perm-pill ${readings.serialConnected ? 'granted' : ''}`}
                onClick={() => setActivePopup('serial')}
                title="Arduino Serial Port"
              >
                🔌 {readings.serialConnected ? 'Serial Live' : 'Arduino'}
              </button>
            </div>
          </div>

          <div className="chat-viewport" ref={chatViewportRef}>
            <div className="chat-inner">
              {currentMessages.length === 0 ? (
                <div className="empty-state">
                  <div className="empty-icon">
                    <img
                      src="https://images.unsplash.com/photo-1500382017468-9049fed747ef?q=80&w=200&h=200&fit=crop"
                      alt="Farm"
                    />
                  </div>
                  <div className="empty-title">What can I help with? 🌾</div>
                  <div className="empty-sub">
                    Ask about fertilizers, soil health, crop stages, or get real-time sensor insights.
                  </div>

                  <div className="quick-prompts">
                    {QUICK_PROMPTS.map((item) => (
                      <button
                        key={item.label}
                        type="button"
                        className="quick-prompt-btn"
                        onClick={() => void sendMessage(item.prompt)}
                      >
                        <div className="quick-prompt-content">
                          <span className="quick-prompt-label">{item.label}</span>
                          <span className="quick-prompt-text">{item.text}</span>
                        </div>
                      </button>
                    ))}
                  </div>
                </div>
              ) : (
                currentMessages.map((msg) => (
                  <div key={msg.id} className={`message-wrapper ${msg.sender}`}>
                    <div className={`msg-avatar ${msg.sender === 'ai' ? 'ai' : 'user-av'}`}>
                      {msg.sender === 'ai' ? '✦' : (user?.username?.[0] || 'U').toUpperCase()}
                    </div>
                    <div className={`message-bubble ${msg.sender}`}>
                      {msg.sender === 'ai' ? (
                        msg.content ? (
                          <div dangerouslySetInnerHTML={{ __html: renderMarkdown(msg.content) }} />
                        ) : (
                          <div className="typing-indicator">
                            <span />
                            <span />
                            <span />
                          </div>
                        )
                      ) : (
                        msg.content
                      )}
                    </div>
                  </div>
                ))
              )}
            </div>
          </div>

          <div className="input-dock">
            <div className="input-container">
              <div className="input-box">
                <textarea
                  ref={textareaRef}
                  id="prompt"
                  placeholder="Ask FarmEZ anything about your farm…"
                  rows={1}
                  value={promptInput}
                  onChange={(e) => {
                    setPromptInput(e.target.value);
                    e.target.style.height = 'auto';
                    e.target.style.height = `${Math.min(e.target.scrollHeight, 160)}px`;
                  }}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter' && !e.shiftKey) {
                      e.preventDefault();
                      void sendMessage();
                    }
                  }}
                />

                <div className="input-actions">
                  <select
                    className="lang-select"
                    value={speechLang}
                    onChange={(e) => {
                      const next = e.target.value;
                      setSpeechLang(next);
                      localStorage.setItem(SPEECH_LANG_STORAGE_KEY, next);
                    }}
                    title="Voice input & dictation language"
                    aria-label="Voice language"
                  >
                    {SPEECH_LANGUAGES.map((l) => (
                      <option key={l.code} value={l.code}>
                        {l.label}
                      </option>
                    ))}
                  </select>

                  <button
                    type="button"
                    className={`icon-btn tts-btn ${ttsEnabled ? 'active' : ''}`}
                    onClick={toggleTts}
                    title={ttsEnabled ? 'Text to speech: on' : 'Text to speech: off'}
                    aria-pressed={ttsEnabled}
                  >
                    {ttsEnabled ? '🔊' : '🔇'}
                  </button>

                  <button
                    type="button"
                    id="audio-btn"
                    className={`icon-btn ${isRecording ? 'recording' : ''}`}
                    onClick={() => void startRecording()}
                    disabled={isTranscribing}
                    title={isTranscribing ? 'Transcribing…' : 'Voice input'}
                  >
                    <svg
                      xmlns="http://www.w3.org/2000/svg"
                      width="26"
                      height="26"
                      viewBox="0 0 24 24"
                      fill="none"
                      stroke="currentColor"
                      strokeWidth="2.4"
                      strokeLinecap="round"
                      strokeLinejoin="round"
                    >
                      <path d="M12 1v11" />
                      <rect x="8" y="1" width="8" height="14" rx="4" />
                      <path d="M19 10v2a7 7 0 0 1-14 0v-2" />
                      <line x1="12" y1="19" x2="12" y2="23" />
                      <line x1="8" y1="23" x2="16" y2="23" />
                    </svg>
                  </button>

                  <button
                    type="button"
                    className="send-btn"
                    onClick={() => void sendMessage()}
                    disabled={isStreaming || !promptInput.trim()}
                    aria-label="Send message"
                  >
                    ➤
                  </button>
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>

      <div className={`recording-backdrop ${isRecording ? 'show' : ''}`} />

      <AuthOverlay visible={authVisible} onAuthenticated={(u) => handleEnterApp(u)} />

      <PermissionPopups
        activePopup={activePopup}
        locationStatus={geo.permissionState}
        locationLoading={geo.isLoading}
        locationError={geo.error}
        weatherSummary={weatherSummary}
        serialSupported={serial.isSupported}
        serialStatus={serial.permissionState}
        serialConnected={Boolean(serial.port) || readings.serialConnected === true}
        serialError={serial.error}
        onAllowLocation={handleAllowLocation}
        onSkipLocation={() => setActivePopup('serial')}
        onAllowSerial={handleAllowSerial}
        onSkipSerial={() => setActivePopup(null)}
        onClose={() => setActivePopup(null)}
      />

      {sensorModalOpen && (
        <SensorModal
          readings={readings}
          weatherLoading={geo.isLoading}
          serialConnected={Boolean(serial.port) || readings.serialConnected === true}
          onClose={() => setSensorModalOpen(false)}
          onSave={(updated) => setReadings(updated)}
          onTriggerLocationAutofill={handleAllowLocation}
          onTriggerSerialConnect={handleAllowSerial}
        />
      )}
    </>
  );
}
