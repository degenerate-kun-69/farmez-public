export interface WorkerEnv {
  ASSETS: Fetcher;
  SESSIONS?: KVNamespace;
  DB?: D1Database;
  SUPABASE_URL?: string;
  SUPABASE_SERVICE_ROLE_KEY?: string;
  SUPABASE_SECRET_KEY?: string;
  GEMINI_API_KEY?: string;
  GEMINI_MODEL?: string;
  SECRET_KEY?: string;
  ENVIRONMENT?: string;
}

export interface DbUser {
  id: number;
  user_uuid: string;
  username: string;
  email: string;
  password_hash: string;
  created_at: string;
  last_login: string | null;
  is_active: boolean;
}

export interface DbUserEvent {
  id: number;
  user_uuid: string;
  crop_name: string;
  plant_date: string;
  soil_type: string;
  created_at: string;
}

export interface DbChatSession {
  session_id: string;
  user_uuid: string;
  username: string;
  title: string;
  compressed_summary: string | null;
  compressed_through_id: number | null;
  updated_at: string;
  created_at: string;
}

export interface DbChatMessage {
  id: number;
  session_id: string;
  username: string;
  sender: 'user' | 'ai';
  content: string;
  created_at: string;
}

export function getSupabaseServiceKey(env: WorkerEnv): string {
  return (env.SUPABASE_SERVICE_ROLE_KEY || env.SUPABASE_SECRET_KEY || '').trim();
}

export function isSupabaseConfigured(env: WorkerEnv): boolean {
  return Boolean(env.SUPABASE_URL?.trim() && getSupabaseServiceKey(env));
}

export class SupabaseClient {
  private readonly baseUrl: string;
  private readonly apiKey: string;

  constructor(url: string, serviceRoleKey: string) {
    this.baseUrl = `${url.replace(/\/+$/, '')}/rest/v1`;
    this.apiKey = serviceRoleKey;
  }

  private async request<T>(
    tableAndQuery: string,
    init: RequestInit & { prefer?: string } = {}
  ): Promise<T> {
    const headers = new Headers(init.headers);
    headers.set('apikey', this.apiKey);
    // Legacy service_role JWTs (eyJ...) also use Authorization: Bearer; new sb_secret_ keys must NOT.
    if (!this.apiKey.startsWith('sb_secret_') && !this.apiKey.startsWith('sb_publishable_')) {
      headers.set('Authorization', `Bearer ${this.apiKey}`);
    }
    headers.set('Content-Type', 'application/json');
    if (init.prefer) {
      headers.set('Prefer', init.prefer);
    }

    const res = await fetch(`${this.baseUrl}/${tableAndQuery}`, {
      ...init,
      headers,
    });

    if (!res.ok) {
      const errText = await res.text();
      throw new Error(`Supabase ${res.status}: ${errText}`);
    }

    const text = await res.text();
    if (!text) {
      return [] as unknown as T;
    }
    return JSON.parse(text) as T;
  }

  async findUserByIdentifier(identifier: string): Promise<DbUser | null> {
    const clean = encodeURIComponent(identifier.trim().toLowerCase());
    const rows = await this.request<DbUser[]>(
      `users?or=(username.eq.${clean},email.eq.${clean})&is_active=eq.true&limit=1`
    );
    return rows[0] ?? null;
  }

  async findUserByUuid(userUuid: string): Promise<DbUser | null> {
    const clean = encodeURIComponent(userUuid);
    const rows = await this.request<DbUser[]>(`users?user_uuid=eq.${clean}&limit=1`);
    return rows[0] ?? null;
  }

  async checkUserExists(username: string, email: string): Promise<'username' | 'email' | null> {
    const u = encodeURIComponent(username.trim().toLowerCase());
    const e = encodeURIComponent(email.trim().toLowerCase());
    const byUser = await this.request<DbUser[]>(`users?username=eq.${u}&select=id&limit=1`);
    if (byUser.length > 0) return 'username';
    const byEmail = await this.request<DbUser[]>(`users?email=eq.${e}&select=id&limit=1`);
    if (byEmail.length > 0) return 'email';
    return null;
  }

  async createUser(input: {
    user_uuid: string;
    username: string;
    email: string;
    password_hash: string;
    crop_name: string;
    plant_date: string;
    soil_type: string;
  }): Promise<DbUser> {
    const created = await this.request<DbUser[]>('users', {
      method: 'POST',
      prefer: 'return=representation',
      body: JSON.stringify({
        user_uuid: input.user_uuid,
        username: input.username.trim().toLowerCase(),
        email: input.email.trim().toLowerCase(),
        password_hash: input.password_hash,
        is_active: true,
      }),
    });

    await this.request('user_events', {
      method: 'POST',
      body: JSON.stringify({
        user_uuid: input.user_uuid,
        crop_name: input.crop_name.trim().toLowerCase(),
        plant_date: input.plant_date,
        soil_type: input.soil_type.trim().toLowerCase(),
      }),
    });

    return created[0];
  }

  async updateLastLogin(userUuid: string): Promise<void> {
    const clean = encodeURIComponent(userUuid);
    await this.request(`users?user_uuid=eq.${clean}`, {
      method: 'PATCH',
      body: JSON.stringify({ last_login: new Date().toISOString() }),
    });
  }

  async getLatestUserEvent(userUuid: string): Promise<DbUserEvent | null> {
    const clean = encodeURIComponent(userUuid);
    const rows = await this.request<DbUserEvent[]>(
      `user_events?user_uuid=eq.${clean}&order=created_at.desc&limit=1`
    );
    return rows[0] ?? null;
  }

  async ensureChatSession(
    sessionId: string,
    userUuid: string,
    username: string,
    titleHint: string
  ): Promise<DbChatSession> {
    const clean = encodeURIComponent(sessionId);
    const existing = await this.request<DbChatSession[]>(
      `chat_sessions?session_id=eq.${clean}&limit=1`
    );
    if (existing[0]) {
      return existing[0];
    }

    const title = titleHint.slice(0, 40) + (titleHint.length > 40 ? '…' : '');
    const created = await this.request<DbChatSession[]>('chat_sessions', {
      method: 'POST',
      prefer: 'return=representation',
      body: JSON.stringify({
        session_id: sessionId,
        user_uuid: userUuid,
        username,
        title: title || 'New Chat',
        compressed_through_id: 0,
      }),
    });
    return created[0];
  }

  async getSessionMessages(username: string, sessionId: string): Promise<DbChatMessage[]> {
    const u = encodeURIComponent(username);
    const s = encodeURIComponent(sessionId);
    return this.request<DbChatMessage[]>(
      `chat_messages?username=eq.${u}&session_id=eq.${s}&order=id.asc`
    );
  }

  async getAllUserMessages(username: string): Promise<DbChatMessage[]> {
    const u = encodeURIComponent(username);
    return this.request<DbChatMessage[]>(
      `chat_messages?username=eq.${u}&order=created_at.asc,id.asc`
    );
  }

  async saveChatMessage(
    sessionId: string,
    username: string,
    sender: 'user' | 'ai',
    content: string
  ): Promise<DbChatMessage> {
    const rows = await this.request<DbChatMessage[]>('chat_messages', {
      method: 'POST',
      prefer: 'return=representation',
      body: JSON.stringify({
        session_id: sessionId,
        username,
        sender,
        content,
      }),
    });

    const cleanSid = encodeURIComponent(sessionId);
    await this.request(`chat_sessions?session_id=eq.${cleanSid}`, {
      method: 'PATCH',
      body: JSON.stringify({ updated_at: new Date().toISOString() }),
    });

    return rows[0];
  }

  async updateSessionCompression(
    sessionId: string,
    summary: string,
    compressedThroughId: number
  ): Promise<void> {
    const cleanSid = encodeURIComponent(sessionId);
    await this.request(`chat_sessions?session_id=eq.${cleanSid}`, {
      method: 'PATCH',
      body: JSON.stringify({
        compressed_summary: summary,
        compressed_through_id: compressedThroughId,
        updated_at: new Date().toISOString(),
      }),
    });
  }
}
