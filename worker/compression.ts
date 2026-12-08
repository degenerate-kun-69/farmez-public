import { DbChatMessage, DbChatSession, SupabaseClient, WorkerEnv } from './supabase';

export const KEEP_RECENT_MESSAGES = 8;
export const COMPRESS_TRIGGER_MESSAGES = 12;
export const COMPRESS_TRIGGER_CHARS = 5000;

export interface CompressedContext {
  summary: string | null;
  recentMessages: DbChatMessage[];
  didCompress: boolean;
}

function deterministicFallbackSummary(
  priorSummary: string | null,
  olderMessages: DbChatMessage[]
): string {
  const lines: string[] = [];
  if (priorSummary?.trim()) {
    lines.push(priorSummary.trim());
  }
  for (const msg of olderMessages) {
    const snippet = msg.content.replace(/\s+/g, ' ').trim().slice(0, 180);
    if (snippet) {
      lines.push(`${msg.sender === 'user' ? 'Farmer' : 'Advisor'}: ${snippet}`);
    }
  }
  return lines.join('\n').slice(-2400);
}

async function summarizeWithGemini(
  env: WorkerEnv,
  priorSummary: string | null,
  olderMessages: DbChatMessage[]
): Promise<string | null> {
  const apiKey = env.GEMINI_API_KEY?.trim();
  if (!apiKey) return null;

  const model = env.GEMINI_MODEL?.trim() || 'gemini-3.6-flash';
  const transcript = olderMessages
    .map((m) => `${m.sender === 'user' ? 'Farmer' : 'Advisor'}: ${m.content}`)
    .join('\n\n');

  const prompt = [
    'Compress the following agricultural advisory conversation into a concise, factual summary (max 250 words).',
    'Preserve all concrete details: crop, growth stage, soil type, location, sensor/NPK/pH/weather values, fertilizer names & quantities, timing advice, and farmer constraints.',
    priorSummary ? `\nExisting summary:\n${priorSummary}` : '',
    `\nNewer turns to fold in:\n${transcript}`,
  ]
    .filter(Boolean)
    .join('\n');

  try {
    const res = await fetch(
      `https://generativelanguage.googleapis.com/v1beta/models/${encodeURIComponent(
        model
      )}:generateContent?key=${encodeURIComponent(apiKey)}`,
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          contents: [{ role: 'user', parts: [{ text: prompt }] }],
          generationConfig: { temperature: 0.2, maxOutputTokens: 450 },
        }),
      }
    );
    if (!res.ok) return null;
    const json = (await res.json()) as {
      candidates?: Array<{ content?: { parts?: Array<{ text?: string }> } }>;
    };
    const text = json.candidates?.[0]?.content?.parts
      ?.map((p) => p.text || '')
      .join('')
      .trim();
    return text || null;
  } catch {
    return null;
  }
}

export async function prepareCompressedContext(
  env: WorkerEnv,
  db: SupabaseClient,
  session: DbChatSession,
  allMessages: DbChatMessage[]
): Promise<CompressedContext> {
  const compressedThroughId = session.compressed_through_id ?? 0;
  const uncompressed = allMessages.filter((m) => m.id > compressedThroughId);
  const totalChars = uncompressed.reduce((sum, m) => sum + m.content.length, 0);

  const shouldCompress =
    uncompressed.length > COMPRESS_TRIGGER_MESSAGES ||
    (uncompressed.length > KEEP_RECENT_MESSAGES && totalChars > COMPRESS_TRIGGER_CHARS);

  if (!shouldCompress) {
    return {
      summary: session.compressed_summary ?? null,
      recentMessages: uncompressed,
      didCompress: false,
    };
  }

  const splitIdx = Math.max(0, uncompressed.length - KEEP_RECENT_MESSAGES);
  const toCompress = uncompressed.slice(0, splitIdx);
  const recentMessages = uncompressed.slice(splitIdx);

  if (toCompress.length === 0) {
    return {
      summary: session.compressed_summary ?? null,
      recentMessages: uncompressed,
      didCompress: false,
    };
  }

  const llmSummary = await summarizeWithGemini(env, session.compressed_summary ?? null, toCompress);
  const newSummary =
    llmSummary || deterministicFallbackSummary(session.compressed_summary ?? null, toCompress);
  const newThroughId = toCompress[toCompress.length - 1].id;

  await db.updateSessionCompression(session.session_id, newSummary, newThroughId);

  return {
    summary: newSummary,
    recentMessages,
    didCompress: true,
  };
}
