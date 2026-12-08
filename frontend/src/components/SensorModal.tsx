import React, { useState } from 'react';
import type { SensorReadings } from '../types';

interface SensorModalProps {
  readings: SensorReadings;
  weatherLoading: boolean;
  serialConnected: boolean;
  onClose: () => void;
  onSave: (updated: SensorReadings) => void;
  onTriggerLocationAutofill: () => Promise<void>;
  onTriggerSerialConnect: () => Promise<void>;
}

export const SensorModal: React.FC<SensorModalProps> = ({
  readings,
  weatherLoading,
  serialConnected,
  onClose,
  onSave,
  onTriggerLocationAutofill,
  onTriggerSerialConnect,
}) => {
  const [draft, setDraft] = useState<SensorReadings>(readings);

  const setNum = (field: keyof SensorReadings, raw: string) => {
    setDraft((prev) => ({
      ...prev,
      [field]: raw === '' ? null : Number(raw),
    }));
  };

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    onSave(draft);
    onClose();
  };

  return (
    <div
      className="modal-overlay show"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div className="sensor-modal">
        <div className="modal-header">
          <div className="modal-title">📡 Farm Sensor Readings</div>
          <button type="button" className="modal-close" onClick={onClose} aria-label="Close">
            ✕
          </button>
        </div>

        <div className="sensor-grid">
          <div className="sensor-card">
            <div className="sensor-card-icon">🌡️</div>
            <div className="sensor-card-label">Temperature</div>
            <div className="sensor-card-value">
              {readings.temperature !== null ? `${readings.temperature.toFixed(1)}°C` : '--'}
            </div>
          </div>

          <div className="sensor-card">
            <div className="sensor-card-icon">💧</div>
            <div className="sensor-card-label">Humidity</div>
            <div className="sensor-card-value">
              {readings.humidity !== null ? `${readings.humidity.toFixed(0)}%` : '--'}
            </div>
          </div>

          <div className="sensor-card">
            <div className="sensor-card-icon">🌱</div>
            <div className="sensor-card-label">Soil Moisture</div>
            <div className="sensor-card-value">
              {readings.moisture !== null ? `${readings.moisture.toFixed(1)}%` : '--'}
            </div>
          </div>

          <div className="sensor-card">
            <div className="sensor-card-icon">🌧️</div>
            <div className="sensor-card-label">Rainfall (24h)</div>
            <div className="sensor-card-value">
              {readings.rainfall_24h !== null ? `${readings.rainfall_24h.toFixed(1)} mm` : '--'}
            </div>
          </div>
        </div>

        <div className="npk-panel">
          <div className="npk-header">
            <div className="npk-title">Autofill & Live Hardware</div>
            <span style={{ fontSize: 12, fontWeight: 700, color: 'var(--text-muted)' }}>
              {serialConnected ? '🔌 Arduino Connected' : 'Manual / API Mode'}
            </span>
          </div>
          <div className="npk-values">
            N: {readings.N ?? '--'} &nbsp; P: {readings.P ?? '--'} &nbsp; K: {readings.K ?? '--'} &nbsp; pH:{' '}
            {readings.pH ?? '--'}
          </div>
          <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
            <button
              type="button"
              className="secondary-btn"
              style={{ flex: 1 }}
              onClick={() => void onTriggerLocationAutofill()}
              disabled={weatherLoading}
            >
              {weatherLoading ? 'Fetching…' : '📍 Autofill Weather'}
            </button>
            <button
              type="button"
              className="secondary-btn"
              style={{ flex: 1 }}
              onClick={() => void onTriggerSerialConnect()}
            >
              🔌 Connect Arduino
            </button>
          </div>
        </div>

        <form onSubmit={handleSubmit} className="auth-form" style={{ marginTop: 16 }}>
          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 10 }}>
            <div className="field-group">
              <label className="field-label">Crop</label>
              <input
                className="field-input"
                type="text"
                value={draft.crop}
                onChange={(e) => setDraft((p) => ({ ...p, crop: e.target.value }))}
                placeholder="wheat"
              />
            </div>
            <div className="field-group">
              <label className="field-label">Soil Type</label>
              <input
                className="field-input"
                type="text"
                value={draft.soil_type}
                onChange={(e) => setDraft((p) => ({ ...p, soil_type: e.target.value }))}
                placeholder="loam"
              />
            </div>
            <div className="field-group">
              <label className="field-label">City</label>
              <input
                className="field-input"
                type="text"
                value={draft.city}
                onChange={(e) => setDraft((p) => ({ ...p, city: e.target.value }))}
                placeholder="Auto-detected"
              />
            </div>
            <div className="field-group">
              <label className="field-label">Growth Stage</label>
              <select
                className="field-input"
                value={draft.stage}
                onChange={(e) => setDraft((p) => ({ ...p, stage: e.target.value }))}
              >
                <option value="vegetative">Vegetative</option>
                <option value="flowering">Flowering</option>
                <option value="fruit_set">Fruit Set</option>
                <option value="maturity">Maturity</option>
                <option value="harvest">Harvest</option>
              </select>
            </div>
            <div className="field-group">
              <label className="field-label">Temp (°C)</label>
              <input
                className="field-input"
                type="number"
                step="0.1"
                value={draft.temperature ?? ''}
                onChange={(e) => setNum('temperature', e.target.value)}
              />
            </div>
            <div className="field-group">
              <label className="field-label">Humidity (%)</label>
              <input
                className="field-input"
                type="number"
                step="1"
                value={draft.humidity ?? ''}
                onChange={(e) => setNum('humidity', e.target.value)}
              />
            </div>
            <div className="field-group">
              <label className="field-label">Moisture (%)</label>
              <input
                className="field-input"
                type="number"
                step="0.1"
                value={draft.moisture ?? ''}
                onChange={(e) => setNum('moisture', e.target.value)}
              />
            </div>
            <div className="field-group">
              <label className="field-label">pH</label>
              <input
                className="field-input"
                type="number"
                step="0.1"
                value={draft.pH ?? ''}
                onChange={(e) => setNum('pH', e.target.value)}
              />
            </div>
            <div className="field-group">
              <label className="field-label">Nitrogen (N)</label>
              <input
                className="field-input"
                type="number"
                step="1"
                value={draft.N ?? ''}
                onChange={(e) => setNum('N', e.target.value)}
              />
            </div>
            <div className="field-group">
              <label className="field-label">Phosphorus (P)</label>
              <input
                className="field-input"
                type="number"
                step="1"
                value={draft.P ?? ''}
                onChange={(e) => setNum('P', e.target.value)}
              />
            </div>
            <div className="field-group">
              <label className="field-label">Potassium (K)</label>
              <input
                className="field-input"
                type="number"
                step="1"
                value={draft.K ?? ''}
                onChange={(e) => setNum('K', e.target.value)}
              />
            </div>
            <div className="field-group">
              <label className="field-label">Rainfall (mm)</label>
              <input
                className="field-input"
                type="number"
                step="0.1"
                value={draft.rainfall_24h ?? ''}
                onChange={(e) => setNum('rainfall_24h', e.target.value)}
              />
            </div>
          </div>

          <button type="submit" className="auth-btn">
            Save Sensor Readings ✓
          </button>
        </form>
      </div>
    </div>
  );
};
