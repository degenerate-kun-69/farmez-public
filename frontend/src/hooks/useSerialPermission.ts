import { useState, useCallback, useEffect } from 'react';

interface SerialPortInfo {
  port: SerialPort;
  name: string;
}

interface UseSerialPermissionReturn {
  isSupported: boolean;
  permissionState: 'prompt' | 'granted' | 'denied' | 'unknown';
  ports: SerialPortInfo[];
  requestPort: () => Promise<SerialPortInfo | null>;
  forgetPort: (port: SerialPort) => Promise<void>;
  error: string | null;
}

export function useSerialPermission(): UseSerialPermissionReturn {
  const [permissionState, setPermissionState] = useState<'prompt' | 'granted' | 'denied' | 'unknown'>('unknown');
  const [ports, setPorts] = useState<SerialPortInfo[]>([]);
  const [error, setError] = useState<string | null>(null);
  const isSupported = 'serial' in navigator;

  useEffect(() => {
    if (!isSupported) {
      setPermissionState('denied');
      setError('Web Serial API is not supported in this browser');
      return;
    }

    // Check existing permissions
    navigator.permissions.query({ name: 'serial' as PermissionName }).then((perm) => {
      setPermissionState(perm.state);
      perm.onchange = () => setPermissionState(perm.state);
    });

    // Get already authorized ports
    navigator.serial.getPorts().then((portsList) => {
      setPorts(portsList.map(port => ({ port, name: `Port ${portsList.indexOf(port) + 1}` })));
    });
  }, [isSupported]);

  const requestPort = useCallback(async (): Promise<SerialPortInfo | null> => {
    if (!isSupported) {
      setError('Web Serial API is not supported');
      return null;
    }

    setError(null);
    try {
      const port = await navigator.serial.requestPort();
      const portInfo = { port, name: `Port ${ports.length + 1}` };
      setPorts(prev => [...prev, portInfo]);
      setPermissionState('granted');
      return portInfo;
    } catch (err: any) {
      if (err.name === 'NotFoundError') {
        setError('No port selected');
      } else if (err.name === 'SecurityError') {
        setError('Permission denied for serial port access');
        setPermissionState('denied');
      } else {
        setError(`Failed to request port: ${err.message}`);
      }
      return null;
    }
  }, [isSupported, ports.length]);

  const forgetPort = useCallback(async (port: SerialPort) => {
    try {
      await port.forget();
      setPorts(prev => prev.filter(p => p.port !== port));
    } catch (err) {
      console.error('Failed to forget port:', err);
    }
  }, []);

  return {
    isSupported,
    permissionState,
    ports,
    requestPort,
    forgetPort,
    error,
  };
}

export function useSerialReader(port: SerialPort | null) {
  const [data, setData] = useState<string>('');
  const [isReading, setIsReading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const startReading = useCallback(async () => {
    if (!port) return;
    setIsReading(true);
    setError(null);

    try {
      await port.open({ baudRate: 9600 });
      const reader = port.readable!.getReader();
      const decoder = new TextDecoder();

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        setData(prev => prev + decoder.decode(value, { stream: true }));
      }
    } catch (err: any) {
      setError(`Read error: ${err.message}`);
    } finally {
      setIsReading(false);
    }
  }, [port]);

  const stopReading = useCallback(async () => {
    if (port) {
      try {
        await port.close();
      } catch (e) {
        // Ignore
      }
    }
    setIsReading(false);
  }, [port]);

  return { data, isReading, error, startReading, stopReading, setData };
}