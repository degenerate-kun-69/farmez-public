import { useState, useCallback, useEffect, useRef } from 'react';

export interface SerialSensorPayload {
  N?: number;
  P?: number;
  K?: number;
  pH?: number;
  moisture?: number;
  temperature?: number;
  humidity?: number;
}

function parseSerialLine(rawLine: string): SerialSensorPayload | null {
  const line = rawLine.trim();
  if (!line) return null;

  try {
    const parsed = JSON.parse(line);
    if (parsed && typeof parsed === 'object') {
      const payload: SerialSensorPayload = {};
      if (typeof parsed.N === 'number') payload.N = parsed.N;
      if (typeof parsed.nitrogen === 'number') payload.N = parsed.nitrogen;
      if (typeof parsed.P === 'number') payload.P = parsed.P;
      if (typeof parsed.phosphorus === 'number') payload.P = parsed.phosphorus;
      if (typeof parsed.K === 'number') payload.K = parsed.K;
      if (typeof parsed.potassium === 'number') payload.K = parsed.potassium;
      if (typeof parsed.pH === 'number') payload.pH = parsed.pH;
      if (typeof parsed.ph === 'number') payload.pH = parsed.ph;
      if (typeof parsed.moisture === 'number') payload.moisture = parsed.moisture;
      if (typeof parsed.temp === 'number') payload.temperature = parsed.temp;
      if (typeof parsed.temperature === 'number') payload.temperature = parsed.temperature;
      if (typeof parsed.humidity === 'number') payload.humidity = parsed.humidity;
      return Object.keys(payload).length > 0 ? payload : null;
    }
  } catch {
    // Fall through to CSV / key=value parsing
  }

  // key=value pairs like N:50,P:30,K:40,pH:6.5 or N=50,P=30,K=40
  if (line.includes('=') || line.includes(':')) {
    const payload: SerialSensorPayload = {};
    for (const part of line.split(',')) {
      const [rawKey, rawVal] = part.split(/[:=]/);
      if (!rawKey || rawVal === undefined) continue;
      const num = Number(rawVal.trim());
      if (!Number.isFinite(num)) continue;
      const k = rawKey.trim().toLowerCase();
      if (k === 'n' || k === 'nitrogen') payload.N = num;
      else if (k === 'p' || k === 'phosphorus') payload.P = num;
      else if (k === 'k' || k === 'potassium') payload.K = num;
      else if (k === 'ph') payload.pH = num;
      else if (k === 'moisture' || k === 'soil_moisture') payload.moisture = num;
      else if (k === 'temp' || k === 'temperature') payload.temperature = num;
      else if (k === 'humidity') payload.humidity = num;
    }
    if (Object.keys(payload).length > 0) return payload;
  }

  // CSV fallback: N,P,K,pH[,moisture,temperature,humidity]
  const nums = line.split(',').map((s) => Number(s.trim()));
  if (nums.length >= 3 && nums.slice(0, 3).every((n) => Number.isFinite(n))) {
    const payload: SerialSensorPayload = { N: nums[0], P: nums[1], K: nums[2] };
    if (Number.isFinite(nums[3])) payload.pH = nums[3];
    if (Number.isFinite(nums[4])) payload.moisture = nums[4];
    if (Number.isFinite(nums[5])) payload.temperature = nums[5];
    if (Number.isFinite(nums[6])) payload.humidity = nums[6];
    return payload;
  }

  return null;
}

export function useSerialPermission(onSensorData?: (data: SerialSensorPayload) => void) {
  const isSupported = typeof navigator !== 'undefined' && 'serial' in navigator;
  const [permissionState, setPermissionState] = useState<'prompt' | 'granted' | 'denied' | 'unknown'>(
    isSupported ? 'unknown' : 'denied'
  );
  const [port, setPort] = useState<SerialPort | null>(null);
  const [isReading, setIsReading] = useState(false);
  const [error, setError] = useState<string | null>(
    isSupported ? null : 'Web Serial API requires Chrome or Edge over HTTPS / localhost.'
  );

  const readerRef = useRef<ReadableStreamDefaultReader<Uint8Array> | null>(null);
  const onSensorDataRef = useRef(onSensorData);
  useEffect(() => {
    onSensorDataRef.current = onSensorData;
  }, [onSensorData]);

  useEffect(() => {
    if (!isSupported) return;
    navigator.serial
      .getPorts()
      .then((portsList) => {
        if (portsList.length > 0) {
          setPort(portsList[0]);
          setPermissionState('granted');
        } else {
          setPermissionState('prompt');
        }
      })
      .catch(() => {
        // Ignore
      });
  }, [isSupported]);

  const startReadingPort = useCallback(async (targetPort: SerialPort) => {
    setIsReading(true);
    try {
      if (!targetPort.readable) {
        await targetPort.open({ baudRate: 9600 });
      }
      const readable = targetPort.readable;
      if (!readable) return;

      const reader = readable.getReader();
      readerRef.current = reader;
      const decoder = new TextDecoder();
      let buffer = '';

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split(/\r?\n/);
        buffer = lines.pop() || '';
        for (const line of lines) {
          const parsed = parseSerialLine(line);
          if (parsed && onSensorDataRef.current) {
            onSensorDataRef.current(parsed);
          }
        }
      }
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : 'Serial read interrupted';
      setError(`Serial read error: ${msg}`);
    } finally {
      readerRef.current = null;
      setIsReading(false);
    }
  }, []);

  const requestAndConnect = useCallback(async (): Promise<boolean> => {
    if (!isSupported) {
      setError('Web Serial API is not supported in this browser.');
      return false;
    }

    setError(null);
    try {
      const selectedPort = await navigator.serial.requestPort();
      setPort(selectedPort);
      setPermissionState('granted');
      void startReadingPort(selectedPort);
      return true;
    } catch (err: unknown) {
      const name = err instanceof Error ? err.name : '';
      if (name === 'NotFoundError') {
        setError('No serial port selected.');
      } else if (name === 'SecurityError') {
        setError('Serial port permission denied.');
        setPermissionState('denied');
      } else {
        setError(err instanceof Error ? err.message : 'Failed to connect serial port.');
      }
      return false;
    }
  }, [isSupported, startReadingPort]);

  const disconnect = useCallback(async () => {
    try {
      await readerRef.current?.cancel();
      await port?.close();
    } catch {
      // Ignore close errors
    }
    setIsReading(false);
    setPort(null);
  }, [port]);

  return {
    isSupported,
    permissionState,
    port,
    isReading,
    error,
    requestAndConnect,
    disconnect,
  };
}
