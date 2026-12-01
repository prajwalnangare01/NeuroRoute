import React, { useEffect, useMemo, useState } from 'react'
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
import { ArrowUpDown, Sparkles } from 'lucide-react'
import { useEvaluation } from '../context/EvaluationContext'
import { EstimateBanner } from '../components/EstimateBanner'
import { StatusBadge } from '../components/StatusBadge'

export default function ModelComparison() {
  const navigate = useNavigate()
  const { activeEvaluation, loadLatestIfEmpty } = useEvaluation()
  const [sortBy, setSortBy] = useState('rank')

  useEffect(() => {
    loadLatestIfEmpty()
  }, [loadLatestIfEmpty])

  const models = useMemo(() => {
    const list = [...(activeEvaluation?.ranking?.ranked_models || [])]
    if (sortBy === 'suitability') {
      list.sort((a, b) => (b.normalized_suitability ?? -1) - (a.normalized_suitability ?? -1))
    } else if (sortBy === 'latency') {
      list.sort(
        (a, b) =>
          (a.predicted_latency_min_s ?? Infinity) - (b.predicted_latency_min_s ?? Infinity)
      )
    } else if (sortBy === 'cost') {
      list.sort((a, b) => (a.estimated_cost_min ?? Infinity) - (b.estimated_cost_min ?? Infinity))
    } else {
      list.sort((a, b) => (a.rank ?? 999) - (b.rank ?? 999))
    }
    return list
  }, [activeEvaluation, sortBy])

  const chartData = models.map((m) => ({
    name: m.model_id,
    'Suitability (norm)': m.normalized_suitability ?? 0,
    'Latency Eff. (norm)': m.normalized_latency ?? 0,
    'Cost Eff. (norm)': m.normalized_cost ?? 0,
  }))

  if (!activeEvaluation) {
    return (
      <div className="rounded-lg bg-white border border-border-subtle p-10 text-center space-y-3">
        <Sparkles className="w-7 h-7 text-primary mx-auto" />
        <h2 className="text-lg font-semibold text-text-heading">No Active Evaluation Selected</h2>
        <p className="text-xs text-text-muted max-w-md mx-auto">
          Run a query in AI Playground (live Gemini or Demo Mode) to compare predicted suitability, latency, and cost ranges across candidate models.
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

  return (
    <div className="space-y-5">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
        <div>
          <div className="font-mono text-[11px] uppercase tracking-wider text-text-muted">
            Predicted Range Comparison
          </div>
          <h1 className="text-2xl font-bold text-text-heading tracking-tight">
            Candidate Model Comparison
          </h1>
        </div>
        <div className="flex items-center gap-2 text-xs">
          <ArrowUpDown className="w-3.5 h-3.5 text-text-muted" />
          <span className="text-text-muted">Sort by:</span>
          <select
            value={sortBy}
            onChange={(e) => setSortBy(e.target.value)}
            className="rounded border border-border-strong bg-white px-2.5 py-1.5 text-xs font-medium text-text-heading"
          >
            <option value="rank">Final Rank</option>
            <option value="suitability">Predicted Suitability</option>
            <option value="latency">Fastest Predicted Latency</option>
            <option value="cost">Lowest Estimated Cost</option>
          </select>
        </div>
      </div>

      <EstimateBanner evaluation={activeEvaluation} />

      <div className="rounded-lg bg-white border border-border-subtle p-4">
        <h2 className="text-sm font-semibold text-text-heading mb-1">
          Normalized Predicted Metrics (0–100 Scale)
        </h2>
        <p className="text-xs text-text-muted mb-4">
          Higher bars indicate stronger predicted suitability, faster predicted latency, or lower estimated cost. Missing predictions display as &ldquo;Not available&rdquo; in the table below.
        </p>
        <div className="h-72">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={chartData} margin={{ top: 8, right: 16, left: -12, bottom: 20 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
              <XAxis dataKey="name" tick={{ fontSize: 11, fill: '#64748B' }} angle={-10} textAnchor="end" />
              <YAxis domain={[0, 100]} tick={{ fontSize: 11, fill: '#64748B' }} />
              <Tooltip />
              <Legend wrapperStyle={{ fontSize: '12px' }} />
              <Bar dataKey="Suitability (norm)" fill="#0284C7" radius={[3, 3, 0, 0]} />
              <Bar dataKey="Latency Eff. (norm)" fill="#059669" radius={[3, 3, 0, 0]} />
              <Bar dataKey="Cost Eff. (norm)" fill="#D97706" radius={[3, 3, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </div>

      <div className="rounded-lg bg-white border border-border-subtle overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse">
            <thead>
              <tr className="bg-canvas-bg border-b border-border-subtle font-mono text-[11px] uppercase text-text-muted">
                <th className="py-2.5 px-4">Rank</th>
                <th className="py-2.5 px-4">Provider / Model</th>
                <th className="py-2.5 px-4">Suitability Range (Est.)</th>
                <th className="py-2.5 px-4">Latency Range (Est.)</th>
                <th className="py-2.5 px-4">Cost Range (Est.)</th>
                <th className="py-2.5 px-4">Compatibility</th>
                <th className="py-2.5 px-4">Confidence</th>
                <th className="py-2.5 px-4">Final Math Score</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border-subtle text-xs">
              {models.map((m) => (
                <tr key={m.model_id} className={m.rank === 1 ? 'bg-sky-50/40' : 'hover:bg-canvas-bg'}>
                  <td className="py-3 px-4 font-mono font-bold">
                    {m.rank != null ? `#${m.rank}` : '—'}
                  </td>
                  <td className="py-3 px-4">
                    <div className="font-semibold text-text-heading">{m.display_name}</div>
                    <div className="text-[11px] text-text-muted">{m.prediction_reason}</div>
                  </td>
                  <td className="py-3 px-4 font-mono tabular-nums">
                    {m.suitability_min != null ? (
                      `${m.suitability_min} – ${m.suitability_max}`
                    ) : (
                      <span className="text-text-muted italic">Not available</span>
                    )}
                  </td>
                  <td className="py-3 px-4 font-mono tabular-nums">
                    {m.predicted_latency_min_s != null ? (
                      `${m.predicted_latency_min_s}s – ${m.predicted_latency_max_s}s`
                    ) : (
                      <span className="text-text-muted italic">Not available</span>
                    )}
                  </td>
                  <td className="py-3 px-4 font-mono tabular-nums">
                    {m.estimated_cost_min != null ? (
                      `$${m.estimated_cost_min} – $${m.estimated_cost_max}`
                    ) : (
                      <span className="text-text-muted italic">Not available</span>
                    )}
                  </td>
                  <td className="py-3 px-4">
                    <StatusBadge tone={m.is_compatible ? 'verified' : 'breach'}>
                      {m.is_compatible ? 'Compatible' : 'Incompatible'}
                    </StatusBadge>
                  </td>
                  <td className="py-3 px-4 capitalize font-mono">{m.prediction_confidence}</td>
                  <td className="py-3 px-4 font-mono font-bold tabular-nums text-primary">
                    {m.final_score != null ? `${m.final_score}/100` : 'N/A'}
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
