import React, { useState, useEffect } from 'react';
import { useSerialPermission } from '../hooks/useSerialPermission';
import { useGeolocationPermission } from '../hooks/useGeolocationPermission';
import type { SensorInput } from '../App';

interface PermissionGateProps {
  onSensorDataReady: (data: Partial<SensorInput>) => void;
  initialSensorData?: Partial<SensorInput>;
}

interface ManualEntryFormProps {
  sensorData: Partial<SensorInput>;
  onChange: (field: keyof SensorInput, value: any) => void;
  onSubmit: () => void;
  deniedPermissions: string[];
  isSubmitting: boolean;
}

const ManualEntryForm: React.FC<ManualEntryFormProps> = ({
  sensorData,
  onChange,
  onSubmit,
  deniedPermissions,
  isSubmitting,
}) => {
  const [formData, setFormData] = useState<Partial<SensorInput>>(sensorData);

  useEffect(() => {
    setFormData(sensorData);
  }, [sensorData]);

  const handleChange = (field: keyof SensorInput, value: any) => {
    setFormData((prev: Partial<SensorInput>) => ({ ...prev, [field]: value }));
    onChange(field, value);
  };

  return (
    <div style={{
      border: '2px solid #e67e22',
      borderRadius: 8,
      padding: '20px',
      marginTop: '16px',
      background: '#fef9e7',
    }}>
      <div style={{
        display: 'flex',
        alignItems: 'center',
        gap: '8px',
        marginBottom: '16px',
        padding: '12px',
        background: '#fdf2e9',
        borderRadius: 6,
      }}>
        <span style={{ fontSize: '1.2rem' }}>⚠️</span>
        <div>
          <strong>Permission Denied</strong>
          <div style={{ fontSize: '0.85rem', color: '#7d6608', marginTop: '4px' }}>
            The following permissions were denied: <strong>{deniedPermissions.join(', ')}</strong>.
            Please enter the values manually below.
          </div>
        </div>
      </div>

      <form onSubmit={e => { e.preventDefault(); onSubmit(); }}>
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))', gap: '12px' }}>
          {/* Location / Weather fields */}
          {(deniedPermissions.includes('Geolocation') || deniedPermissions.includes('Location')) && (
            <>
              <div>
                <label style={{ display: 'block', fontSize: '0.85rem', marginBottom: '4px', fontWeight: 500 }}>
                  City (for weather data)
                </label>
                <input
                  type="text"
                  value={formData.city || ''}
                  onChange={e => handleChange('city', e.target.value)}
                  placeholder="e.g., Delhi, Mumbai, Chennai"
                  style={{ width: '100%', padding: '8px', border: '1px solid #ddd', borderRadius: 4 }}
                />
              </div>
              <div>
                <label style={{ display: 'block', fontSize: '0.85rem', marginBottom: '4px', fontWeight: 500 }}>
                  Temperature (°C)
                </label>
                <input
                  type="number"
                  value={formData.temp ?? ''}
                  onChange={e => handleChange('temp', Number(e.target.value) || 25)}
                  placeholder="28"
                  min="-10"
                  max="50"
                  step="0.5"
                  style={{ width: '100%', padding: '8px', border: '1px solid #ddd', borderRadius: 4 }}
                />
              </div>
              <div>
                <label style={{ display: 'block', fontSize: '0.85rem', marginBottom: '4px', fontWeight: 500 }}>
                  Humidity (%)
                </label>
                <input
                  type="number"
                  value={formData.humidity ?? ''}
                  onChange={e => handleChange('humidity', Number(e.target.value) || 60)}
                  placeholder="65"
                  min="0"
                  max="100"
                  step="1"
                  style={{ width: '100%', padding: '8px', border: '1px solid #ddd', borderRadius: 4 }}
                />
              </div>
              <div>
                <label style={{ display: 'block', fontSize: '0.85rem', marginBottom: '4px', fontWeight: 500 }}>
                  Rainfall (24h, mm)
                </label>
                <input
                  type="number"
                  value={formData.rainfall_24h ?? ''}
                  onChange={e => handleChange('rainfall_24h', Number(e.target.value) || 0)}
                  placeholder="10.5"
                  min="0"
                  step="0.1"
                  style={{ width: '100%', padding: '8px', border: '1px solid #ddd', borderRadius: 4 }}
                />
              </div>
              <div>
                <label style={{ display: 'block', fontSize: '0.85rem', marginBottom: '4px', fontWeight: 500 }}>
                  Wind Speed (km/h)
                </label>
                <input
                  type="number"
                  value={formData.wind_speed ?? ''}
                  onChange={e => handleChange('wind_speed', Number(e.target.value) || 5)}
                  placeholder="8"
                  min="0"
                  step="0.5"
                  style={{ width: '100%', padding: '8px', border: '1px solid #ddd', borderRadius: 4 }}
                />
              </div>
            </>
          )}

          {/* Arduino Serial fields */}
          {deniedPermissions.includes('Serial') && (
            <>
              <div style={{ gridColumn: '1 / -1', borderTop: '1px solid #e67e22', paddingTop: '12px', marginTop: '12px' }}>
                <h4 style={{ margin: '0 0 12px', color: '#b76e00' }}>Arduino Sensor Data</h4>
                <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(150px, 1fr))', gap: '12px' }}>
                  <div>
                    <label style={{ display: 'block', fontSize: '0.85rem', marginBottom: '4px', fontWeight: 500 }}>
                      Soil N (kg/ha)
                    </label>
                    <input
                      type="number"
                      value={formData.N ?? ''}
                      onChange={e => handleChange('N', Number(e.target.value) || 0)}
                      placeholder="50"
                      min="0"
                      step="1"
                      style={{ width: '100%', padding: '8px', border: '1px solid #ddd', borderRadius: 4 }}
                    />
                  </div>
                  <div>
                    <label style={{ display: 'block', fontSize: '0.85rem', marginBottom: '4px', fontWeight: 500 }}>
                      Soil P (kg/ha)
                    </label>
                    <input
                      type="number"
                      value={formData.P ?? ''}
                      onChange={e => handleChange('P', Number(e.target.value) || 0)}
                      placeholder="30"
                      min="0"
                      step="1"
                      style={{ width: '100%', padding: '8px', border: '1px solid #ddd', borderRadius: 4 }}
                    />
                  </div>
                  <div>
                    <label style={{ display: 'block', fontSize: '0.85rem', marginBottom: '4px', fontWeight: 500 }}>
                      Soil K (kg/ha)
                    </label>
                    <input
                      type="number"
                      value={formData.K ?? ''}
                      onChange={e => handleChange('K', Number(e.target.value) || 0)}
                      placeholder="40"
                      min="0"
                      step="1"
                      style={{ width: '100%', padding: '8px', border: '1px solid #ddd', borderRadius: 4 }}
                    />
                  </div>
                  <div>
                    <label style={{ display: 'block', fontSize: '0.85rem', marginBottom: '4px', fontWeight: 500 }}>
                      Soil pH
                    </label>
                    <input
                      type="number"
                      value={formData.pH ?? ''}
                      onChange={e => handleChange('pH', Number(e.target.value) || 6.5)}
                      placeholder="6.5"
                      min="0"
                      max="14"
                      step="0.1"
                      style={{ width: '100%', padding: '8px', border: '1px solid #ddd', borderRadius: 4 }}
                    />
                  </div>
                </div>
              </div>
            </>
          )}
        </div>

        <button
          type="submit"
          disabled={isSubmitting}
          style={{
            marginTop: '16px',
            width: '100%',
            padding: '12px',
            background: '#e67e22',
            color: 'white',
            border: 'none',
            borderRadius: 6,
            fontSize: '1rem',
            fontWeight: 500,
            cursor: isSubmitting ? 'not-allowed' : 'pointer',
            opacity: isSubmitting ? 0.6 : 1,
          }}
        >
          {isSubmitting ? 'Generating Advisory...' : 'Generate Advisory with Manual Values'}
        </button>
      </form>
    </div>
  );
};

export const PermissionGate: React.FC<PermissionGateProps> = ({
  onSensorDataReady,
  initialSensorData = {},
}) => {
  const [step, setStep] = useState<'request' | 'reading' | 'manual' | 'complete'>('request');
  const [deniedPermissions, setDeniedPermissions] = useState<string[]>([]);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [collectedData, setCollectedData] = useState<Partial<SensorInput>>(initialSensorData);

  const serial = useSerialPermission();
  const geo = useGeolocationPermission();

  // Request permissions on mount
  useEffect(() => {
    const requestPermissions = async () => {
      const denied: string[] = [];

      // Request geolocation first (for weather)
      if (geo.isSupported) {
        const position = await geo.requestPosition();
        if (!position) {
          denied.push('Geolocation');
        } else {
          // Try to get city from coordinates
          try {
            const response = await fetch(
              `https://nominatim.openstreetmap.org/reverse?format=json&lat=${position.latitude}&lon=${position.longitude}&zoom=10&addressdetails=1`,
              { headers: { 'User-Agent': 'FarmEZ/1.0' } }
            );
            const data = await response.json();
            const city = data.address?.city || data.address?.town || data.address?.village || '';
            setCollectedData((prev: Partial<SensorInput>) => ({
              ...prev,
              city,
              temp: prev.temp ?? 25,
              humidity: prev.humidity ?? 60,
              wind_speed: prev.wind_speed ?? 5,
              rainfall_24h: prev.rainfall_24h ?? 0,
            }));
          } catch {
            // Ignore reverse geocoding errors
          }
        }
      } else {
        denied.push('Geolocation');
      }

      // Request serial port (for Arduino)
      if (serial.isSupported) {
        const portInfo = await serial.requestPort();
        if (!portInfo) {
          denied.push('Serial');
        } else {
          // Port granted - we can read from it
          // For now, just note that we have access
          console.log('Serial port granted:', portInfo.name);
        }
      } else {
        denied.push('Serial');
      }

      setDeniedPermissions(denied);
      if (denied.length > 0) {
        setStep('manual');
      } else {
        setStep('complete');
        onSensorDataReady(collectedData);
      }
    };

    requestPermissions();
  }, [serial, geo, onSensorDataReady, collectedData]);

  const handleManualSubmit = () => {
    setIsSubmitting(true);
    onSensorDataReady(collectedData);
    setStep('complete');
    setIsSubmitting(false);
  };

  const handleManualChange = (field: keyof SensorInput, value: any) => {
    setCollectedData((prev: Partial<SensorInput>) => ({ ...prev, [field]: value }));
  };

  if (step === 'request' || step === 'reading') {
    return (
      <div style={{
        textAlign: 'center',
        padding: '40px',
        background: '#f8f9fa',
        borderRadius: 8,
        border: '1px solid #dee2e6',
      }}>
        <div style={{ fontSize: '3rem', marginBottom: '16px' }}>🔐</div>
        <h3 style={{ margin: '0 0 12px' }}>Requesting Permissions</h3>
        <p style={{ color: '#666', marginBottom: '20px' }}>
          Farm EZ needs access to your location (for weather data) and serial port (for Arduino sensors)
          to provide accurate fertilizer recommendations.
        </p>
        <div style={{ display: 'flex', gap: '16px', justifyContent: 'center', flexWrap: 'wrap' }}>
          <div style={{
            padding: '12px 20px',
            background: geo.isSupported ? '#e8f5e9' : '#fce4ec',
            borderRadius: 8,
            border: `1px solid ${geo.isSupported ? '#4caf50' : '#e91e63'}`,
          }}>
            <div style={{ fontWeight: 500 }}>📍 Location</div>
            <div style={{ fontSize: '0.85rem', color: '#666' }}>
              {geo.permissionState === 'granted' ? 'Granted ✓' :
               geo.permissionState === 'denied' ? 'Denied ✗' :
               geo.permissionState === 'prompt' ? 'Requesting...' : 'Checking...'}
            </div>
          </div>
          <div style={{
            padding: '12px 20px',
            background: serial.isSupported ? '#e8f5e9' : '#fce4ec',
            borderRadius: 8,
            border: `1px solid ${serial.isSupported ? '#4caf50' : '#e91e63'}`,
          }}>
            <div style={{ fontWeight: 500 }}>🔌 Arduino (Serial)</div>
            <div style={{ fontSize: '0.85rem', color: '#666' }}>
              {serial.permissionState === 'granted' ? 'Granted ✓' :
               serial.permissionState === 'denied' ? 'Denied ✗' :
               serial.permissionState === 'prompt' ? 'Requesting...' : 'Checking...'}
            </div>
          </div>
        </div>
        {serial.error && (
          <div style={{ marginTop: '12px', padding: '8px', background: '#fce4ec', borderRadius: 4, color: '#c62828', fontSize: '0.85rem' }}>
            {serial.error}
          </div>
        )}
        {geo.error && (
          <div style={{ marginTop: '12px', padding: '8px', background: '#fce4ec', borderRadius: 4, color: '#c62828', fontSize: '0.85rem' }}>
            {geo.error}
          </div>
        )}
      </div>
    );
  }

  if (step === 'manual') {
    return (
      <ManualEntryForm
        sensorData={collectedData}
        onChange={handleManualChange}
        onSubmit={handleManualSubmit}
        deniedPermissions={deniedPermissions}
        isSubmitting={isSubmitting}
      />
    );
  }

  return null; // step === 'complete' - parent handles display
};

// Hook for reading Arduino serial data
export function useArduinoSensorReader(port: SerialPort | null) {
  const [sensorData, setSensorData] = useState<Partial<SensorInput>>({});
  const [isReading, setIsReading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const startReading = async () => {
    if (!port) return;
    setIsReading(true);
    setError(null);

    try {
      await port.open({ baudRate: 9600 });
      const reader = port.readable!.getReader();
      const decoder = new TextDecoder();
      let buffer = '';

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });

        // Parse lines (assuming JSON lines or CSV)
        const lines = buffer.split('\n');
        buffer = lines.pop() || '';

        for (const line of lines) {
          if (line.trim()) {
            try {
              // Try parsing as JSON first
              const data = JSON.parse(line);
              if (data.N !== undefined || data.P !== undefined || data.K !== undefined || data.pH !== undefined) {
                setSensorData((prev: Partial<SensorInput>) => ({ ...prev, ...data }));
              }
            } catch {
              // Try CSV: N,P,K,pH
              const parts = line.split(',').map(s => s.trim());
              if (parts.length >= 4) {
                const [N, P, K, pH] = parts.map(Number);
                if (!isNaN(N) && !isNaN(P) && !isNaN(K) && !isNaN(pH)) {
                  setSensorData({ N, P, K, pH });
                }
              }
            }
          }
        }
      }
    } catch (err: any) {
      setError(`Read error: ${err.message}`);
    } finally {
      setIsReading(false);
    }
  };

  const stopReading = async () => {
    if (port) {
      try {
        await port.close();
      } catch (e) {
        // Ignore
      }
    }
    setIsReading(false);
  };

  return { sensorData, isReading, error, startReading, stopReading };
}