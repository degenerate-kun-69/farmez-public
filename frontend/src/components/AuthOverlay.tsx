import React, { useState } from 'react';
import type { UserProfile } from '../types';

interface AuthOverlayProps {
  visible: boolean;
  onAuthenticated: (user: UserProfile, token?: string) => void;
}

const CROP_OPTIONS = [
  { value: 'wheat', label: 'Wheat 🌾', display: 'Wheat', img: '/assets/wheat.webp' },
  { value: 'rice', label: 'Rice 🌾', display: 'Rice', img: '/assets/long-grain-rice.webp' },
  { value: 'cotton', label: 'Cotton ☁️', display: 'Cotton', img: '/assets/cotton.webp' },
  { value: 'maize', label: 'Maize 🌽', display: 'Maize', img: '/assets/maize.webp' },
  { value: 'sugarcane', label: 'Sugarcane 🎋', display: 'Sugarcane', img: '/assets/sugarcane.webp' },
];

const SOIL_OPTIONS = [
  { value: 'loam', label: 'Loam', img: '/assets/loam.webp' },
  { value: 'clay', label: 'Clay', img: '/assets/clay.webp' },
  { value: 'sandy', label: 'Sandy', img: '/assets/sandy.webp' },
  { value: 'clay loam', label: 'Clay Loam', img: '/assets/clay loam.webp' },
  { value: 'silty', label: 'Silty Loam', img: '/assets/silt loam.webp' },
];

export const AuthOverlay: React.FC<AuthOverlayProps> = ({ visible, onAuthenticated }) => {
  const [tab, setTab] = useState<'login' | 'register'>('login');
  const [loginId, setLoginId] = useState('');
  const [loginPassword, setLoginPassword] = useState('');
  const [loginError, setLoginError] = useState('');
  const [loginLoading, setLoginLoading] = useState(false);

  const [regUsername, setRegUsername] = useState('');
  const [regEmail, setRegEmail] = useState('');
  const [regPassword, setRegPassword] = useState('');
  const [regCrop, setRegCrop] = useState('');
  const [regCropLabel, setRegCropLabel] = useState('Select crop 🌱');
  const [regPlantDate, setRegPlantDate] = useState('');
  const [regSoil, setRegSoil] = useState('');
  const [regSoilLabel, setRegSoilLabel] = useState('Select soil type');
  const [regError, setRegError] = useState('');
  const [regLoading, setRegLoading] = useState(false);

  const [showCropPicker, setShowCropPicker] = useState(false);
  const [showSoilPicker, setShowSoilPicker] = useState(false);

  if (!visible) return null;

  const handleLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoginError('');
    setLoginLoading(true);
    try {
      const res = await fetch('/api/auth/login', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ username_or_email: loginId.trim(), password: loginPassword }),
      });
      const data = await res.json();
      if (data.success && data.user) {
        onAuthenticated(data.user, data.token);
      } else {
        setLoginError(data.error || data.detail || 'Invalid username or password.');
      }
    } catch {
      setLoginError('Cannot reach server. Please try again.');
    } finally {
      setLoginLoading(false);
    }
  };

  const handleRegister = async (e: React.FormEvent) => {
    e.preventDefault();
    setRegError('');
    if (!regCrop || !regPlantDate || !regSoil) {
      setRegError('Please select a crop, planting date, and soil type.');
      return;
    }

    setRegLoading(true);
    try {
      const res = await fetch('/api/auth/register', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          username: regUsername.trim(),
          email: regEmail.trim(),
          password: regPassword,
          crop_name: regCrop,
          plant_date: regPlantDate,
          soil_type: regSoil,
        }),
      });
      const data = await res.json();
      if (data.success) {
        if (data.user) {
          onAuthenticated(data.user, data.token);
        } else {
          const loginRes = await fetch('/api/auth/login', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ username_or_email: regUsername.trim(), password: regPassword }),
          });
          const loginData = await loginRes.json();
          if (loginData.success && loginData.user) {
            onAuthenticated(loginData.user, loginData.token);
          } else {
            setTab('login');
          }
        }
      } else {
        setRegError(data.error || data.detail || 'Registration failed.');
      }
    } catch {
      setRegError('Cannot reach server. Please try again.');
    } finally {
      setRegLoading(false);
    }
  };

  return (
    <div id="auth-overlay" className="active">
      <div className="auth-card">
        <div className="auth-logo">
          <div className="auth-logo-icon">🌾</div>
          <div>
            <div className="auth-logo-text">
              Farm<span>EZ</span>
            </div>
            <div className="auth-logo-sub">Smart Agricultural Advisor</div>
          </div>
        </div>

        <div className="auth-tabs">
          <button
            type="button"
            className={`auth-tab ${tab === 'login' ? 'active' : ''}`}
            onClick={() => setTab('login')}
          >
            Sign In
          </button>
          <button
            type="button"
            className={`auth-tab ${tab === 'register' ? 'active' : ''}`}
            onClick={() => setTab('register')}
          >
            Create Account
          </button>
        </div>

        {tab === 'login' ? (
          <form className="auth-form" onSubmit={handleLogin}>
            <div className="field-group">
              <label className="field-label">Username or Email</label>
              <input
                className="field-input"
                type="text"
                placeholder="your@email.com"
                value={loginId}
                onChange={(e) => setLoginId(e.target.value)}
                required
              />
            </div>

            <div className="field-group">
              <label className="field-label">Password</label>
              <input
                className="field-input"
                type="password"
                placeholder="••••••••"
                value={loginPassword}
                onChange={(e) => setLoginPassword(e.target.value)}
                required
              />
            </div>

            {loginError && <div className="auth-error show">{loginError}</div>}

            <button className="auth-btn" type="submit" disabled={loginLoading}>
              {loginLoading ? 'Signing in…' : 'Sign In 🌾'}
            </button>
          </form>
        ) : (
          <form className="auth-form" onSubmit={handleRegister}>
            <div className="field-group">
              <label className="field-label">Username</label>
              <input
                className="field-input"
                type="text"
                placeholder="farmername"
                value={regUsername}
                onChange={(e) => setRegUsername(e.target.value)}
                required
              />
            </div>

            <div className="field-group">
              <label className="field-label">Email</label>
              <input
                className="field-input"
                type="email"
                placeholder="you@farm.com"
                value={regEmail}
                onChange={(e) => setRegEmail(e.target.value)}
                required
              />
            </div>

            <div className="field-group">
              <label className="field-label">Password</label>
              <input
                className="field-input"
                type="password"
                placeholder="min. 6 characters"
                value={regPassword}
                onChange={(e) => setRegPassword(e.target.value)}
                required
              />
            </div>

            <div className="field-group">
              <label className="field-label">Crop Name</label>
              <button
                type="button"
                className="crop-picker-btn"
                onClick={() => setShowCropPicker(true)}
              >
                <span>{regCropLabel}</span>
                <span>▾</span>
              </button>
            </div>

            <div className="field-group">
              <label className="field-label">Planting Date</label>
              <input
                className="field-input"
                type="date"
                value={regPlantDate}
                onChange={(e) => setRegPlantDate(e.target.value)}
                required
              />
            </div>

            <div className="field-group">
              <label className="field-label">Soil Type</label>
              <button
                type="button"
                className="crop-picker-btn"
                onClick={() => setShowSoilPicker(true)}
              >
                <span>{regSoilLabel}</span>
                <span>▾</span>
              </button>
            </div>

            {regError && <div className="auth-error show">{regError}</div>}

            <button className="auth-btn" type="submit" disabled={regLoading}>
              {regLoading ? 'Creating…' : 'Create Account 🌱'}
            </button>
          </form>
        )}
      </div>

      {/* Crop Picker Modal */}
      {showCropPicker && (
        <div
          className="crop-overlay show"
          onClick={(e) => {
            if (e.target === e.currentTarget) setShowCropPicker(false);
          }}
        >
          <div className="crop-picker-grid">
            {CROP_OPTIONS.map((crop) => (
              <button
                key={crop.value}
                type="button"
                className="crop-card"
                onClick={() => {
                  setRegCrop(crop.value);
                  setRegCropLabel(crop.label);
                  setShowCropPicker(false);
                }}
              >
                <img src={crop.img} alt={crop.display} className="picker-image" />
                <span>{crop.display}</span>
              </button>
            ))}
          </div>
        </div>
      )}

      {/* Soil Picker Modal */}
      {showSoilPicker && (
        <div
          className="crop-overlay show"
          onClick={(e) => {
            if (e.target === e.currentTarget) setShowSoilPicker(false);
          }}
        >
          <div className="crop-picker-grid">
            {SOIL_OPTIONS.map((soil) => (
              <button
                key={soil.label}
                type="button"
                className="crop-card"
                onClick={() => {
                  setRegSoil(soil.value);
                  setRegSoilLabel(soil.label);
                  setShowSoilPicker(false);
                }}
              >
                <img src={soil.img} alt={soil.label} className="picker-image" />
                <span>{soil.label}</span>
              </button>
            ))}
          </div>
        </div>
      )}
    </div>
  );
};
