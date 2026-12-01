import React, { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  CartesianGrid,
  Legend,
} from 'recharts'
import { Calculator, RotateCcw } from 'lucide-react'
import { extractApiError, neurorouteApi } from '../api/client'
import { useEvaluation } from '../context/EvaluationContext'
import { useToast } from '../context/ToastContext'
import { Button } from '../components/Button'
import { EstimateBanner } from '../components/EstimateBanner'

const PRESETS = {
  best_overall: { suitability: 0.4, latency: 0.3, cost: 0.3 },
  best_quality: { suitability: 0.85, latency: 0.08, cost: 0.07 },
  fastest_response: { suitability: 0.25, latency: 0.6, cost: 0.15 },
  lowest_cost: { suitability: 0.25, latency: 0.15, cost: 0.6 },
}

export default function DecisionVisualizer() {
  const navigate = useNavigate()
  const { health, activeEvaluation, loadLatestIfEmpty } = useEvaluation()
  const toast = useToast()

  const [priorityMode, setPriorityMode] = useState('best_overall')
  const [weights, setWeights] = useState(PRESETS.best_overall)
  const [complexityEnabled, setComplexityEnabled] = useState(true)
  const [liveRanking, setLiveRanking] = useState(null)
  const [recalcError, setRecalcError] = useState(null)
  const [loading, setLoading] = useState(false)

  useEffect(() => {
    loadLatestIfEmpty()
  }, [loadLatestIfEmpty])

  useEffect(() => {
    if (activeEvaluation?.ranking) {
      setLiveRanking(activeEvaluation.ranking)
      setPriorityMode(activeEvaluation.ranking.priority_mode)
      setWeights(activeEvaluation.ranking.base_weights)
      setComplexityEnabled(activeEvaluation.ranking.complexity_adjustment_applied)
    }
  }, [activeEvaluation])

  const weightSum = Number((weights.suitability + weights.latency + weights.cost).toFixed(4))
  const isSumValid = Math.abs(weightSum - 1.0) <= 0.001

  const runRecalculation = async (
    nextPriority,
    nextWeights,
    nextComplexity,
    feedbackTitle = 'Ranking Recalculated'
  ) => {
    if (!activeEvaluation) return
    setLoading(true)
    setRecalcError(null)
    try {
      const payload = {
        priority_mode: nextPriority,
        custom_weights: nextWeights,
        complexity_adjustment_enabled: nextComplexity,
      }
      const isPreview =
        activeEvaluation.evaluation_uid.startsWith('preview_') || !health?.database_connected
      const updated = isPreview
        ? await neurorouteApi.previewRecalculate(activeEvaluation.evaluation_uid, payload)
        : await neurorouteApi.recalculateEvaluation(activeEvaluation.evaluation_uid, payload)
      setLiveRanking(updated)
      toast.success(
        feedbackTitle,
        `Winner: ${updated?.recommended_model_id || 'None'} (${updated?.recommended_score ?? 'N/A'}/100)`
      )
    } catch (err) {
      const msg = extractApiError(err)
      setRecalcError(msg)
      toast.error('Recalculation Failed', msg)
    } finally {
      setLoading(false)
    }
  }

  const handlePresetChange = (mode, feedbackTitle) => {
    const preset = PRESETS[mode]
    setPriorityMode(mode)
    setWeights(preset)
    runRecalculation(mode, preset, complexityEnabled, feedbackTitle || `Preset: ${mode.replace('_', ' ')}`)
  }

  if (!activeEvaluation || !liveRanking) {
    return (
      <div className="rounded-lg bg-white border border-border-subtle p-10 text-center space-y-3 shadow-sm">
        <Calculator className="w-7 h-7 text-primary mx-auto" />
        <h2 className="text-lg font-semibold text-text-heading">Loading Mathematical Breakdown...</h2>
        <Button variant="primary" size="md" onClick={() => navigate('/playground')}>
          Go to AI Playground
        </Button>
      </div>
    )
  }

  const stackedData = liveRanking.ranked_models
    .filter((m) => m.is_compatible && m.final_score != null)
    .map((m) => ({
      name: m.model_id,
      Suitability: m.weighted_contributions?.suitability ?? 0,
      Latency: m.weighted_contributions?.latency ?? 0,
      Cost: m.weighted_contributions?.cost ?? 0,
    }))

  return (
    <div className="space-y-5">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
        <div>
          <div className="font-mono text-[11px] uppercase tracking-wider text-text-muted">
            Explainable Python Math Engine
          </div>
          <h1 className="text-2xl font-bold text-text-heading tracking-tight">
            Mathematical Decision Visualizer
          </h1>
        </div>
        <div className="font-mono text-xs bg-white border border-border-subtle px-3 py-1.5 rounded shadow-sm">
          Query Complexity: <strong className="text-primary">{liveRanking.complexity_score}</strong> / 1.0
        </div>
      </div>

      <EstimateBanner evaluation={activeEvaluation} />

      {/* Formula Steps Summary */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <div className="rounded-lg bg-white border border-border-subtle p-4 shadow-sm">
          <div className="font-mono text-[10px] uppercase text-text-muted">1. Base Priority Weights</div>
          <div className="mt-1.5 font-mono text-xs font-semibold text-text-heading">
            S={liveRanking.base_weights.suitability.toFixed(2)} · L=
            {liveRanking.base_weights.latency.toFixed(2)} · C=
            {liveRanking.base_weights.cost.toFixed(2)}
          </div>
          <div className="text-[11px] text-text-muted mt-1 capitalize">
            Policy: {liveRanking.priority_mode.replace('_', ' ')}
          </div>
        </div>

        <div className="rounded-lg bg-white border border-border-subtle p-4 shadow-sm">
          <div className="font-mono text-[10px] uppercase text-text-muted">
            2. Complexity-Adjusted Weights
          </div>
          <div className="mt-1.5 font-mono text-xs font-semibold text-primary">
            S={liveRanking.adjusted_weights.suitability.toFixed(2)} · L=
            {liveRanking.adjusted_weights.latency.toFixed(2)} · C=
            {liveRanking.adjusted_weights.cost.toFixed(2)}
          </div>
          <div className="text-[11px] text-text-muted mt-1">
            {liveRanking.complexity_adjustment_applied
              ? 'Dynamic complexity shift active (sum = 1.00)'
              : 'Complexity shift disabled'}
          </div>
        </div>

        <div className="rounded-lg bg-white border border-border-strong p-4 shadow-sm">
          <div className="font-mono text-[10px] uppercase text-state-verified font-semibold">
            3. Top Ranked Winner
          </div>
          <div className="mt-1.5 font-mono text-base font-bold text-text-heading">
            {liveRanking.recommended_model_id} ({liveRanking.recommended_score}/100)
          </div>
          <div className="text-[11px] text-text-muted mt-1 truncate">
            {liveRanking.formula_summary}
          </div>
        </div>
      </div>

      {/* Interactive Controls + Stacked Contribution Chart */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
        <div className="lg:col-span-5 rounded-lg bg-white border border-border-subtle p-5 shadow-sm space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold text-text-heading">
              Interactive What-If Simulator (₹0 Quota)
            </h2>
            <Button
              variant="ghost"
              size="xs"
              onClick={() => handlePresetChange('best_overall', 'Weights Reset to Default')}
              className="!px-2 text-[11px]"
            >
              <RotateCcw className="w-3 h-3" /> Reset
            </Button>
          </div>

          <div className="grid grid-cols-2 gap-2">
            {Object.keys(PRESETS).map((mode) => (
              <Button
                key={mode}
                variant={priorityMode === mode ? 'accent' : 'secondary'}
                size="sm"
                onClick={() => handlePresetChange(mode)}
                className="capitalize"
              >
                {mode.replace('_', ' ')}
              </Button>
            ))}
          </div>

          <div className="space-y-3 pt-1">
            {[
              { key: 'suitability', label: 'Suitability Weight (w₁)' },
              { key: 'latency', label: 'Latency Weight (w₂)' },
              { key: 'cost', label: 'Cost Efficiency Weight (w₃)' },
            ].map(({ key, label }) => (
              <div key={key}>
                <div className="flex justify-between text-xs mb-1">
                  <span className="text-text-body">{label}</span>
                  <span className="font-mono font-semibold">{weights[key].toFixed(2)}</span>
                </div>
                <input
                  type="range"
                  min="0"
                  max="1"
                  step="0.05"
                  value={weights[key]}
                  onChange={(e) =>
                    setWeights((prev) => ({ ...prev, [key]: parseFloat(e.target.value) }))
                  }
                  className="w-full accent-primary"
                />
              </div>
            ))}
          </div>

          <div className="flex items-center justify-between pt-2 border-t border-border-subtle text-xs">
            <label className="inline-flex items-center gap-2 cursor-pointer">
              <input
                type="checkbox"
                checked={complexityEnabled}
                onChange={(e) => {
                  const next = e.target.checked
                  setComplexityEnabled(next)
                  if (isSumValid) {
                    runRecalculation(
                      priorityMode,
                      weights,
                      next,
                      next ? 'Complexity Shift Enabled' : 'Complexity Shift Disabled'
                    )
                  }
                }}
              />
              <span>Complexity Weight Shift</span>
            </label>
            <span
              className={`font-mono font-bold ${
                isSumValid ? 'text-state-verified' : 'text-state-breach'
              }`}
            >
              Sum = {weightSum.toFixed(2)} {isSumValid ? '✓' : '(must equal 1.00)'}
            </span>
          </div>

          <Button
            variant="primary"
            size="md"
            disabled={!isSumValid}
            loading={loading}
            onClick={() =>
              runRecalculation(priorityMode, weights, complexityEnabled, 'Custom Weights Applied')
            }
            className="w-full"
          >
            {loading ? 'Recalculating...' : 'Apply Custom Weights'}
          </Button>

          {recalcError && (
            <div className="text-xs text-rose-700 bg-rose-50 border border-rose-200 rounded p-2">
              {recalcError}
            </div>
          )}
        </div>

        <div className="lg:col-span-7 rounded-lg bg-white border border-border-subtle p-5 shadow-sm space-y-3">
          <div>
            <h2 className="text-sm font-semibold text-text-heading">Weighted Point Contributions</h2>
            <p className="font-mono text-[11px] text-primary mt-0.5">{liveRanking.formula_summary}</p>
          </div>

          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart
                data={stackedData}
                layout="vertical"
                margin={{ top: 8, right: 20, left: 40, bottom: 8 }}
              >
                <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                <XAxis type="number" domain={[0, 100]} tick={{ fontSize: 11, fill: '#64748B' }} />
                <YAxis type="category" dataKey="name" width={125} tick={{ fontSize: 11, fill: '#0F172A' }} />
                <Tooltip />
                <Legend wrapperStyle={{ fontSize: '12px' }} />
                <Bar dataKey="Suitability" stackId="a" fill="#006194" />
                <Bar dataKey="Latency" stackId="a" fill="#059669" />
                <Bar dataKey="Cost" stackId="a" fill="#D97706" />
              </BarChart>
            </ResponsiveContainer>
          </div>

          <p className="text-xs text-text-body bg-canvas-bg border border-border-subtle rounded p-3">
            <strong>Selection Rationale:</strong> {liveRanking.selection_reason}
          </p>
        </div>
      </div>

      {/* Granular Calculation Breakdown Table */}
      <div className="rounded-lg bg-white border border-border-subtle shadow-sm overflow-hidden">
        <div className="px-5 py-3 border-b border-border-subtle flex items-center justify-between">
          <h2 className="text-sm font-semibold text-text-heading">
            Normalized Scores &amp; Weighted Contributions
          </h2>
          <span className="font-mono text-[11px] text-text-muted">
            Missing metrics stay null and are proportionally excluded from weights
          </span>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse">
            <thead>
              <tr className="bg-canvas-bg border-b border-border-subtle font-mono text-[10px] uppercase tracking-wider text-text-muted">
                <th className="py-2.5 px-4">Rank</th>
                <th className="py-2.5 px-4">Model</th>
                <th className="py-2.5 px-4">Norm. Suitability</th>
                <th className="py-2.5 px-4">Norm. Latency</th>
                <th className="py-2.5 px-4">Norm. Cost</th>
                <th className="py-2.5 px-4">Points (S / L / C)</th>
                <th className="py-2.5 px-4">Missing Data</th>
                <th className="py-2.5 px-4">Final Score</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border-subtle text-xs font-mono tabular-nums">
              {liveRanking.ranked_models.map((m) => (
                <tr key={m.model_id} className={m.rank === 1 ? 'bg-sky-50/40 border-l-2 border-primary' : ''}>
                  <td className="py-2.5 px-4 font-bold">{m.rank != null ? `#${m.rank}` : '—'}</td>
                  <td className="py-2.5 px-4 font-sans font-semibold text-text-heading">
                    {m.display_name}
                  </td>
                  <td className="py-2.5 px-4">
                    {m.normalized_suitability != null ? m.normalized_suitability : 'Not available'}
                  </td>
                  <td className="py-2.5 px-4">
                    {m.normalized_latency != null ? m.normalized_latency : 'Not available'}
                  </td>
                  <td className="py-2.5 px-4">
                    {m.normalized_cost != null ? m.normalized_cost : 'Not available'}
                  </td>
                  <td className="py-2.5 px-4 text-[11px]">
                    +{m.weighted_contributions?.suitability ?? 0} / +
                    {m.weighted_contributions?.latency ?? 0} / +
                    {m.weighted_contributions?.cost ?? 0}
                  </td>
                  <td className="py-2.5 px-4 font-sans text-[11px] text-text-muted">
                    {m.missing_fields?.length > 0 ? m.missing_fields.join(', ') : 'None'}
                  </td>
                  <td className="py-2.5 px-4 font-bold text-primary">
                    {m.calibration_status === 'pending_calibration'
                      ? 'Pending calibration'
                      : m.final_score != null
                        ? `${m.final_score}/100`
                        : 'Incompatible'}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  )
}
