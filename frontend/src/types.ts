export interface UserProfile {
  id: string;
  username: string;
  email: string;
  crop_name?: string;
  soil_type?: string;
  plant_date?: string;
}

export interface ChatMessage {
  id: string;
  sender: 'user' | 'ai';
  content: string;
  timestamp: string;
}

export interface ChatSession {
  id: string;
  title: string;
  messages: ChatMessage[];
  updatedAt: string;
  summary?: string | null;
}

export interface SensorReadings {
  crop: string;
  soil_type: string;
  stage: string;
  city: string;
  latitude?: number | null;
  longitude?: number | null;
  temperature: number | null;
  humidity: number | null;
  moisture: number | null;
  rainfall_24h: number | null;
  wind_speed: number | null;
  N: number | null;
  P: number | null;
  K: number | null;
  pH: number | null;
  weatherSource?: string;
  serialConnected?: boolean;
}
