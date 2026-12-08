import React from 'react';

interface PermissionPopupsProps {
  activePopup: 'location' | 'serial' | null;
  locationStatus: 'prompt' | 'granted' | 'denied' | 'unknown';
  locationLoading: boolean;
  locationError: string | null;
  weatherSummary: string | null;
  serialSupported: boolean;
  serialStatus: 'prompt' | 'granted' | 'denied' | 'unknown';
  serialConnected: boolean;
  serialError: string | null;
  onAllowLocation: () => Promise<void>;
  onSkipLocation: () => void;
  onAllowSerial: () => Promise<void>;
  onSkipSerial: () => void;
  onClose: () => void;
}

export const PermissionPopups: React.FC<PermissionPopupsProps> = ({
  activePopup,
  locationStatus,
  locationLoading,
  locationError,
  weatherSummary,
  serialSupported,
  serialStatus,
  serialConnected,
  serialError,
  onAllowLocation,
  onSkipLocation,
  onAllowSerial,
  onSkipSerial,
  onClose,
}) => {
  if (!activePopup) return null;

  return (
    <div
      className="modal-overlay show"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      {activePopup === 'location' && (
        <div className="sensor-modal">
          <div className="modal-header">
            <div className="modal-title">📍 Location & Weather Autofill</div>
            <button type="button" className="modal-close" onClick={onClose} aria-label="Close">
              ✕
            </button>
          </div>

          <div className="popup-hero">
            <div className="popup-hero-icon">🌦️</div>
            <div>
              <div style={{ fontWeight: 900, fontSize: 16 }}>Autofill Local Weather & Soil Data</div>
              <div style={{ fontSize: 13, color: 'var(--text-muted)', fontWeight: 700 }}>
                Geolocation API → Open-Meteo Weather API → Sensor Strip
              </div>
            </div>
          </div>

          <p className="popup-desc">
            Allow location access so FarmEZ can automatically fetch your local temperature, humidity,
            soil moisture, rainfall, wind speed, and city to autofill your farm context.
          </p>

          {weatherSummary && (
            <div className="popup-status success">✓ Autofilled: {weatherSummary}</div>
          )}

          {locationError && <div className="popup-status error">⚠️ {locationError}</div>}

          <div className="popup-actions">
            <button
              type="button"
              className="auth-btn"
              onClick={() => void onAllowLocation()}
              disabled={locationLoading}
            >
              {locationLoading
                ? 'Fetching Weather & Autofilling…'
                : locationStatus === 'granted'
                ? 'Refresh Weather Autofill 📍'
                : 'Allow Location & Autofill 📍'}
            </button>
            <button type="button" className="secondary-btn" onClick={onSkipLocation}>
              {weatherSummary ? 'Continue to Arduino Setup →' : 'Skip for Now (Enter Manually)'}
            </button>
          </div>
        </div>
      )}

      {activePopup === 'serial' && (
        <div className="sensor-modal">
          <div className="modal-header">
            <div className="modal-title">🔌 Arduino Serial Port Access</div>
            <button type="button" className="modal-close" onClick={onClose} aria-label="Close">
              ✕
            </button>
          </div>

          <div className="popup-hero">
            <div className="popup-hero-icon">📡</div>
            <div>
              <div style={{ fontWeight: 900, fontSize: 16 }}>Connect Soil Sensor Hardware</div>
              <div style={{ fontSize: 13, color: 'var(--text-muted)', fontWeight: 700 }}>
                Web Serial API → Live NPK, pH & Moisture Autofill
              </div>
            </div>
          </div>

          <p className="popup-desc">
            Connect your Arduino / USB soil sensor to automatically stream Nitrogen (N), Phosphorus
            (P), Potassium (K), pH, and moisture readings directly into FarmEZ.
          </p>

          {!serialSupported && (
            <div className="popup-status error">
              ⚠️ Web Serial API is unavailable in this browser. Use Chrome or Edge on HTTPS/localhost,
              or enter sensor readings manually.
            </div>
          )}

          {serialConnected && (
            <div className="popup-status success">
              ✓ Serial port connected ({serialStatus}). Listening for live sensor data…
            </div>
          )}

          {serialError && <div className="popup-status error">⚠️ {serialError}</div>}

          <div className="popup-actions">
            <button
              type="button"
              className="auth-btn"
              onClick={() => void onAllowSerial()}
              disabled={!serialSupported}
            >
              {serialConnected ? 'Select Another Serial Port 🔌' : 'Allow Serial Port & Connect 🔌'}
            </button>
            <button type="button" className="secondary-btn" onClick={onSkipSerial}>
              {serialConnected ? 'Done ✓' : 'Skip / Enter Sensor Values Manually'}
            </button>
          </div>
        </div>
      )}
    </div>
  );
};
