/* Farm EZ React Frontend - Complete Implementation */

import React, { useState, useRef } from 'react'
import './App.css'
import { PermissionGate } from './components/PermissionGate'

// ===== Types =====
export type SensorInput = {
  crop: string
  stage: string
  soil_type: string
  N: number
  P: number
  K: number
  pH: number
  city?: string
  rainfall_24h?: number
  temp?: number
  wind_speed?: number
}

type AdvisoryOutput = {
  final_advisory: string | null
  sensor_context: SensorInput | null
  crop_requirement: any | null
  deficiency_summary: any | null
  fertilizer_recommendations: Array<{fertilizer: string; kg_per_ha: number; priority_nutrient: string; delay: boolean}> | null
  timing_advice: Array<{fertilizer: string; action: string; message: string; optimal_window: string | null}> | null
  human_review?: {status: string; reason: string}
}

type Message = {
  id: string
  role: 'user' | 'assistant' | 'system'
  content: string
  timestamp: number
  warning?: boolean
  critical?: boolean
}

// ===== Default sensor values =====
const DEFAULT_SENSOR: SensorInput = {
  crop: 'wheat',
  stage: 'vegetative',
  soil_type: 'loam',
  N: 50,
  P: 30,
  K: 40,
  pH: 6.5,
  city: '',
  rainfall_24h: 0,
  temp: 25,
  humidity: 60,
  wind_speed: 5
}

// ===== App Component =====
export default function App() {
  const [messages, setMessages] = useState<Message[]>([])
  const [inputValue, setInputValue] = useState('')
  const [isLoading, setIsLoading] = useState(false)
  const [currentAdvisory, setCurrentAdvisory] = useState<AdvisoryOutput | null>(null)
  const [showAdvisory, setShowAdvisory] = useState(false)
  const [sensorData, setSensorData] = useState<SensorInput>(DEFAULT_SENSOR)
  const [permissionsReady, setPermissionsReady] = useState(false)
  const [permissionData, setPermissionData] = useState<Partial<SensorInput>>({})
  const endpointRef = useRef<'/api/chat' | '/api/advisory' | null>(null)

  // Append message to state
  const addMessage = (msg: Omit<Message, 'id' | 'timestamp'>) => {
    setMessages(prev => [...prev, {
      id: crypto.randomUUID(),
      role: msg.role,
      content: msg.content,
      timestamp: Date.now(),
      ...(msg.warning ? { warning: true } : {}),
      ...(msg.critical ? { critical: true } : {})
    }])
  }

  // Clear chat and reset state
  const clearChat = () => {
    setMessages([])
    setCurrentAdvisory(null)
    setShowAdvisory(false)
    setSensorData(DEFAULT_SENSOR)
    endpointRef.current = null
  }

  // Handle chat message submission
  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!inputValue.trim() || isLoading) return

    addMessage({ role: 'user', content: inputValue.trim() })
    setInputValue('')
    setIsLoading(true)

    try {
      const response = await fetch(endpointRef.current || '/api/chat', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({
          message: inputValue.trim(),
          session_id: 'current-session',
          user_id: 'user-123',
          stream: true
        })
      }

      if (!response.ok) {
        const errData = await response.json()
        throw new Error(errData.detail || `HTTP ${response.status}`)
      }

      // Read streaming SSE response
      const reader = response.body?.getReader()
      if (!reader) {
        throw new Error('No response body reader available')
      }
      const decoder = new TextDecoder()
      const chunks: string[] = []

      while (true) {
        const { done, value } = await reader.read()
        if (done) break
        chunks.push(decoder.decode(value, { stream: true }))
      }

      const fullText = chunks.join('')
      // Parse SSE events to extract the final advisory
      let advisoryText = ''
      let parsedAdvisory: AdvisoryOutput | null = null

      // Extract the final advisory from the streamed response
      const lines = fullText.split('\n')
      for (const line of lines) {
        if (line.startsWith('data: ')) {
          const data = line.substring(6).trim()
          if (data === '[DONE]') break
          try {
            const event = JSON.parse(data)
            // Look for advisory data in the events
            if (event.node === 'advisory_agent' || event.state?.final_advisory) {
              advisoryText = event.state?.final_advisory || ''
            }
            if (event.state?.final_advisory) {
              parsedAdvisory = event.state
            }
          } catch (e) {
            // Not JSON, ignore
          }
        }
      }

      // If no advisory was found in stream, try to extract from last chunk
      if (!parsedAdvisory) {
        // Try to get advisory from the backend response
        try {
          // The /api/chat endpoint may return JSON; if stream failed, fall back
          const jsonResponse = await response.json()
          if (jsonResponse.response) {
            advisoryText = jsonResponse.response
            parsedAdvisory = {
              final_advisory: jsonResponse.response,
              sensor_context: jsonResponse.advisory_data?.sensor_context || null,
              crop_requirement: jsonResponse.advisory_data?.crop_requirement || null,
              deficiency_summary: jsonResponse.advisory_data?.deficiency_summary || null,
              fertilizer_recommendations: jsonResponse.advisory_data?.fertilizer_recommendations || [],
              timing_advice: jsonResponse.advisory_data?.timing_advice || []
            }
          }
        } catch (e) {
          // Keep what we have
        }
      }

      // Display assistant response
      addMessage({
        role: 'assistant',
        content: advisoryText || 'I received your request but could not generate a response.',
      })

      // If we have a full advisory, display it
      if (parsedAdvisory && parsedAdvisory.final_advisory) {
        setCurrentAdvisory(parsedAdvisory)
        setShowAdvisory(true)
      }

    } catch (error: any) {
      console.error('Chat error:', error)
      addMessage({
        role: 'system',
        content: `Error: ${error.message || 'Unknown error occurred'}`,
        critical: true
      })
    } finally {
      setIsLoading(false)
    }
  }

// Generate advisory from sensor data
  const generateAdvisory = async () => {
    setIsLoading(true)

    try {
      const response = await fetch('/api/advisory/quick', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({
          natural_language_query: `For ${sensorData.crop} at ${sensorData.stage} stage with soil pH ${sensorData.pH}, N=${sensorData.N} kg/ha, P=${sensorData.P} kg/ha, K=${sensorData.K} kg/ha, in ${sensorData.city || 'the area'}. Recommend fertilizer and timing.`
        })
      })

      if (!response.ok) {
        const errData = await response.json()
        throw new Error(errData.detail || `HTTP ${response.status}`)
      }

      const data = await response.json()

      // Display the advisory
      setCurrentAdvisory({
        final_advisory: data.advisory_text,
        sensor_context: data.sensor_context,
        crop_requirement: data.crop_requirement,
        deficiency_summary: data.deficiency_summary,
        fertilizer_recommendations: data.fertilizer_recommendations || [],
        timing_advice: data.timing_advice || []
      })
      setShowAdvisory(true)

    } catch (error: any) {
      console.error('Advisory generation error:', error)
      addMessage({
        role: 'system',
        content: `Error generating advisory: ${error.message || 'Unknown error'}`,
        critical: true
      })
    } finally {
      setIsLoading(false)
    }
  }

  // Handle sensor form submit
  const handleSensorSubmit = async (e: React.FormEvent) => {
    e.preventDefault()

    // Merge permission data (from GPS/Arduino) with form data
    const mergedData = { ...sensorData, ...permissionData }

    setIsLoading(true)

    try {
      const response = await fetch('/api/sensor/context', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({
          crop: mergedData.crop,
          stage: mergedData.stage,
          soil_type: mergedData.soil_type,
          N: mergedData.N,
          P: mergedData.P,
          K: mergedData.K,
          pH: mergedData.pH,
          city: mergedData.city,
          rainfall_24h: mergedData.rainfall_24h,
          temp: mergedData.temp,
          humidity: mergedData.humidity,
          wind_speed: mergedData.wind_speed
        })
      })

      if (!response.ok) {
        const errData = await response.json()
        throw new Error(errData.detail || `HTTP ${response.status}`)
      }

      const data = await response.json()
      setSensorData(data.sensor_context || DEFAULT_SENSOR)
      addMessage({
        role: 'system',
        content: `Sensor context built: ${data.sensor_context?.crop} at ${data.sensor_context?.stage} stage, soil ${data.sensor_context?.soil_type}, N:${data.sensor_context?.N}, P:${data.sensor_context?.P}, K:${data.sensor_context?.K}, pH:${data.sensor_context?.pH}`,
      })

      // Now generate advisory
      await generateAdvisory()

    } catch (error: any) {
      console.error('Sensor context error:', error)
      addMessage({
        role: 'system',
        content: `Error building sensor context: ${error.message || 'Unknown error'}`,
        critical: true
      })
    } finally {
      setIsLoading(false)
    }
  }

  // Handle permission data from PermissionGate
  const handlePermissionDataReady = (data: Partial<SensorInput>) => {
    setPermissionData(prev => ({ ...prev, ...data }))
    setPermissionsReady(true)
  }

  // Format kg/ha display
  const formatKgHa = (val: number | null | undefined) => {
    if (val === null || val === undefined) return 'N/A'
    return `${val.toFixed(2)} kg/ha`
  }

  // Format deficiency level
  const formatDeficiencyLevel = (level: string | undefined) => {
    const levels: Record<string, string> = {
      'high': 'High ⚠️',
      'medium': 'Medium ℹ️',
      'low': 'Low ✓',
      'none': 'Sufficient ✓',
      'unknown': 'Unknown ?'
    }
    return levels[level || 'unknown'] || 'Unknown ?'
  }

  // Render warning banner if needed
  const renderWarningBanner = (advisory: AdvisoryOutput | null): React.ReactElement | null => {
    if (!advisory) return null

    const advisoryLower = (advisory.final_advisory || '').toLowerCase()
    const hasHighQuantity = advisory.fertilizer_recommendations?.some(r => r.kg_per_ha > 500) || false
    const majorityDelay = (advisory.timing_advice || []).filter(t => t.action === 'delay').length > (advisory.timing_advice || []).length / 2

    if (advisoryLower.includes('warning') || advisoryLower.includes('critical') || hasHighQuantity || majorityDelay) {
      return (
        <div className="message warning" style={{ margin: '20px 0', padding: '15px', background: '#fff3cd', color: '#856404', borderLeft: '4px solid #e67e22' }}>
          <strong>⚠️ Review Required:</strong> This advisory contains factors that require human review.
          <br />High quantity recommendations (&gt;500 kg/ha), majority delay advice, or warning/critical flags are present.
        </div>
      )
    }
    return null
  }

  return (
    <div>
      <header className="header">
        <div className="nav">
          <a href="/" className="logo">Farm EZ</a>
          <div className="nav-links">
            <a href="#">Home</a>
            <a href="#">Advisories</a>
            <a href="#">Settings</a>
          </div>
        </div>
      </header>

      <main>
        {/* Chat Interface */}
        <div className="chat-container" id="chatContainer">
          <div className="chat-header">Farm EZ Advisory</div>
          <div className="chat-messages" ref={el => el?.scrollIntoView({ behavior: 'smooth', block: 'end' })}>
            {messages.map(msg => (
              <div key={msg.id} className={`message ${msg.role}`}>
                {msg.content}
                {msg.timestamp && <div style={{ fontSize: '0.7rem', color: '#666', marginTop: '4px' }}>{new Date(msg.timestamp).toLocaleTimeString()}</div>}
              </div>
            ))}
            {isLoading && <div className="message system" style={{ alignSelf: 'center' }}>Generating advisory...</div>}
          </div>

          {/* Chat Input Form */}
          <form onSubmit={handleSubmit} className="chat-input-form" style={{ display: 'flex', gap: '10px', padding: '10px', borderTop: '1px solid #eee' }}>
            <input
              type="text"
              value={inputValue}
              onChange={e => setInputValue(e.target.value)}
              placeholder="Ask about fertilizer, timing, or crop conditions..."
              style={{ flex: 1, padding: '10px', border: '1px solid #ddd', borderRadius: 4, fontSize: '1rem' }}
              disabled={isLoading}
            />
            <button
              type="submit"
              disabled={isLoading || !inputValue.trim()}
              style={{ padding: '10px 20px', background: '#3b82f6', color: 'white', border: 'none', borderRadius: 4, cursor: isLoading ? 'not-allowed' : 'pointer', opacity: isLoading ? 0.6 : 1 }}
            >
              {isLoading ? 'Sending...' : 'Send'}
            </button>
          </form>
        </div>

        {/* Permission Gate - requests location & serial access before showing sensor form */}
        {!permissionsReady && (
          <PermissionGate
            onSensorDataReady={handlePermissionDataReady}
            initialSensorData={sensorData}
          />
        )}

        {/* Sensor Input Form */}
        {permissionsReady && (
          <div className="sensor-form" style={{ marginBottom: '20px' }}>
            <h3>🌱 Crop Nutrient Advisory</h3>
            <form onSubmit={handleSensorSubmit} className="sensor-form">
            <div className="form-row">
              <label>Crop Type</label>
              <select
                value={sensorData.crop || ''}
                onChange={e => setSensorData(prev => ({...prev, crop: e.target.value}))}
                required
              >
                <option value="">Select crop</option>
                <option value="wheat">Wheat</option>
                <option value="rice">Rice</option>
                <option value="maize">Maize</option>
                <option value="cotton">Cotton</option>
                <option value="sugarcane">Sugarcane</option>
                <option value="groundnut">Groundnut</option>
              </select>
            </div>

            <div className="form-row">
              <label>Growth Stage</label>
              <select
                value={sensorData.stage || ''}
                onChange={e => setSensorData(prev => ({...prev, stage: e.target.value}))}
                required
              >
                <option value="">Select stage</option>
                <option value="vegetative">Vegetative</option>
                <option value="flowering">Flowering</option>
                <option value="fruit_set">Fruit Set</option>
                <option value="maturity">Maturity</option>
                <option value="harvest">Harvest</option>
              </select>
            </div>

            <div className="form-row">
              <label>Soil Type</label>
              <select
                value={sensorData.soil_type || ''}
                onChange={e => setSensorData(prev => ({...prev, soil_type: e.target.value}))}
                required
              >
                <option value="">Select soil type</option>
                <option value="sandy">Sandy</option>
                <option value="loam">Loam</option>
                <option value="clay">Clay</option>
                <option value="silty">Silty</option>
                <option value="clay loam">Clay Loam</option>
              </select>
            </div>

            <div className="form-row">
              <label>Soil NPK (kg/ha)</label>
              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr 1fr', gap: '10px' }}>
                <input
                  type="number"
                  value={sensorData.N ?? ''}
                  onChange={e => setSensorData(prev => ({...prev, N: Number(e.target.value) || 0}))}
                  placeholder="N"
                  min="0"
                  step="1"
                />
                <input
                  type="number"
                  value={sensorData.P ?? ''}
                  onChange={e => setSensorData(prev => ({...prev, P: Number(e.target.value) || 0}))}
                  placeholder="P"
                  min="0"
                  step="1"
                />
                <input
                  type="number"
                  value={sensorData.K ?? ''}
                  onChange={e => setSensorData(prev => ({...prev, K: Number(e.target.value) || 0))}
                  placeholder="K"
                  min="0"
                  step="1"
                />
              </div>
            </div>

            <div className="form-row">
              <label>Soil pH</label>
              <input
                type="number"
                value={sensorData.pH ?? ''}
                onChange={e => setSensorData(prev => ({...prev, pH: Number(e.target.value) || 6.5}))}
                placeholder="e.g., 6.5"
                min="0"
                step="0.1"
              />
            </div>

            <div className="form-row">
              <label>Location (City)</label>
              <input
                type="text"
                value={sensorData.city || ''}
                onChange={e => setSensorData(prev => ({...prev, city: e.target.value}))}
                placeholder="e.g., Delhi, Mumbai, Chennai"
              />
              <small>Optional - used for weather-based timing advice</small>
            </div>

            <div className="form-row">
              <label>Recent Rainfall (24h, mm)</label>
              <input
                type="number"
                value={sensorData.rainfall_24h ?? ''}
                onChange={e => setSensorData(prev => ({...prev, rainfall_24h: Number(e.target.value) || 0))}
                placeholder="e.g., 10.5"
                min="0"
                step="0.1"
              />
              <small>Optional - affects timing recommendations</small>
            </div>

            <div className="form-row">
              <label>Temperature (°C)</label>
              <input
                type="number"
                value={sensorData.temp ?? ''}
                onChange={e => setSensorData(prev => ({...prev, temp: Number(e.target.value) || 25))}
                placeholder="e.g., 28"
                min="-10"
                step="0.5"
              />
              <small>Optional</small>
            </div>

            <div className="form-row">
              <label>Humidity (%)</label>
              <input
                type="number"
                value={sensorData.humidity ?? ''}
                onChange={e => setSensorData(prev => ({...prev, humidity: Number(e.target.value) || 60))}
                placeholder="e.g., 65"
                min="0"
                max="100"
                step="1"
              />
              <small>Optional</small>
            </div>

            <div className="form-row">
              <label>Wind Speed (km/h)</label>
              <input
                type="number"
                value={sensorData.wind_speed ?? ''}
                onChange={e => setSensorData(prev => ({...prev, wind_speed: Number(e.target.value) || 5))}
                placeholder="e.g., 8"
                min="0"
                step="0.5"
              />
              <small>Optional</small>
            </div>

            <button type="submit" className="submit-btn" disabled={isLoading}>
              {isLoading ? 'Generating...' : 'Generate Advisory'}
            </button>
          </form>
        </div>
        )}

        {/* Advisory Display */}
        {currentAdvisory && showAdvisory && (
          <div className="advisory-card visible">
            <div className="advisory-title">
              <span className="nutrient-badge">Farm EZ Advisory</span>
              <span>for {currentAdvisory.sensor_context?.crop}</span>
            </div>

            <div className="advisory-text" id="advisoryText">
              {currentAdvisory.final_advisory || 'Generating advisory...'}
            </div>

            <div className="advisory-meta">
              <span>Crop: {currentAdvisory.sensor_context?.crop || 'N/A'} |
              Stage: {currentAdvisory.sensor_context?.stage || 'N/A'} |
              Soil: {currentAdvisory.sensor_context?.soil_type || 'N/A'} |
              pH: {currentAdvisory.sensor_context?.pH || 'N/A'}</span>
            </div>

            {/* Warning Banner */}
            {renderWarningBanner(currentAdvisory)}

            {/* Nutrient Deficiency Summary */}
            {currentAdvisory.deficiency_summary && (
              <div style={{ margin: '20px 0', padding: '15px', background: '#f8f9fa', borderRadius: 8, border: '1px solid #dee2e6' }}>
                <div style={{ fontWeight: 500, marginBottom: '10px' }}>Nutrient Deficiency Analysis</div>
                <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(150px, 1fr))', gap: '10px' }}>
                  <div>
                    <div style={{ fontSize: '0.8rem', color: '#666' }}>Nitrogen (N)</div>
                    <div>
                      <span className="nutrient-badge">{formatDeficiencyLevel(currentAdvisory.deficiency_summary.N?.level)}</span>
                      <span className="kg-badge">{formatKgHa(currentAdvisory.deficiency_summary.N?.deficiency_kg_per_ha)}</span>
                    </div>
                  </div>
                  <div>
                    <div style={{ fontSize: '0.8rem', color: '#666' }}>Phosphorus (P)</div>
                    <div>
                      <span className="nutrient-badge">{formatDeficiencyLevel(currentAdvisory.deficiency_summary.P?.level)}</span>
                      <span className="kg-badge">{formatKgHa(currentAdvisory.deficiency_summary.P?.deficiency_kg_per_ha)}</span>
                    </div>
                  </div>
                  <div>
                    <div style={{ fontSize: '0.8rem', color: '#666' }}>Potassium (K)</div>
                    <div>
                      <span className="nutrient-badge">{formatDeficiencyLevel(currentAdvisory.deficiency_summary.K?.level)}</span>
                      <span className="kg-badge">{formatKgHa(currentAdvisory.deficiency_summary.K?.deficiency_kg_per_ha)}</span>
                    </div>
                  </div>
                </div>
              </div>
            )}

            {/* Fertilizer Recommendations */}
            {currentAdvisory.fertilizer_recommendations && currentAdvisory.fertilizer_recommendations.length > 0 && (
              <div style={{ margin: '20px 0', padding: '15px', background: '#f8f9fa', borderRadius: 8, border: '1px solid #dee2e6' }}>
                <div style={{ fontWeight: 500, marginBottom: '10px' }}>Fertilizer Recommendations</div>
                <ul style={{ listStyle: 'none', padding: 0, margin: 0 }}>
                  {currentAdvisory.fertilizer_recommendations.map((rec, i) => (
                    <li key={i} style={{ padding: '8px 12px', margin: '4px 0', background: '#fff', borderRadius: 6, border: '1px solid #e9ecef' }}>
                      <span style={{ fontWeight: 500 }}>{rec.fertilizer}</span>
                      <span style={{ float: 'right', color: '#3b82f6', fontWeight: 'bold' }}>{formatKgHa(rec.kg_per_ha)}</span>
                      {rec.delay && <span style={{ color: '#e67e22', marginLeft: '10px' }}>⚠️ Delay</span>}
                    </li>
                  ))}
                </ul>
              </div>
            )}

            {/* Timing Advice */}
            {currentAdvisory.timing_advice && currentAdvisory.timing_advice.length > 0 && (
              <div style={{ margin: '20px 0', padding: '15px', background: '#f8f9fa', borderRadius: 8, border: '1px solid #dee2e6' }}>
                <div style={{ fontWeight: 500, marginBottom: '10px' }}>Application Timing</div>
                <ul style={{ listStyle: 'none', padding: 0, margin: 0 }}>
                  {currentAdvisory.timing_advice.map((adv, i) => (
                    <li key={i} style={{ padding: '8px 12px', margin: '4px 0', background: '#fff', borderRadius: 6, border: '1px solid #e9ecef' }}>
                      <strong>{adv.fertilizer}:</strong> {adv.action}
                      {adv.optimal_window && <span style={{ color: '#3b82f6', fontSize: '0.8rem' }}>— optimal window: {adv.optimal_window}</span>}
                      <p style={{ fontSize: '0.75rem', color: '#666', margin: '4px 0 0' }}>{adv.message}</p>
                    </li>
                  ))}
                </ul>
              </div>
            )}

            {/* Human Review Notice */}
            {currentAdvisory.human_review && (
              <div style={{ margin: '20px 0', padding: '12px', background: '#f8d7da', borderRadius: 6, border: '1px solid #f5c6cb' }}>
                <div style={{ fontWeight: 500, fontSize: '0.85rem' }}><strong>Human Review Required</strong></div>
                <div style={{ fontSize: '0.75rem', color: '#721c24', margin: '4px 0' }}>{currentAdvisory.human_review.reason}</div>
                <small style={{ color: '#721c24' }}>This advisory has been flagged for human review due to high quantities, warning/critical flags, or majority delay recommendations.</small>
              </div>
            )}

            {/* Action buttons */}
            <div style={{ marginTop: '20px', paddingTop: '15px', borderTop: '1px solid #e9ecef' }}>
              <button
                onClick={clearChat}
                style={{
                  width: '100%', padding: '10px', background: '#e74c3c', color: 'white',
                  border: 'none', borderRadius: 6, fontWeight: 500, cursor: 'pointer', marginTop: '10px'
                }}
              >
                Start New Advisory
              </button>
            </div>
          </div>
        )}

        {/* No advisory yet message */}
        {!currentAdvisory && (
          <div style={{ padding: '40px', textAlign: 'center', color: '#666' }}>
            <h3>Welcome to Farm EZ</h3>
            <p>Provide crop, soil, and growth stage information to receive personalized fertilizer recommendations and timing advice.</p>
            <p>Our multi-agent system will analyze your inputs and generate a comprehensive advisory.</p>
          </div>
        )}
      </main>
    </div>
  )
}