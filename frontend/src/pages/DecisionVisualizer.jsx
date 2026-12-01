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
import { Calculator, RotateCcw, Sparkles } from 'lucide-react'
import { extractApiError, neurorouteApi } from '../api/client'
import { useEvaluation } from '../context/EvaluationContext'
import { EstimateBanner } from '../components/EstimateBanner'

const PRESETS = {
  best_overall: { suitability: 0.5, latency: 0.25, cost: 0.25 },
  best_quality: { suitability: 0.85, latency: 0.08, cost: 0.07 },
  fastest_response: { suitability: 0.3, latency: 0.55, cost: 0.15 },
  lowest_cost: { suitability: 0.3, latency: 0.15, cost: 0.55 },
}

export default function DecisionVisualizer() {
  const navigate = useNavigate()
  const { activeEvaluation, loadLatestIfEmpty } = useEvaluation()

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

  const runRecalculation = async (nextPriority, nextWeights, nextComplexity) => {
    if (!activeEvaluation) return
    setLoading(true)
    setRecalcError(null)
    try {
      const updated = await neurorouteApi.recalculateEvaluation(
        activeEvaluation.evaluation_uid,
        {
          priority_mode: nextPriority,
          custom_weights: nextWeights,
          complexity_adjustment_enabled: nextComplexity,
        }
      )
      setLiveRanking(updated)
    } catch (err) {
      setRecalcError(extractApiError(err))
    } finally {
      setLoading(false)
    }
  }

  const handlePresetChange = (mode) => {
    const preset = PRESETS[mode]
    setPriorityMode(mode)
    setWeights(preset)
    runRecalculation(mode, preset, complexityEnabled)
  }

  if (!activeEvaluation || !liveRanking) {
    return (
      <div className="rounded-lg bg-white border border-border-subtle p-10 text-center space-y-3">
        <Calculator className="w-7 h-7 text-primary mx-auto" />
        <h2 className="text-lg font-semibold text-text-heading">No Evaluation Loaded</h2>
        <p className="text-xs text-text-muted max-w-md mx-auto">
          Run an evaluation in AI Playground to inspect normalized inputs, dynamic weights, and weighted point contributions.
        </p>
        <button
          type="button"
          onClick={() => navigate('/playground')}
          className="px-4 py-2 rounded bg-primary text-white text-xs font-semibold"
        >
          Go to AI Playground
        </button>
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
        <div className="font-mono text-xs bg-white border border-border-subtle px-3 py-1.5 rounded">
          Complexity: <strong>{liveRanking.complexity_score}</strong>
        </div>
      </div>

      <EstimateBanner evaluation={activeEvaluation} />

      {/* Interactive What-If Controls + Formula */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
        <div className="lg:col-span-5 rounded-lg bg-white border border-border-subtle p-5 space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold text-text-heading">
              Interactive Weight Simulator (Zero Quota)
            </h2>
            <button
              type="button"
              onClick={() => handlePresetChange('best_overall')}
              className="inline-flex items-center gap-1 text-[11px] text-text-muted hover:text-text-heading"
            >
              <RotateCcw className="w-3 h-3" /> Reset
            </button>
          </div>

          <div className="grid grid-cols-2 gap-2">
            {Object.keys(PRESETS).map((mode) => (
              <button
                key={mode}
                type="button"
                onClick={() => handlePresetChange(mode)}
                className={`px-2.5 py-1.5 rounded border text-xs font-medium capitalize ${
                  priorityMode === mode
                    ? 'bg-sky-50 border-primary text-sky-800 font-semibold'
                    : 'bg-white border-border-subtle text-text-body hover:bg-canvas-bg'
                }`}
              >
                {mode.replace('_', ' ')}
              </button>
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
                  if (isSumValid) runRecalculation(priorityMode, weights, next)
                }}
              />
              <span>Complexity Weight Adjustment</span>
            </label>
            <span
              className={`font-mono font-bold ${
                isSumValid ? 'text-state-verified' : 'text-state-breach'
              }`}
            >
              Sum = {weightSum.toFixed(2)} {isSumValid ? '✓' : '(must equal 1.00)'}
            </span>
          </div>

          <button
            type="button"
            disabled={!isSumValid || loading}
            onClick={() => runRecalculation(priorityMode, weights, complexityEnabled)}
            className="w-full py-2 rounded bg-primary hover:bg-primary-dark text-white text-xs font-semibold disabled:opacity-50"
          >
            {loading ? 'Recalculating...' : 'Apply Custom Weights'}
          </button>

          {recalcError && (
            <div className="text-xs text-rose-700 bg-rose-50 border border-rose-200 rounded p-2">
              {recalcError}
            </div>
          )}
        </div>

        {/* Stacked Contribution Chart */}
        <div className="lg:col-span-7 rounded-lg bg-white border border-border-subtle p-5 space-y-3">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
            <div>
              <h2 className="text-sm font-semibold text-text-heading">
                Weighted Score Contributions
              </h2>
              <p className="font-mono text-[11px] text-primary mt-0.5">
                {liveRanking.formula_summary}
              </p>
            </div>
            <div className="px-3 py-1 rounded bg-emerald-50 border border-emerald-200 text-xs font-mono font-bold text-emerald-800">
              Winner: {liveRanking.recommended_model_id} ({liveRanking.recommended_score}/100)
            </div>
          </div>

          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={stackedData} layout="vertical" margin={{ top: 8, right: 20, left: 40, bottom: 8 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                <XAxis type="number" domain={[0, 100]} tick={{ fontSize: 11, fill: '#64748B' }} />
                <YAxis type="category" dataKey="name" width={120} tick={{ fontSize: 11, fill: '#0F172A' }} />
                <Tooltip />
                <Legend wrapperStyle={{ fontSize: '12px' }} />
                <Bar dataKey="Suitability" stackId="a" fill="#0284C7" />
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
      <div className="rounded-lg bg-white border border-border-subtle overflow-hidden">
        <div className="px-4 py-3 border-b border-border-subtle flex items-center justify-between">
          <h2 className="text-sm font-semibold text-text-heading">
            Step-by-Step Normalization &amp; Contribution Table
          </h2>
          <span className="font-mono text-[11px] text-text-muted">
            Adjusted Weights: S={liveRanking.adjusted_weights.suitability.toFixed(2)} · L=
            {liveRanking.adjusted_weights.latency.toFixed(2)} · C=
            {liveRanking.adjusted_weights.cost.toFixed(2)}
          </span>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse">
            <thead>
              <tr className="bg-canvas-bg border-b border-border-subtle font-mono text-[11px] uppercase text-text-muted">
                <th className="py-2.5 px-4">Rank</th>
                <th className="py-2.5 px-4">Model</th>
                <th className="py-2.5 px-4">Norm. Suitability</th>
                <th className="py-2.5 px-4">Norm. Latency</th>
                <th className="py-2.5 px-4">Norm. Cost</th>
                <th className="py-2.5 px-4">Contributions (S / L / C)</th>
                <th className="py-2.5 px-4">Missing Data</th>
                <th className="py-2.5 px-4">Final Score</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border-subtle text-xs font-mono tabular-nums">
              {liveRanking.ranked_models.map((m) => (
                <tr key={m.model_id} className={m.rank === 1 ? 'bg-sky-50/40' : ''}>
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
                    {m.final_score != null ? `${m.final_score}/100` : 'Incompatible'}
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
