import { sha256Hex } from './auth';
import { WorkerEnv } from './supabase';

export const CACHE_TTL_SECONDS = 86400; // 24 hours

export interface RateLimitResult {
  allowed: boolean;
  limit: number;
  remaining: number;
  resetSeconds: number;
}

export interface CachedChatReply {
  reply: string;
  model: string;
  cachedAt: string;
}

function stableSortValue(value: unknown): unknown {
  if (Array.isArray(value)) {
    return value.map(stableSortValue);
  }
  if (value && typeof value === 'object') {
    const sorted: Record<string, unknown> = {};
    for (const key of Object.keys(value as Record<string, unknown>).sort()) {
      const v = (value as Record<string, unknown>)[key];
      if (v !== undefined) {
        sorted[key] = stableSortValue(v);
      }
    }
    return sorted;
  }
  if (typeof value === 'string') {
    return value.trim().toLowerCase();
  }
  return value;
}

export function normalizePrompt(prompt: string): string {
  return prompt.trim().toLowerCase().replace(/\s+/g, ' ');
}

export function extractCacheableData(
  sensorContext: Record<string, unknown> | undefined,
  userProfile: { crop_name?: string; soil_type?: string; plant_date?: string }
): Record<string, unknown> {
  const data: Record<string, unknown> = {};
  const allowedKeys = [
    'crop',
    'soil_type',
    'stage',
    'city',
    'temperature',
    'humidity',
    'moisture',
    'rainfall_24h',
    'wind_speed',
    'N',
    'P',
    'K',
    'pH',
  ];

  if (sensorContext) {
    for (const key of allowedKeys) {
      const val = sensorContext[key];
      if (val !== undefined && val !== null && val !== '') {
        data[key] = val;
      }
    }
  }

  if (userProfile.crop_name && !data.crop) data.crop = userProfile.crop_name;
  if (userProfile.soil_type && !data.soil_type) data.soil_type = userProfile.soil_type;
  if (userProfile.plant_date) data.plant_date = userProfile.plant_date;

  return stableSortValue(data) as Record<string, unknown>;
}

export async function buildResponseCacheKey(
  model: string,
  prompt: string,
  sensorContext: Record<string, unknown> | undefined,
  userProfile: { crop_name?: string; soil_type?: string; plant_date?: string }
): Promise<string> {
  const canonical = JSON.stringify({
    model: model.trim().toLowerCase(),
    prompt: normalizePrompt(prompt),
    data: extractCacheableData(sensorContext, userProfile),
  });
  const digest = await sha256Hex(canonical);
  return `resp_cache:v1:${digest}`;
}

export async function getCachedReply(
  env: WorkerEnv,
  cacheKey: string
): Promise<CachedChatReply | null> {
  if (env.SESSIONS) {
    try {
      const raw = await env.SESSIONS.get(cacheKey);
      if (raw) {
        return JSON.parse(raw) as CachedChatReply;
      }
    } catch {
      // Fall through to Edge Cache
    }
  }

  try {
    const edgeCache = await caches.open('farmez-response-cache');
    const cacheUrl = `https://cache.farmez.internal/${encodeURIComponent(cacheKey)}`;
    const matched = await edgeCache.match(new Request(cacheUrl));
    if (matched) {
      return (await matched.json()) as CachedChatReply;
    }
  } catch {
    // Ignore cache read errors
  }
  return null;
}

export async function setCachedReply(
  env: WorkerEnv,
  cacheKey: string,
  entry: CachedChatReply
): Promise<void> {
  const serialized = JSON.stringify(entry);

  if (env.SESSIONS) {
    try {
      await env.SESSIONS.put(cacheKey, serialized, { expirationTtl: CACHE_TTL_SECONDS });
    } catch {
      // Ignore KV write failures
    }
  }

  try {
    const edgeCache = await caches.open('farmez-response-cache');
    const cacheUrl = `https://cache.farmez.internal/${encodeURIComponent(cacheKey)}`;
    await edgeCache.put(
      new Request(cacheUrl),
      new Response(serialized, {
        headers: {
          'Content-Type': 'application/json',
          'Cache-Control': `public, max-age=${CACHE_TTL_SECONDS}`,
        },
      })
    );
  } catch {
    // Ignore Edge Cache write failures
  }
}

export function getClientIdentifier(request: Request, fallback = 'anon'): string {
  return (
    request.headers.get('CF-Connecting-IP') ||
    request.headers.get('X-Forwarded-For')?.split(',')[0]?.trim() ||
    fallback
  );
}

export async function checkRateLimit(
  env: WorkerEnv,
  bucket: string,
  identifier: string,
  limit: number,
  windowSeconds = 60
): Promise<RateLimitResult> {
  const nowSec = Math.floor(Date.now() / 1000);
  const windowId = Math.floor(nowSec / windowSeconds);
  const resetSeconds = Math.max(1, (windowId + 1) * windowSeconds - nowSec);

  if (!env.SESSIONS) {
    return { allowed: true, limit, remaining: limit, resetSeconds };
  }

  const key = `rl:${bucket}:${identifier}:${windowId}`;
  try {
    const existingRaw = await env.SESSIONS.get(key);
    const current = existingRaw ? parseInt(existingRaw, 10) || 0 : 0;
    if (current >= limit) {
      return { allowed: false, limit, remaining: 0, resetSeconds };
    }
    const next = current + 1;
    // Cloudflare KV requires expirationTtl >= 60
    await env.SESSIONS.put(key, String(next), {
      expirationTtl: Math.max(60, windowSeconds * 2),
    });
    return {
      allowed: true,
      limit,
      remaining: Math.max(0, limit - next),
      resetSeconds,
    };
  } catch {
    return { allowed: true, limit, remaining: limit, resetSeconds };
  }
}

export function rateLimitHeaders(rl: RateLimitResult): Record<string, string> {
  return {
    'X-RateLimit-Limit': String(rl.limit),
    'X-RateLimit-Remaining': String(rl.remaining),
    'X-RateLimit-Reset': String(rl.resetSeconds),
    ...(rl.allowed ? {} : { 'Retry-After': String(rl.resetSeconds) }),
  };
}
