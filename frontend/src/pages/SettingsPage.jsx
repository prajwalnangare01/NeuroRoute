import React, { useCallback, useEffect, useRef, useState } from 'react'
import { Coins, KeyRound, Loader2, Pencil, Save, Settings as SettingsIcon, ShieldAlert, Trash2, X, Zap } from 'lucide-react'
import { extractApiError, neurorouteApi } from '../api/client'
import { Button } from '../components/Button'
import { ConfirmDialog } from '../components/ConfirmDialog'
import { StatusBadge } from '../components/StatusBadge'
import { useToast } from '../context/ToastContext'
import { fetchSettingsCached, getCachedSettings, setCachedSettings } from '../utils/settingsCache'

const BUDGET_PRESETS = [
  { id: 'auto', label: 'Auto ($0.020)', value: 0.02 },
  { id: 'low', label: 'Ultra-Low ($0.0005)', value: 0.0005 },
  { id: 'economy', label: 'Economy ($0.002)', value: 0.002 },
  { id: 'balanced', label: 'Balanced ($0.010)', value: 0.01 },
  { id: 'extended', label: 'Extended ($0.050)', value: 0.05 },
]

export function SettingsPage({ onSettingsUpdated }) {
  const initialCached = getCachedSettings()
  const [data, setData] = useState(initialCached)
  const [loading, setLoading] = useState(!initialCached)
  const [isEditingPolicy, setIsEditingPolicy] = useState(false)
  const [savingPolicy, setSavingPolicy] = useState(false)
  const [savingControls, setSavingControls] = useState(false)
  const [confirmClearOpen, setConfirmClearOpen] = useState(false)
  const [clearingCache, setClearingCache] = useState(false)
  const [customBudgetOpen, setCustomBudgetOpen] = useState(() => {
    if (!initialCached?.execution_controls) return false
    const loadedBudget = Number(initialCached.execution_controls.max_budget_per_query_usd ?? 0.02)
    return !BUDGET_PRESETS.some((p) => Math.abs(p.value - loadedBudget) < 1e-6)
  })
  const [controlsForm, setControlsForm] = useState(() => ({
    max_budget_per_query_usd: Number(initialCached?.execution_controls?.max_budget_per_query_usd ?? 0.02),
    approval_mode: initialCached?.execution_controls?.approval_mode || 'auto',
  }))
  const [policyForm, setPolicyForm] = useState(() => {
    const active = (initialCached?.policies || []).find((p) => p.is_default) || initialCached?.policies?.[0]
    return active
      ? {
          priority_name: active.priority_name,
          weight_capability: active.weight_capability,
          weight_latency: active.weight_latency,
          weight_cost: active.weight_cost,
          confidence_threshold: active.confidence_threshold,
        }
      : {
          priority_name: 'balanced',
          weight_capability: 0.4,
          weight_latency: 0.3,
          weight_cost: 0.3,
          confidence_threshold: 0.75,
        }
  })
  const isEditingPolicyRef = useRef(false)
  isEditingPolicyRef.current = isEditingPolicy
  const toast = useToast()

  const applySettingsData = useCallback((res) => {
    if (!res) return
    setData(res)
    if (res.execution_controls) {
      const loadedBudget = Number(res.execution_controls.max_budget_per_query_usd ?? 0.02)
      const isPreset = BUDGET_PRESETS.some((p) => Math.abs(p.value - loadedBudget) < 1e-6)
      setControlsForm({
        max_budget_per_query_usd: loadedBudget,
        approval_mode: res.execution_controls.approval_mode || 'auto',
      })
      setCustomBudgetOpen(!isPreset)
    }
    if (!isEditingPolicyRef.current) {
      const active = (res.policies || []).find((p) => p.is_default) || res.policies?.[0]
      if (active) {
        setPolicyForm({
          priority_name: active.priority_name,
          weight_capability: active.weight_capability,
          weight_latency: active.weight_latency,
          weight_cost: active.weight_cost,
          confidence_threshold: active.confidence_threshold,
        })
      }
    }
  }, [])

  const loadSettings = useCallback(
    async ({ silent = false } = {}) => {
      if (!silent) setLoading(true)
      try {
        const res = await fetchSettingsCached()
        applySettingsData(res)
      } catch (err) {
        if (!silent) toast.error('Could not load settings', extractApiError(err))
      } finally {
        if (!silent) setLoading(false)
      }
    },
    [applySettingsData, toast]
  )

  useEffect(() => {
    loadSettings({ silent: Boolean(getCachedSettings()) })
  }, [loadSettings])

  const handleToggleModel = async (modelId, currentEnabled) => {
    try {
      await neurorouteApi.toggleModel(modelId, !currentEnabled)
      setData((prev) => {
        const next = {
          ...prev,
          models: prev.models.map((m) => (m.model_id === modelId ? { ...m, is_enabled: !currentEnabled } : m)),
        }
        setCachedSettings(next)
        return next
      })
      toast.success('Model updated', `${modelId} is now ${!currentEnabled ? 'enabled' : 'disabled'}`)
    } catch (err) {
      toast.error('Failed to update model', extractApiError(err))
    }
  }

  const handleSelectPreset = (presetName) => {
    const found = (data?.policies || []).find((p) => p.priority_name === presetName)
    if (found) {
      setPolicyForm({
        priority_name: found.priority_name,
        weight_capability: found.weight_capability,
        weight_latency: found.weight_latency,
        weight_cost: found.weight_cost,
        confidence_threshold: found.confidence_threshold,
      })
    }
  }

  const handleCancelEditPolicy = () => {
    const active = (data?.policies || []).find((p) => p.is_default) || data?.policies?.[0]
    if (active) {
      setPolicyForm({
        priority_name: active.priority_name,
        weight_capability: active.weight_capability,
        weight_latency: active.weight_latency,
        weight_cost: active.weight_cost,
        confidence_threshold: active.confidence_threshold,
      })
    }
    setIsEditingPolicy(false)
  }

  const handleSavePolicy = async (e) => {
    e.preventDefault()
    if (!isEditingPolicy) return
    setSavingPolicy(true)
    try {
      const res = await neurorouteApi.updatePolicy({
        ...policyForm,
        max_budget_per_query_usd: Number(controlsForm.max_budget_per_query_usd),
        approval_mode: controlsForm.approval_mode,
      })
      toast.success('Routing policy saved', `Default priority: ${res.policy.priority_name}`)
      isEditingPolicyRef.current = false
      setIsEditingPolicy(false)
      await loadSettings({ silent: true })
      if (onSettingsUpdated) onSettingsUpdated()
    } catch (err) {
      toast.error('Failed to save policy', extractApiError(err))
    } finally {
      setSavingPolicy(false)
    }
  }

  const persistControls = async (nextControls, { closeCustom = false, kind = 'budget' } = {}) => {
    setControlsForm(nextControls)
    setSavingControls(true)
    try {
      const res = await neurorouteApi.updateExecutionControls({
        max_budget_per_query_usd: Number(nextControls.max_budget_per_query_usd),
        approval_mode: nextControls.approval_mode,
      })
      const ctrl = res.execution_controls
      setControlsForm({
        max_budget_per_query_usd: Number(ctrl.max_budget_per_query_usd),
        approval_mode: ctrl.approval_mode,
      })
      setData((prev) => {
        if (!prev) return prev
        const next = { ...prev, execution_controls: ctrl }
        setCachedSettings(next)
        return next
      })
      if (closeCustom) {
        const isPreset = BUDGET_PRESETS.some((p) => Math.abs(p.value - Number(ctrl.max_budget_per_query_usd)) < 1e-6)
        setCustomBudgetOpen(!isPreset)
      }
      if (kind === 'permission') {
        toast.success(
          'Permission mode updated',
          ctrl.approval_mode === 'ask_expensive' ? 'Ask If Over Budget' : 'Auto'
        )
      } else {
        toast.success('Budget updated', `Cap set to $${ctrl.max_budget_per_query_usd.toFixed(4)} per query`)
      }
      if (onSettingsUpdated) onSettingsUpdated()
    } catch (err) {
      toast.error(
        kind === 'permission' ? 'Failed to update permission mode' : 'Failed to update budget',
        extractApiError(err)
      )
    } finally {
      setSavingControls(false)
    }
  }

  const handleClearCache = async () => {
    setClearingCache(true)
    try {
      const res = await neurorouteApi.clearCache()
      setConfirmClearOpen(false)
      toast.success('Prompt cache cleared', `Removed ${res.cleared} cached entry(s).`)
      await loadSettings({ silent: true })
    } catch (err) {
      toast.error('Failed to clear cache', extractApiError(err))
    } finally {
      setClearingCache(false)
    }
  }

  if (loading) {
    return (
      <div className="flex items-center gap-2 p-10 text-xs text-text-muted">
        <Loader2 className="h-4 w-4 animate-spin text-primary" />
        Loading provider status and mathematical policy...
      </div>
    )
  }

  const providers = data?.connected_providers || {}

  return (
    <div className="h-full overflow-y-auto px-4 py-5 sm:px-6 sm:py-8">
      <div className="mx-auto max-w-5xl space-y-6 sm:space-y-8">
        <div className="border-b border-border-default pb-4 sm:pb-5">
          <div className="flex items-center gap-2">
            <SettingsIcon className="h-5 w-5 text-primary flex-shrink-0" />
            <h1 className="text-lg sm:text-xl font-semibold text-text-heading">Settings, Providers & Routing Policy</h1>
          </div>
          <p className="mt-1 text-xs sm:text-sm text-text-muted">
            API keys remain strictly server-side in <code className="font-mono text-xs">backend/.env</code> and are never exposed to the browser.
          </p>
        </div>

        {/* Provider Readiness */}
        <section className="space-y-3">
          <h2 className="text-xs font-mono uppercase tracking-wider text-text-muted flex items-center gap-1.5">
            <KeyRound className="h-3.5 w-3.5 text-primary" />
            Connected Model Providers (Database: {data?.database_backend})
          </h2>
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
            {[
              { key: 'google', name: 'Google Gemini', env: 'GEMINI_API_KEY', note: 'Multimodal Vision/Audio + Small/Strong tiers' },
              { key: 'groq', name: 'Groq Cloud', env: 'GROQ_API_KEY', note: 'Ultra-low latency Llama 3.1 8B & 3.3 70B' },
              { key: 'openai', name: 'OpenAI (Optional)', env: 'OPENAI_API_KEY', note: 'GPT-4o Mini verifier / medium tier' },
            ].map((item) => {
              const ok = Boolean(providers[item.key])
              return (
                <div key={item.key} className="rounded-xl border border-border-default bg-white p-4 shadow-sm">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-semibold text-sm text-text-heading">{item.name}</span>
                    <StatusBadge tone={ok ? 'verified' : 'risk'}>{ok ? 'Connected' : 'Missing Key'}</StatusBadge>
                  </div>
                  <p className="mt-1.5 text-xs text-text-muted">{item.note}</p>
                  <div className="mt-2 font-mono text-[11px] text-text-body bg-surface-subtle rounded px-2 py-1 border border-border-default">
                    {item.env}
                  </div>
                </div>
              )
            })}
          </div>
        </section>

        {/* Prompt Cache Fast Path Stats */}
        <section className="rounded-xl border border-border-default bg-white p-4 sm:p-5 shadow-sm flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div className="space-y-1">
            <div className="flex items-center gap-2">
              <Zap className="h-4 w-4 text-teal-600" />
              <h2 className="text-sm font-semibold text-text-heading">
                Exact / Semantic Prompt Cache Fast Path
              </h2>
              <StatusBadge tone="verified" showPip={false}>
                &lt; 15 ms · $0.00
              </StatusBadge>
            </div>
            <p className="text-xs text-text-muted">
              High-confidence answers are cached in PostgreSQL/SQLite so repeat or near-identical prompts short-circuit before calling any LLM.{' '}
              <span className="font-mono text-text-heading font-medium">
                {data?.cache_stats?.entry_count ?? 0} cached
              </span>{' '}
              •{' '}
              <span className="font-mono text-text-heading font-medium">
                {data?.cache_stats?.total_hits ?? 0} hits
              </span>
            </p>
          </div>
          <Button
            variant="secondary"
            size="sm"
            onClick={() => setConfirmClearOpen(true)}
            loading={clearingCache}
            disabled={(data?.cache_stats?.entry_count ?? 0) === 0}
            className="w-full sm:w-auto flex-shrink-0"
          >
            <Trash2 className="h-3.5 w-3.5 text-state-breach" />
            Clear Cache
          </Button>
        </section>

        {/* Section 1: Budget per Query (Standalone Section) */}
        <section className="rounded-xl border border-border-default bg-white p-4 sm:p-5 shadow-sm flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div className="space-y-1 max-w-xl">
            <div className="flex flex-wrap items-center gap-2">
              <Coins className="h-4 w-4 text-primary" />
              <h2 className="text-sm font-semibold text-text-heading">Budget per Query</h2>
              <StatusBadge tone="active" showPip={false}>
                Cap: ${Number(controlsForm.max_budget_per_query_usd || 0.02).toFixed(4)}
              </StatusBadge>
            </div>
            <p className="text-xs text-text-muted">
              Defaults to Auto ($0.020 cap). Queries whose suggested model fits inside your budget run automatically; lower budgets restrict or pause higher-cost models.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2 flex-shrink-0">
            <select
              aria-label="Budget per Query preset"
              disabled={savingControls}
              value={
                customBudgetOpen
                  ? 'custom'
                  : BUDGET_PRESETS.find(
                      (p) => Math.abs(p.value - Number(controlsForm.max_budget_per_query_usd)) < 1e-6
                    )?.id || 'custom'
              }
              onChange={(e) => {
                const val = e.target.value
                if (val === 'custom') {
                  setCustomBudgetOpen(true)
                  return
                }
                const preset = BUDGET_PRESETS.find((p) => p.id === val)
                if (preset) {
                  setCustomBudgetOpen(false)
                  persistControls(
                    { ...controlsForm, max_budget_per_query_usd: preset.value },
                    { closeCustom: true, kind: 'budget' }
                  )
                }
              }}
              className="rounded-lg border border-border-default bg-white px-3 py-1.5 text-xs font-medium text-text-heading shadow-sm focus:border-primary focus:outline-none"
            >
              {BUDGET_PRESETS.map((preset) => (
                <option key={preset.id} value={preset.id}>
                  {preset.label}
                </option>
              ))}
              <option value="custom">Custom USD...</option>
            </select>

            {customBudgetOpen && (
              <form
                onSubmit={(e) => {
                  e.preventDefault()
                  persistControls(controlsForm, { closeCustom: true, kind: 'budget' })
                }}
                className="flex items-center gap-1.5"
              >
                <input
                  type="number"
                  step="0.0001"
                  min="0.0001"
                  max="1"
                  value={controlsForm.max_budget_per_query_usd}
                  onChange={(e) =>
                    setControlsForm((prev) => ({ ...prev, max_budget_per_query_usd: Number(e.target.value) }))
                  }
                  aria-label="Custom budget USD"
                  className="w-24 rounded-lg border border-border-default px-2.5 py-1.5 font-mono text-xs text-text-heading"
                />
                <Button type="submit" size="sm" loading={savingControls}>
                  Apply
                </Button>
              </form>
            )}
          </div>
        </section>

        {/* Section 2: Permission Mode (Standalone Section) */}
        <section className="rounded-xl border border-border-default bg-white p-4 sm:p-5 shadow-sm flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div className="space-y-1 max-w-xl">
            <div className="flex flex-wrap items-center gap-2">
              <ShieldAlert className="h-4 w-4 text-primary" />
              <h2 className="text-sm font-semibold text-text-heading">Permission Mode</h2>
              <StatusBadge tone={controlsForm.approval_mode === 'ask_expensive' ? 'risk' : 'verified'}>
                {controlsForm.approval_mode === 'ask_expensive' ? 'Ask If Over Budget' : 'Auto'}
              </StatusBadge>
            </div>
            <p className="text-xs text-text-muted">
              {controlsForm.approval_mode === 'ask_expensive'
                ? 'Runs automatically whenever your budget covers the suggested model; asks permission above the Chat box only when a task needs a higher model costing more than your budget.'
                : 'Always runs automatically within your budget cap without pausing for confirmation.'}
            </p>
          </div>

          <div
            role="radiogroup"
            aria-label="Execution Permission Mode"
            className="inline-flex self-start sm:self-auto rounded-lg border border-border-default bg-surface-subtle p-1 flex-shrink-0"
          >
            <button
              type="button"
              role="radio"
              aria-checked={controlsForm.approval_mode === 'auto'}
              disabled={savingControls}
              onClick={() => {
                if (controlsForm.approval_mode !== 'auto') {
                  persistControls({ ...controlsForm, approval_mode: 'auto' }, { kind: 'permission' })
                }
              }}
              className={`rounded-md px-3 py-1.5 text-xs font-medium transition-all ${
                controlsForm.approval_mode === 'auto'
                  ? 'bg-white text-emerald-700 border border-emerald-200 shadow-sm'
                  : 'text-text-muted hover:text-text-heading border border-transparent'
              }`}
            >
              Auto
            </button>
            <button
              type="button"
              role="radio"
              aria-checked={controlsForm.approval_mode === 'ask_expensive'}
              disabled={savingControls}
              onClick={() => {
                if (controlsForm.approval_mode !== 'ask_expensive') {
                  persistControls({ ...controlsForm, approval_mode: 'ask_expensive' }, { kind: 'permission' })
                }
              }}
              className={`rounded-md px-3 py-1.5 text-xs font-medium transition-all ${
                controlsForm.approval_mode === 'ask_expensive'
                  ? 'bg-white text-amber-700 border border-amber-200 shadow-sm'
                  : 'text-text-muted hover:text-text-heading border border-transparent'
              }`}
            >
              Ask If Over Budget
            </button>
          </div>
        </section>

        {/* Scoring Policy Form */}
        <section className="rounded-xl border border-border-default bg-white p-4 sm:p-5 shadow-sm space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="text-sm font-semibold text-text-heading">Default Mathematical Routing Policy</h2>
              {(() => {
                const defaultPolicy = (data?.policies || []).find((p) => p.is_default)
                if (defaultPolicy && policyForm.priority_name !== defaultPolicy.priority_name && !isEditingPolicy) {
                  return (
                    <span className="font-mono text-[11px] text-text-muted">
                      (Previewing {policyForm.priority_name} · Saved default: {defaultPolicy.priority_name})
                    </span>
                  )
                }
                return null
              })()}
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <div className="flex flex-wrap gap-1.5">
                {(data?.policies || []).map((p) => (
                  <button
                    key={p.priority_name}
                    type="button"
                    onClick={() => handleSelectPreset(p.priority_name)}
                    className={`rounded-md px-2.5 py-1 text-xs font-medium border transition-colors ${
                      policyForm.priority_name === p.priority_name
                        ? 'bg-sky-50 text-primary border-sky-300'
                        : 'bg-surface-subtle text-text-body border-border-default hover:bg-slate-100'
                    }`}
                  >
                    {p.priority_name}
                    {p.is_default ? ' • default' : ''}
                  </button>
                ))}
              </div>
              {!isEditingPolicy && (
                <Button variant="secondary" size="sm" onClick={() => setIsEditingPolicy(true)}>
                  <Pencil className="h-3.5 w-3.5" />
                  Edit
                </Button>
              )}
            </div>
          </div>

          <form onSubmit={handleSavePolicy} className="grid grid-cols-2 sm:grid-cols-4 gap-3 sm:gap-4 items-end">
            {[
              { key: 'weight_capability', label: 'Capability Weight', min: 0, max: 1 },
              { key: 'weight_latency', label: 'Latency Weight', min: 0, max: 1 },
              { key: 'weight_cost', label: 'Cost Weight', min: 0, max: 1 },
              { key: 'confidence_threshold', label: 'Confidence Threshold', min: 0.3, max: 0.98 },
            ].map((field) => (
              <div key={field.key}>
                <label className="block text-xs font-medium text-text-muted mb-1">{field.label}</label>
                <input
                  type="number"
                  step="0.05"
                  min={field.min}
                  max={field.max}
                  disabled={!isEditingPolicy}
                  value={policyForm[field.key]}
                  onChange={(e) => setPolicyForm({ ...policyForm, [field.key]: Number(e.target.value) })}
                  className={`w-full rounded-lg border border-border-default px-3 py-2 font-mono text-xs ${
                    isEditingPolicy
                      ? 'bg-white text-text-heading'
                      : 'bg-surface-subtle text-text-muted cursor-not-allowed'
                  }`}
                />
              </div>
            ))}
            {isEditingPolicy && (
              <div className="col-span-2 sm:col-span-4 flex flex-col-reverse sm:flex-row justify-end gap-2">
                <Button
                  type="button"
                  variant="secondary"
                  onClick={handleCancelEditPolicy}
                  disabled={savingPolicy}
                  className="w-full sm:w-auto"
                >
                  <X className="h-4 w-4" />
                  Cancel
                </Button>
                <Button type="submit" variant="primary" loading={savingPolicy} className="w-full sm:w-auto">
                  <Save className="h-4 w-4" />
                  Save Default Policy
                </Button>
              </div>
            )}
          </form>
        </section>

        {/* Model Pool Table */}
        <section className="space-y-3">
          <h2 className="text-xs font-mono uppercase tracking-wider text-text-muted">Active Model Pool</h2>

          {/* Mobile Model Cards */}
          <div className="space-y-3 md:hidden">
            {(data?.models || []).map((m) => (
              <div
                key={`mobile-${m.model_id}`}
                className="rounded-xl border border-border-default bg-white p-3.5 shadow-sm space-y-2.5 text-xs"
              >
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    <div className="font-semibold text-text-heading truncate">{m.display_name}</div>
                    <div className="font-mono text-[10px] text-text-muted truncate">
                      {m.provider} • {m.model_id}
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={() => handleToggleModel(m.model_id, m.is_enabled)}
                    className={`flex-shrink-0 rounded-md px-2.5 py-1 font-mono text-[11px] border transition-colors ${
                      m.is_enabled
                        ? 'bg-emerald-50 text-emerald-800 border-emerald-200 hover:bg-emerald-100'
                        : 'bg-slate-100 text-slate-600 border-slate-200 hover:bg-slate-200'
                    }`}
                  >
                    {m.is_enabled ? 'Enabled' : 'Disabled'}
                  </button>
                </div>
                <div className="text-[11px] text-text-muted">
                  Tier: <span className="font-mono text-text-heading">{m.tier}</span> • Modalities: Text
                  {m.supports_vision ? ', Vision' : ''}
                  {m.supports_audio ? ', Audio' : ''}
                  {m.supports_coding ? ', Code' : ''}
                </div>
                <div className="grid grid-cols-3 gap-2 pt-2 border-t border-border-default/70 font-mono text-[11px] tabular-nums">
                  <div>
                    <div className="text-[10px] text-text-muted">Cap</div>
                    <div className="text-text-heading font-medium">{m.capability_score}</div>
                  </div>
                  <div>
                    <div className="text-[10px] text-text-muted">TTFT</div>
                    <div className="text-text-heading font-medium">{m.typical_ttft_ms} ms</div>
                  </div>
                  <div>
                    <div className="text-[10px] text-text-muted">Price/1M</div>
                    <div className="text-text-heading font-medium">
                      ${m.input_cost_per_1m_usd}/${m.output_cost_per_1m_usd}
                    </div>
                  </div>
                </div>
              </div>
            ))}
          </div>

          {/* Desktop Model Table */}
          <div className="hidden md:block overflow-x-auto rounded-xl border border-border-default bg-white shadow-sm">
            <table className="w-full text-left text-xs">
              <thead className="bg-surface-subtle font-mono text-[10px] uppercase text-text-muted border-b border-border-default">
                <tr>
                  <th className="px-4 py-3">Model</th>
                  <th className="px-4 py-3">Tier</th>
                  <th className="px-4 py-3">Modalities</th>
                  <th className="px-4 py-3">Capability (Offset)</th>
                  <th className="px-4 py-3">Runs / Escalations</th>
                  <th className="px-4 py-3">Est. TTFT</th>
                  <th className="px-4 py-3">Price / 1M (In / Out)</th>
                  <th className="px-4 py-3">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border-default">
                {(data?.models || []).map((m) => (
                  <tr key={m.model_id}>
                    <td className="px-4 py-3">
                      <div className="font-medium text-text-heading">{m.display_name}</div>
                      <div className="font-mono text-[10px] text-text-muted">
                        {m.provider} • {m.model_id}
                      </div>
                    </td>
                    <td className="px-4 py-3 font-mono">{m.tier}</td>
                    <td className="px-4 py-3 text-[11px] text-text-muted">
                      Text
                      {m.supports_vision ? ', Vision' : ''}
                      {m.supports_audio ? ', Audio' : ''}
                      {m.supports_coding ? ', Code' : ''}
                    </td>
                    <td className="px-4 py-3 font-mono tabular-nums">
                      {m.capability_score}
                      {m.adaptive_score_offset !== 0 && (
                        <span
                          className={`ml-1.5 text-[10px] font-semibold ${
                            m.adaptive_score_offset > 0 ? 'text-emerald-700' : 'text-rose-700'
                          }`}
                        >
                          ({m.adaptive_score_offset > 0 ? '+' : ''}
                          {m.adaptive_score_offset})
                        </span>
                      )}
                    </td>
                    <td className="px-4 py-3 font-mono text-[11px] text-text-muted tabular-nums">
                      {m.total_runs || 0} runs / {m.escalation_count || 0} esc
                    </td>
                    <td className="px-4 py-3 font-mono tabular-nums">{m.typical_ttft_ms} ms</td>
                    <td className="px-4 py-3 font-mono tabular-nums">
                      ${m.input_cost_per_1m_usd} / ${m.output_cost_per_1m_usd}
                    </td>
                    <td className="px-4 py-3">
                      <button
                        type="button"
                        onClick={() => handleToggleModel(m.model_id, m.is_enabled)}
                        className={`rounded-md px-2.5 py-1 font-mono text-[11px] border transition-colors ${
                          m.is_enabled
                            ? 'bg-emerald-50 text-emerald-800 border-emerald-200 hover:bg-emerald-100'
                            : 'bg-slate-100 text-slate-600 border-slate-200 hover:bg-slate-200'
                        }`}
                      >
                        {m.is_enabled ? 'Enabled' : 'Disabled'}
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      </div>

      <ConfirmDialog
        open={confirmClearOpen}
        title="Clear prompt cache?"
        description={
          <>
            This will remove{' '}
            <span className="font-mono font-medium text-text-heading">
              {data?.cache_stats?.entry_count ?? 0}
            </span>{' '}
            cached response{(data?.cache_stats?.entry_count ?? 0) === 1 ? '' : 's'} from the fast path.
          </>
        }
        confirmLabel="Clear Cache"
        loading={clearingCache}
        onConfirm={handleClearCache}
        onCancel={() => setConfirmClearOpen(false)}
      />
    </div>
  )
}
