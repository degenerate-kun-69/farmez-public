import {
  buildClearSessionCookieHeader,
  buildSessionCookieHeader,
  createSessionToken,
  getCookieValue,
  hashPasswordPbkdf2,
  sha256Hex,
  verifyPassword,
  verifySessionToken,
} from './auth';
import {
  buildResponseCacheKey,
  checkRateLimit,
  getCachedReply,
  getClientIdentifier,
  rateLimitHeaders,
  setCachedReply,
} from './cache_and_limit';
import { prepareCompressedContext } from './compression';
import {
  DbChatMessage,
  getSupabaseServiceKey,
  isSupabaseConfigured,
  SupabaseClient,
  WorkerEnv,
} from './supabase';

function jsonResponse(
  body: Record<string, unknown>,
  status = 200,
  extraHeaders?: Record<string, string>
): Response {
  const headers = new Headers({ 'Content-Type': 'application/json', ...extraHeaders });
  return new Response(JSON.stringify(body), { status, headers });
}

function getSecretKey(env: WorkerEnv): string {
  return env.SECRET_KEY?.trim() || 'dev-secret-change-in-production';
}

function getSupabaseOrError(env: WorkerEnv): SupabaseClient | Response {
  const url = env.SUPABASE_URL?.trim();
  const key = getSupabaseServiceKey(env);
  const missing: string[] = [];
  if (!url) missing.push('SUPABASE_URL');
  if (!key) missing.push('SUPABASE_SERVICE_ROLE_KEY');

  if (missing.length > 0) {
    return jsonResponse(
      {
        success: false,
        error: `Cloud database not configured yet. Missing Worker binding(s): ${missing.join(', ')}.`,
        missing,
      },
      503
    );
  }
  return new SupabaseClient(url!, key);
}

async function getAuthenticatedUser(request: Request, env: WorkerEnv, db: SupabaseClient) {
  const token = getCookieValue(request);
  if (!token) return null;
  const claims = await verifySessionToken(token, getSecretKey(env));
  if (!claims) return null;
  const user = await db.findUserByUuid(claims.user_uuid);
  if (!user || !user.is_active) return null;
  const latestEvent = await db.getLatestUserEvent(user.user_uuid);
  return {
    id: user.user_uuid,
    username: user.username,
    email: user.email,
    crop_name: latestEvent?.crop_name,
    soil_type: latestEvent?.soil_type,
    plant_date: latestEvent?.plant_date,
  };
}

function buildSystemInstruction(
  sensorContext: Record<string, unknown> | undefined,
  userProfile: { crop_name?: string; soil_type?: string; plant_date?: string },
  compressedSummary: string | null
): string {
  const parts = [
    'You are FarmEZ, an expert agricultural and fertilizer advisor.',
    'Give clear, practical, safe, farmer-friendly recommendations tailored to the crop, growth stage, soil type, NPK/pH readings, and local weather.',
    'Include specific kg/ha rates, application timing (apply/delay based on rain/wind), and sustainability tips when relevant.',
  ];

  const profileBits: string[] = [];
  if (userProfile.crop_name) profileBits.push(`Registered crop: ${userProfile.crop_name}`);
  if (userProfile.soil_type) profileBits.push(`Registered soil: ${userProfile.soil_type}`);
  if (userProfile.plant_date) profileBits.push(`Planting date: ${userProfile.plant_date}`);
  if (profileBits.length > 0) {
    parts.push(`Farmer profile: ${profileBits.join(', ')}.`);
  }

  if (sensorContext && Object.keys(sensorContext).length > 0) {
    parts.push(`Live/autofilled sensor & weather context: ${JSON.stringify(sensorContext)}.`);
  }

  if (compressedSummary?.trim()) {
    parts.push(`Compressed earlier conversation context:\n${compressedSummary.trim()}`);
  }

  return parts.join('\n\n');
}

function buildGeminiContents(recentMessages: DbChatMessage[], newUserMessage: string) {
  const contents = recentMessages.map((msg) => ({
    role: msg.sender === 'user' ? 'user' : 'model',
    parts: [{ text: msg.content }],
  }));
  contents.push({
    role: 'user',
    parts: [{ text: newUserMessage }],
  });
  return contents;
}

async function handleRegister(request: Request, env: WorkerEnv): Promise<Response> {
  const dbOrRes = getSupabaseOrError(env);
  if (dbOrRes instanceof Response) return dbOrRes;
  const db = dbOrRes;

  const body = (await request.json().catch(() => ({}))) as Record<string, unknown>;
  const username = String(body.username || '').trim().toLowerCase();
  const email = String(body.email || '').trim().toLowerCase();
  const password = String(body.password || '');
  const cropName = String(body.crop_name || '').trim().toLowerCase();
  const plantDate = String(body.plant_date || '').trim();
  const soilType = String(body.soil_type || '').trim().toLowerCase();

  if (username.length < 3 || !/^[a-z0-9_]+$/.test(username)) {
    return jsonResponse(
      { success: false, error: 'Username must be >=3 chars (letters, numbers, underscore).' },
      400
    );
  }
  if (!email.includes('@')) {
    return jsonResponse({ success: false, error: 'A valid email is required.' }, 400);
  }
  if (password.length < 6) {
    return jsonResponse({ success: false, error: 'Password must be at least 6 characters.' }, 400);
  }
  if (!cropName || !plantDate || !soilType) {
    return jsonResponse(
      { success: false, error: 'Crop name, planting date, and soil type are required.' },
      400
    );
  }

  const existing = await db.checkUserExists(username, email);
  if (existing === 'username') {
    return jsonResponse({ success: false, error: 'Username already taken.' }, 400);
  }
  if (existing === 'email') {
    return jsonResponse({ success: false, error: 'Email already registered.' }, 400);
  }

  const userUuid = await sha256Hex(`${username}|${email}`);
  const passwordHash = await hashPasswordPbkdf2(password);

  await db.createUser({
    user_uuid: userUuid,
    username,
    email,
    password_hash: passwordHash,
    crop_name: cropName,
    plant_date: plantDate,
    soil_type: soilType,
  });

  const token = await createSessionToken({ user_uuid: userUuid, username, email }, getSecretKey(env));
  return jsonResponse(
    {
      success: true,
      user: {
        id: userUuid,
        username,
        email,
        crop_name: cropName,
        soil_type: soilType,
        plant_date: plantDate,
      },
    },
    200,
    { 'Set-Cookie': buildSessionCookieHeader(token, request.url) }
  );
}

async function handleLogin(request: Request, env: WorkerEnv): Promise<Response> {
  const dbOrRes = getSupabaseOrError(env);
  if (dbOrRes instanceof Response) return dbOrRes;
  const db = dbOrRes;

  const body = (await request.json().catch(() => ({}))) as Record<string, unknown>;
  const identifier = String(body.username_or_email || '').trim().toLowerCase();
  const password = String(body.password || '');

  if (!identifier || !password) {
    return jsonResponse({ success: false, error: 'Username and password are required.' }, 400);
  }

  const user = await db.findUserByIdentifier(identifier);
  if (!user) {
    return jsonResponse({ success: false, error: 'Invalid username or password.' }, 401);
  }

  const valid = await verifyPassword(password, user.password_hash);
  if (!valid) {
    return jsonResponse({ success: false, error: 'Invalid username or password.' }, 401);
  }

  await db.updateLastLogin(user.user_uuid);
  const latestEvent = await db.getLatestUserEvent(user.user_uuid);

  const token = await createSessionToken(
    { user_uuid: user.user_uuid, username: user.username, email: user.email },
    getSecretKey(env)
  );

  return jsonResponse(
    {
      success: true,
      user: {
        id: user.user_uuid,
        username: user.username,
        email: user.email,
        crop_name: latestEvent?.crop_name,
        soil_type: latestEvent?.soil_type,
        plant_date: latestEvent?.plant_date,
      },
    },
    200,
    { 'Set-Cookie': buildSessionCookieHeader(token, request.url) }
  );
}

async function handleMe(request: Request, env: WorkerEnv): Promise<Response> {
  const dbOrRes = getSupabaseOrError(env);
  if (dbOrRes instanceof Response) return dbOrRes;
  const user = await getAuthenticatedUser(request, env, dbOrRes);
  if (!user) {
    return jsonResponse({ success: false, error: 'Not authenticated' }, 401);
  }
  return jsonResponse({ success: true, user });
}

async function handleHistory(request: Request, env: WorkerEnv, sessionId?: string): Promise<Response> {
  const dbOrRes = getSupabaseOrError(env);
  if (dbOrRes instanceof Response) return dbOrRes;
  const db = dbOrRes;

  const user = await getAuthenticatedUser(request, env, db);
  if (!user) {
    return jsonResponse({ success: false, error: 'Authentication required' }, 401);
  }

  if (sessionId) {
    const msgs = await db.getSessionMessages(user.username, sessionId);
    return jsonResponse({
      success: true,
      messages: msgs.map((m) => ({
        sender: m.sender,
        content: m.content,
        timestamp: m.created_at,
      })),
    });
  }

  const allMsgs = await db.getAllUserMessages(user.username);
  const sessions: Record<string, Array<{ sender: string; content: string; timestamp: string }>> = {};
  for (const m of allMsgs) {
    if (!sessions[m.session_id]) sessions[m.session_id] = [];
    sessions[m.session_id].push({
      sender: m.sender,
      content: m.content,
      timestamp: m.created_at,
    });
  }

  return jsonResponse({
    success: true,
    username: user.username,
    sessions,
    count: Object.keys(sessions).length,
  });
}

function bytesToBase64(bytes: Uint8Array): string {
  const chunkSize = 0x8000;
  let binary = '';
  for (let i = 0; i < bytes.length; i += chunkSize) {
    const chunk = bytes.subarray(i, i + chunkSize);
    binary += String.fromCharCode(...chunk);
  }
  return btoa(binary);
}

const LANGUAGE_LABELS: Record<string, string> = {
  'en-IN': 'English (India)',
  'hi-IN': 'Hindi',
  'pa-IN': 'Punjabi',
  'mr-IN': 'Marathi',
  'ta-IN': 'Tamil',
  'te-IN': 'Telugu',
  'bn-IN': 'Bengali',
  'gu-IN': 'Gujarati',
  'kn-IN': 'Kannada',
  'ml-IN': 'Malayalam',
};

async function handleTranscribe(request: Request, env: WorkerEnv): Promise<Response> {
  const dbOrRes = getSupabaseOrError(env);
  if (dbOrRes instanceof Response) return dbOrRes;

  const user = await getAuthenticatedUser(request, env, dbOrRes);
  if (!user) {
    return jsonResponse({ success: false, error: 'Authentication required' }, 401);
  }

  const apiKey = env.GEMINI_API_KEY?.trim();
  if (!apiKey) {
    return jsonResponse(
      { success: false, error: 'GEMINI_API_KEY is not configured for transcription.' },
      503
    );
  }

  const aiRl = await checkRateLimit(env, 'ai_stt', user.id, 20, 60);
  if (!aiRl.allowed) {
    return jsonResponse(
      {
        success: false,
        error: `AI rate limit exceeded. Try again in ${aiRl.resetSeconds}s.`,
        retry_after: aiRl.resetSeconds,
      },
      429,
      rateLimitHeaders(aiRl)
    );
  }

  const formData = await request.formData().catch(() => null);
  if (!formData) {
    return jsonResponse({ success: false, error: 'Invalid multipart form data.' }, 400);
  }

  const audioEntry = formData.get('audio');
  if (!audioEntry || typeof audioEntry === 'string') {
    return jsonResponse({ success: false, error: 'No audio file provided.' }, 400);
  }

  const audioFile = audioEntry as File;
  const language = String(formData.get('language') || 'en-IN').trim() || 'en-IN';
  const langLabel = LANGUAGE_LABELS[language] || language;

  const buffer = await audioFile.arrayBuffer();
  if (buffer.byteLength === 0) {
    return jsonResponse({ success: false, error: 'Recorded audio was empty.' }, 400);
  }

  const rawType = (audioFile.type || 'audio/webm').split(';')[0].trim();
  const mimeType = rawType.startsWith('audio/') ? rawType : 'audio/webm';
  const audioBase64 = bytesToBase64(new Uint8Array(buffer));

  const model = env.GEMINI_MODEL?.trim() || 'gemini-3.6-flash';
  const geminiRes = await fetch(
    `https://generativelanguage.googleapis.com/v1beta/models/${encodeURIComponent(
      model
    )}:generateContent?key=${encodeURIComponent(apiKey)}`,
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        contents: [
          {
            role: 'user',
            parts: [
              {
                text: `Transcribe the spoken audio accurately. Expected language: ${langLabel} (${language}). Return ONLY the transcribed text without quotes, timestamps, or extra commentary. If no speech is audible, return an empty string.`,
              },
              {
                inline_data: {
                  mime_type: mimeType,
                  data: audioBase64,
                },
              },
            ],
          },
        ],
        generationConfig: { temperature: 0.0, maxOutputTokens: 512 },
      }),
    }
  );

  if (!geminiRes.ok) {
    const errText = await geminiRes.text();
    return jsonResponse(
      { success: false, error: `STT error (${geminiRes.status}): ${errText.slice(0, 180)}` },
      502
    );
  }

  const data = (await geminiRes.json()) as {
    candidates?: Array<{ content?: { parts?: Array<{ text?: string }> } }>;
  };
  const text =
    data.candidates?.[0]?.content?.parts
      ?.map((p) => p.text || '')
      .join('')
      .trim() || '';

  if (!text) {
    return jsonResponse(
      { success: false, error: 'Could not understand audio. Please speak clearly and try again.' },
      400
    );
  }

  return jsonResponse({
    success: true,
    text,
    language,
    method: 'gemini',
  });
}

async function handleChatStream(
  request: Request,
  env: WorkerEnv,
  ctx: ExecutionContext
): Promise<Response> {
  const dbOrRes = getSupabaseOrError(env);
  if (dbOrRes instanceof Response) return dbOrRes;
  const db = dbOrRes;

  const user = await getAuthenticatedUser(request, env, db);
  if (!user) {
    return jsonResponse({ success: false, error: 'Authentication required' }, 401);
  }

  const body = (await request.json().catch(() => ({}))) as Record<string, unknown>;
  const message = String(body.message || '').trim();
  const sessionId = String(body.session_id || `sess_${Date.now()}`);
  const sensorContext =
    body.sensor_context && typeof body.sensor_context === 'object'
      ? (body.sensor_context as Record<string, unknown>)
      : undefined;

  if (!message) {
    return jsonResponse({ success: false, error: 'Message is required' }, 400);
  }

  const model = env.GEMINI_MODEL?.trim() || 'gemini-3.6-flash';
  const cacheKey = await buildResponseCacheKey(model, message, sensorContext, user);
  const cached = await getCachedReply(env, cacheKey);

  if (cached?.reply) {
    await db.ensureChatSession(sessionId, user.id, user.username, message);
    await db.saveChatMessage(sessionId, user.username, 'user', message);
    await db.saveChatMessage(sessionId, user.username, 'ai', cached.reply);

    const encoder = new TextEncoder();
    const cachedStream = new ReadableStream({
      start(controller) {
        const words = cached.reply.split(/(\s+)/);
        for (let i = 0; i < words.length; i += 8) {
          const chunk = words.slice(i, i + 8).join('');
          if (chunk) {
            controller.enqueue(
              encoder.encode(`data: ${JSON.stringify({ type: 'token', token: chunk })}\n\n`)
            );
          }
        }
        controller.enqueue(
          encoder.encode(
            `data: ${JSON.stringify({ type: 'done', session_id: sessionId, cached: true })}\n\n`
          )
        );
        controller.close();
      },
    });

    return new Response(cachedStream, {
      headers: {
        'Content-Type': 'text/event-stream',
        'Cache-Control': 'no-cache',
        'X-Cache': 'HIT',
      },
    });
  }

  const apiKey = env.GEMINI_API_KEY?.trim();
  if (!apiKey) {
    return jsonResponse(
      { success: false, error: 'GEMINI_API_KEY is not configured in Worker secrets.' },
      503
    );
  }

  const aiRl = await checkRateLimit(env, 'ai_chat', user.id, 20, 60);
  if (!aiRl.allowed) {
    return jsonResponse(
      {
        success: false,
        error: `Rate limit exceeded. Try again in ${aiRl.resetSeconds}s.`,
        retry_after: aiRl.resetSeconds,
      },
      429,
      rateLimitHeaders(aiRl)
    );
  }

  const session = await db.ensureChatSession(sessionId, user.id, user.username, message);
  const existingMsgs = await db.getSessionMessages(user.username, sessionId);
  const { summary, recentMessages } = await prepareCompressedContext(env, db, session, existingMsgs);

  await db.saveChatMessage(sessionId, user.username, 'user', message);

  const systemInstruction = buildSystemInstruction(sensorContext, user, summary);
  const contents = buildGeminiContents(recentMessages, message);

  const geminiRes = await fetch(
    `https://generativelanguage.googleapis.com/v1beta/models/${encodeURIComponent(
      model
    )}:streamGenerateContent?alt=sse&key=${encodeURIComponent(apiKey)}`,
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        systemInstruction: { parts: [{ text: systemInstruction }] },
        contents,
        generationConfig: { temperature: 0.3, maxOutputTokens: 2048 },
      }),
    }
  );

  if (!geminiRes.ok || !geminiRes.body) {
    const errText = await geminiRes.text();
    return jsonResponse(
      { success: false, error: `Gemini API error (${geminiRes.status}): ${errText.slice(0, 200)}` },
      502
    );
  }

  const encoder = new TextEncoder();
  const decoder = new TextDecoder();
  const { readable, writable } = new TransformStream();
  const writer = writable.getWriter();

  const streamPromise = (async () => {
    let fullResponse = '';
    let buffer = '';
    const reader = geminiRes.body!.getReader();

    try {
      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        const events = buffer.split(/\r?\n\r?\n/);
        buffer = events.pop() || '';

        for (const evt of events) {
          const dataLine = evt.split(/\r?\n/).find((l) => l.startsWith('data: '));
          if (!dataLine) continue;
          const payloadStr = dataLine.slice(6).trim();
          if (!payloadStr || payloadStr === '[DONE]') continue;
          try {
            const parsed = JSON.parse(payloadStr) as {
              candidates?: Array<{ content?: { parts?: Array<{ text?: string }> } }>;
            };
            const piece =
              parsed.candidates?.[0]?.content?.parts?.map((p) => p.text || '').join('') || '';
            if (piece) {
              fullResponse += piece;
              await writer.write(
                encoder.encode(`data: ${JSON.stringify({ type: 'token', token: piece })}\n\n`)
              );
            }
          } catch {
            // Ignore malformed SSE chunks
          }
        }
      }

      if (fullResponse.trim()) {
        const trimmed = fullResponse.trim();
        await db.saveChatMessage(sessionId, user.username, 'ai', trimmed);
        await setCachedReply(env, cacheKey, {
          reply: trimmed,
          model,
          cachedAt: new Date().toISOString(),
        });
      }
      await writer.write(
        encoder.encode(`data: ${JSON.stringify({ type: 'done', session_id: sessionId, cached: false })}\n\n`)
      );
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : 'Streaming interrupted';
      await writer.write(encoder.encode(`data: ${JSON.stringify({ type: 'error', error: msg })}\n\n`));
    } finally {
      await writer.close();
    }
  })();

  ctx.waitUntil(streamPromise);

  return new Response(readable, {
    headers: {
      'Content-Type': 'text/event-stream',
      'Cache-Control': 'no-cache',
      'X-Cache': 'MISS',
      ...rateLimitHeaders(aiRl),
    },
  });
}

export default {
  async fetch(request: Request, env: WorkerEnv, ctx: ExecutionContext): Promise<Response> {
    const url = new URL(request.url);
    const { pathname } = url;

    if (!pathname.startsWith('/api/')) {
      return env.ASSETS.fetch(request);
    }

    try {
      if (pathname === '/api/health' && request.method === 'GET') {
        return jsonResponse({
          status: 'healthy',
          runtime: 'cloudflare-worker',
          supabase_configured: isSupabaseConfigured(env),
          has_supabase_url: Boolean(env.SUPABASE_URL?.trim()),
          has_service_role_key: Boolean(getSupabaseServiceKey(env)),
          gemini_configured: Boolean(env.GEMINI_API_KEY?.trim()),
          has_secret_key: Boolean(env.SECRET_KEY?.trim()),
        });
      }

      const clientIp = getClientIdentifier(request);
      const generalRl = await checkRateLimit(env, 'api_general', clientIp, 60, 60);
      if (!generalRl.allowed) {
        return jsonResponse(
          {
            success: false,
            error: `Too many requests. Try again in ${generalRl.resetSeconds}s.`,
            retry_after: generalRl.resetSeconds,
          },
          429,
          rateLimitHeaders(generalRl)
        );
      }

      if (pathname === '/api/auth/register' && request.method === 'POST') {
        const authRl = await checkRateLimit(env, 'api_auth', clientIp, 15, 60);
        if (!authRl.allowed) {
          return jsonResponse(
            {
              success: false,
              error: `Too many auth attempts. Try again in ${authRl.resetSeconds}s.`,
              retry_after: authRl.resetSeconds,
            },
            429,
            rateLimitHeaders(authRl)
          );
        }
        return await handleRegister(request, env);
      }

      if (pathname === '/api/auth/login' && request.method === 'POST') {
        const authRl = await checkRateLimit(env, 'api_auth', clientIp, 15, 60);
        if (!authRl.allowed) {
          return jsonResponse(
            {
              success: false,
              error: `Too many login attempts. Try again in ${authRl.resetSeconds}s.`,
              retry_after: authRl.resetSeconds,
            },
            429,
            rateLimitHeaders(authRl)
          );
        }
        return await handleLogin(request, env);
      }

      if (pathname === '/api/auth/logout' && request.method === 'POST') {
        return jsonResponse({ success: true }, 200, {
          'Set-Cookie': buildClearSessionCookieHeader(request.url),
        });
      }

      if (pathname === '/api/auth/me' && request.method === 'GET') {
        return await handleMe(request, env);
      }

      if (pathname === '/api/history' && request.method === 'GET') {
        return await handleHistory(request, env);
      }

      if (pathname.startsWith('/api/history/') && request.method === 'GET') {
        const sid = decodeURIComponent(pathname.slice('/api/history/'.length));
        return await handleHistory(request, env, sid);
      }

      if (pathname === '/api/chat/stream' && request.method === 'POST') {
        return await handleChatStream(request, env, ctx);
      }

      if (pathname === '/api/transcribe' && request.method === 'POST') {
        return await handleTranscribe(request, env);
      }

      if (pathname === '/api/sensor/manual-input' && request.method === 'POST') {
        const body = (await request.json().catch(() => ({}))) as Record<string, unknown>;
        return jsonResponse({ success: true, values: body.values ?? {} });
      }

      return jsonResponse({ success: false, error: 'Not found' }, 404);
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : 'Internal server error';
      return jsonResponse({ success: false, error: msg }, 500);
    }
  },
};
