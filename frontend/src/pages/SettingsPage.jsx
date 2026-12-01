import React, { useCallback, useEffect, useState } from 'react'
import { CheckCircle2, Save, ShieldCheck } from 'lucide-react'
import { extractApiError, neurorouteApi } from '../api/client'
import { useEvaluation } from '../context/EvaluationContext'
import { StatusBadge } from '../components/StatusBadge'

export default function SettingsPage() {
  const { health, refreshHealth } = useEvaluation()
  const [settingsData, setSettingsData] = useState(null)
  const [defaultPriority, setDefaultPriority] = useState('best_overall')
  const [scoringConfigs, setScoringConfigs] = useState([])
  const [modelToggles, setModelToggles] = useState({})
  const [saving, setSaving] = useState(false)
  const [message, setMessage] = useState(null)
  const [error, setError] = useState(null)

  const loadSettings = useCallback(async () => {
    setError(null)
    try {
      const res = await neurorouteApi.getSettings()
      setSettingsData(res)
      setDefaultPriority(res.default_priority)
      setScoringConfigs(res.scoring_configs || [])
      const toggles = {}
      ;(res.models || []).forEach((m) => {
        toggles[m.model_id] = m.is_enabled
      })
      setModelToggles(toggles)
    } catch (err) {
      setError(extractApiError(err))
    }
  }, [])

  useEffect(() => {
    loadSettings()
  }, [loadSettings])

  const handleWeightChange = (priorityName, field, value) => {
    setScoringConfigs((prev) =>
      prev.map((cfg) =>
        cfg.priority_name === priorityName ? { ...cfg, [field]: parseFloat(value) || 0 } : cfg
      )
    )
  }

  const allWeightsValid = scoringConfigs.every((cfg) => {
    const sum = cfg.weight_suitability + cfg.weight_latency + cfg.weight_cost
    return Math.abs(sum - 1.0) <= 0.001
  })

  const handleSave = async () => {
    setSaving(true)
    setError(null)
    setMessage(null)
    try {
      const payload = {
        default_priority: defaultPriority,
        scoring_weights: scoringConfigs.map((cfg) => ({
          priority_name: cfg.priority_name,
          weight_suitability: cfg.weight_suitability,
          weight_latency: cfg.weight_latency,
          weight_cost: cfg.weight_cost,
          complexity_adjustment_enabled: cfg.complexity_adjustment_enabled,
        })),
        model_toggles: Object.entries(modelToggles).map(([model_id, is_enabled]) => ({
          model_id,
          is_enabled,
        })),
      }
      const updated = await neurorouteApi.updateSettings(payload)
      setSettingsData(updated)
      await refreshHealth()
      setMessage('Settings saved to Supabase PostgreSQL.')
    } catch (err) {
      setError(extractApiError(err))
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
        <div>
          <div className="font-mono text-[11px] uppercase tracking-wider text-text-muted">
            Backend &amp; Mathematical Policy
          </div>
          <h1 className="text-2xl font-bold text-text-heading tracking-tight">
            Gemini &amp; Scoring Settings
          </h1>
        </div>
        <button
          type="button"
          onClick={handleSave}
          disabled={saving || !allWeightsValid || !settingsData}
          className="inline-flex items-center gap-2 px-4 py-2 rounded bg-primary hover:bg-primary-dark text-white text-xs font-semibold disabled:opacity-50"
        >
          <Save className="w-4 h-4" />
          <span>{saving ? 'Saving...' : 'Save Configuration'}</span>
        </button>
      </div>

      {message && (
        <div className="rounded border border-emerald-200 bg-emerald-50 px-4 py-2.5 flex items-center gap-2 text-xs text-emerald-800">
          <CheckCircle2 className="w-4 h-4" />
          <span>{message}</span>
        </div>
      )}

      {error && (
        <div className="rounded border border-rose-200 bg-rose-50 px-4 py-2.5 text-xs text-rose-800">
          {error}
        </div>
      )}

      {/* Environment & Secrets Safety Status */}
      <div className="rounded-lg bg-white border border-border-subtle p-4 space-y-3">
        <div className="flex items-center gap-2 text-sm font-semibold text-text-heading">
          <ShieldCheck className="w-4 h-4 text-state-verified" />
          <span>Backend Connections (Environment Variables Only)</span>
        </div>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-3 text-xs">
          <div className="p-3 rounded bg-canvas-bg border border-border-subtle flex items-center justify-between">
            <div>
              <div className="font-mono text-[10px] uppercase text-text-muted">Google Gemini API</div>
              <div className="font-semibold text-text-heading mt-0.5">
                {health?.gemini_analyzer_model || 'gemini-2.5-flash'}
              </div>
            </div>
            <StatusBadge tone={health?.gemini_configured ? 'verified' : 'risk'}>
              {health?.gemini_configured ? 'Key Loaded' : 'Key Missing'}
            </StatusBadge>
          </div>

          <div className="p-3 rounded bg-canvas-bg border border-border-subtle flex items-center justify-between">
            <div>
              <div className="font-mono text-[10px] uppercase text-text-muted">Supabase PostgreSQL</div>
              <div className="font-semibold text-text-heading mt-0.5">Primary Persistence</div>
            </div>
            <StatusBadge tone={health?.database_connected ? 'verified' : 'breach'}>
              {health?.database_connected ? 'Connected' : 'Disconnected'}
            </StatusBadge>
          </div>

          <div className="p-3 rounded bg-canvas-bg border border-border-subtle flex items-center justify-between">
            <div>
              <div className="font-mono text-[10px] uppercase text-text-muted">Demo Mode</div>
              <div className="font-semibold text-text-heading mt-0.5">Zero-Quota Exploration</div>
            </div>
            <StatusBadge tone={health?.demo_mode_enabled ? 'active' : 'neutral'}>
              {health?.demo_mode_enabled ? 'Enabled' : 'Disabled'}
            </StatusBadge>
          </div>
        </div>
        <p className="text-[11px] text-text-muted">
          Secrets (`GEMINI_API_KEY`, `DATABASE_URL`) are configured exclusively in the backend `.env` file and are never exposed to the browser.
        </p>
      </div>

      {/* Scoring Weight Profiles */}
      <div className="rounded-lg bg-white border border-border-subtle p-4 space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
          <div>
            <h2 className="text-sm font-semibold text-text-heading">
              Priority Scoring Weight Profiles
            </h2>
            <p className="text-xs text-text-muted">
              Each profile&apos;s weights (`Suitability + Latency + Cost`) must add up to `1.00`.
            </p>
          </div>
          <div className="flex items-center gap-2 text-xs">
            <span className="text-text-muted">Default Priority:</span>
            <select
              value={defaultPriority}
              onChange={(e) => setDefaultPriority(e.target.value)}
              className="rounded border border-border-strong bg-white px-2.5 py-1 text-xs font-medium"
            >
              {scoringConfigs.map((c) => (
                <option key={c.priority_name} value={c.priority_name}>
                  {c.priority_name}
                </option>
              ))}
            </select>
          </div>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {scoringConfigs.map((cfg) => {
            const sum = cfg.weight_suitability + cfg.weight_latency + cfg.weight_cost
            const ok = Math.abs(sum - 1.0) <= 0.001
            return (
              <div
                key={cfg.priority_name}
                className="p-3.5 rounded border border-border-subtle bg-canvas-bg space-y-2.5"
              >
                <div className="flex items-center justify-between">
                  <span className="font-mono text-xs font-bold uppercase text-text-heading">
                    {cfg.priority_name}
                  </span>
                  <span
                    className={`font-mono text-[11px] font-bold ${
                      ok ? 'text-state-verified' : 'text-state-breach'
                    }`}
                  >
                    Sum = {sum.toFixed(2)} {ok ? '✓' : '(Invalid)'}
                  </span>
                </div>
                <div className="grid grid-cols-3 gap-2 text-xs">
                  {[
                    { key: 'weight_suitability', label: 'Suitability' },
                    { key: 'weight_latency', label: 'Latency' },
                    { key: 'weight_cost', label: 'Cost' },
                  ].map(({ key, label }) => (
                    <div key={key}>
                      <label className="block text-[10px] font-mono text-text-muted mb-1">
                        {label}
                      </label>
                      <input
                        type="number"
                        step="0.05"
                        min="0"
                        max="1"
                        value={cfg[key]}
                        onChange={(e) => handleWeightChange(cfg.priority_name, key, e.target.value)}
                        className="w-full rounded border border-border-strong bg-white px-2 py-1 font-mono text-xs"
                      />
                    </div>
                  ))}
                </div>
              </div>
            )
          })}
        </div>
      </div>

      {/* Catalogue Model Toggles */}
      {settingsData?.models?.length > 0 && (
        <div className="rounded-lg bg-white border border-border-subtle p-4 space-y-3">
          <h2 className="text-sm font-semibold text-text-heading">
            Enabled Models in Gemini Evaluation Catalogue
          </h2>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2.5">
            {settingsData.models.map((m) => (
              <label
                key={m.model_id}
                className="flex items-center justify-between p-2.5 rounded border border-border-subtle bg-canvas-bg cursor-pointer text-xs"
              >
                <div>
                  <div className="font-semibold text-text-heading">{m.display_name}</div>
                  <div className="font-mono text-[10px] text-text-muted">{m.provider_name}</div>
                </div>
                <input
                  type="checkbox"
                  checked={Boolean(modelToggles[m.model_id])}
                  onChange={(e) =>
                    setModelToggles((prev) => ({ ...prev, [m.model_id]: e.target.checked }))
                  }
                  className="rounded border-border-strong text-primary"
                />
              </label>
            ))}
          </div>
        </div>
      )}
    </div>
  )
}
