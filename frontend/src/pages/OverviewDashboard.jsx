import React, { useCallback, useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  CartesianGrid,
  Cell,
} from 'recharts'
import { Database, RefreshCw, Sparkles, Terminal } from 'lucide-react'
import { extractApiError, neurorouteApi } from '../api/client'
import { useEvaluation } from '../context/EvaluationContext'
import { StatusBadge } from '../components/StatusBadge'

const CHART_COLORS = ['#0284C7', '#0891B2', '#059669', '#D97706', '#64748B']

export default function OverviewDashboard() {
  const navigate = useNavigate()
  const { selectEvaluationByUid } = useEvaluation()
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(true)
  const [seeding, setSeeding] = useState(false)
  const [error, setError] = useState(null)

  const loadOverview = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const res = await neurorouteApi.getOverviewAnalytics()
      setData(res)
    } catch (err) {
      setError(extractApiError(err))
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    loadOverview()
  }, [loadOverview])

  const handleSeedDemo = async () => {
    setSeeding(true)
    setError(null)
    try {
      await neurorouteApi.seedDemoSamples()
      await loadOverview()
    } catch (err) {
      setError(extractApiError(err))
    } finally {
      setSeeding(false)
    }
  }

  const handleInspect = async (uid) => {
    await selectEvaluationByUid(uid)
    navigate('/decision-visualizer')
  }

  return (
    <div className="space-y-5">
      {/* Architecture Banner */}
      <div className="rounded-lg bg-white border border-border-subtle p-4 flex flex-col md:flex-row md:items-center justify-between gap-3">
        <div>
          <div className="flex items-center gap-2 font-mono text-[11px] uppercase tracking-wider text-primary font-semibold">
            <span>Gemini Evaluation + Mathematical Ranking</span>
          </div>
          <p className="text-xs text-text-muted mt-1">
            NeuroRoute sends queries to Google Gemini for structured capability &amp; range predictions, then ranks models independently using Python math. No external model APIs are executed.
          </p>
        </div>
        <div className="flex items-center gap-2 flex-shrink-0">
          <button
            type="button"
            onClick={handleSeedDemo}
            disabled={seeding}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded border border-border-strong bg-white hover:bg-surface-subtle text-xs font-medium text-text-heading disabled:opacity-50"
          >
            <Database className="w-3.5 h-3.5 text-amber-600" />
            <span>{seeding ? 'Seeding...' : 'Load Demo Samples'}</span>
          </button>
          <button
            type="button"
            onClick={loadOverview}
            disabled={loading}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded border border-border-subtle bg-surface-subtle hover:bg-slate-200/70 text-xs font-medium text-text-heading"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
            <span>Refresh</span>
          </button>
        </div>
      </div>

      {/* Title Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <div className="font-mono text-[11px] uppercase tracking-wider text-text-muted">
            Operational Telemetry / Overview
          </div>
          <h1 className="text-2xl font-bold text-text-heading tracking-tight">
            System Overview &amp; Recommendation Telemetry
          </h1>
        </div>
        <button
          type="button"
          onClick={() => navigate('/playground')}
          className="inline-flex items-center gap-2 px-4 py-2 bg-primary hover:bg-primary-dark text-white rounded text-xs font-semibold"
        >
          <Terminal className="w-4 h-4" />
          <span>Open AI Playground</span>
        </button>
      </div>

      {error && (
        <div className="rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-xs text-rose-800">
          <strong>Backend Notice:</strong> {error}
        </div>
      )}

      {/* 5 KPI Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-5 gap-4">
        <div className="rounded-lg bg-white border border-border-subtle p-4">
          <div className="font-mono text-[11px] uppercase text-text-muted">Total Evaluations</div>
          <div className="mt-1.5 text-2xl font-bold font-mono tabular-nums text-text-heading">
            {data ? data.total_evaluations : '—'}
          </div>
          <div className="mt-2 text-[11px] text-text-muted">Persisted in Supabase</div>
        </div>

        <div className="rounded-lg bg-white border border-border-subtle p-4">
          <div className="font-mono text-[11px] uppercase text-text-muted">Live Gemini Runs</div>
          <div className="mt-1.5 text-2xl font-bold font-mono tabular-nums text-primary">
            {data ? data.live_evaluations : '—'}
          </div>
          <div className="mt-2 text-[11px] text-text-muted">Real API evaluations</div>
        </div>

        <div className="rounded-lg bg-white border border-border-subtle p-4">
          <div className="font-mono text-[11px] uppercase text-text-muted">Sample Demo Runs</div>
          <div className="mt-1.5 text-2xl font-bold font-mono tabular-nums text-state-risk">
            {data ? data.sample_evaluations : '—'}
          </div>
          <div className="mt-2 text-[11px] text-text-muted">Zero-quota demo records</div>
        </div>

        <div className="rounded-lg bg-white border border-border-subtle p-4">
          <div className="font-mono text-[11px] uppercase text-text-muted">Avg Gemini Latency</div>
          <div className="mt-1.5 text-2xl font-bold font-mono tabular-nums text-text-heading">
            {data?.avg_gemini_latency_ms != null ? `${data.avg_gemini_latency_ms} ms` : 'Not available'}
          </div>
          <div className="mt-2 text-[11px] text-text-muted">Live analyzer calls only</div>
        </div>

        <div className="rounded-lg bg-white border border-border-subtle p-4">
          <div className="font-mono text-[11px] uppercase text-text-muted">Catalogue Models</div>
          <div className="mt-1.5 text-2xl font-bold font-mono tabular-nums text-state-verified">
            {data ? `${data.catalogue_enabled_models}/${data.catalogue_total_models}` : '—'}
          </div>
          <div className="mt-2 text-[11px] text-text-muted">Enabled reference models</div>
        </div>
      </div>

      {/* Distribution Charts */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="rounded-lg bg-white border border-border-subtle p-4">
          <div className="flex items-center justify-between mb-3">
            <div>
              <h2 className="text-sm font-semibold text-text-heading">
                Recommended Model Distribution
              </h2>
              <p className="text-xs text-text-muted">
                Top mathematical winners across stored evaluations
              </p>
            </div>
          </div>
          {data?.recommended_model_distribution?.length > 0 ? (
            <div className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={data.recommended_model_distribution} margin={{ top: 8, right: 12, left: -16, bottom: 20 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                  <XAxis dataKey="label" tick={{ fontSize: 11, fill: '#64748B' }} angle={-12} textAnchor="end" />
                  <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: '#64748B' }} />
                  <Tooltip />
                  <Bar dataKey="count" radius={[4, 4, 0, 0]}>
                    {data.recommended_model_distribution.map((_, idx) => (
                      <Cell key={idx} fill={CHART_COLORS[idx % CHART_COLORS.length]} />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <div className="h-64 flex flex-col items-center justify-center text-center text-xs text-text-muted bg-surface-subtle/50 rounded border border-dashed border-border-strong p-4">
              <Sparkles className="w-5 h-5 text-primary mb-2" />
              <p>No evaluations recorded yet. Run a query in AI Playground or click &ldquo;Load Demo Samples&rdquo;.</p>
            </div>
          )}
        </div>

        <div className="rounded-lg bg-white border border-border-subtle p-4">
          <div className="flex items-center justify-between mb-3">
            <div>
              <h2 className="text-sm font-semibold text-text-heading">Query Category Distribution</h2>
              <p className="text-xs text-text-muted">
                General-purpose classification breakdown from Gemini / Demo samples
              </p>
            </div>
          </div>
          {data?.category_distribution?.length > 0 ? (
            <div className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={data.category_distribution} margin={{ top: 8, right: 12, left: -16, bottom: 20 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                  <XAxis dataKey="label" tick={{ fontSize: 11, fill: '#64748B' }} />
                  <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: '#64748B' }} />
                  <Tooltip />
                  <Bar dataKey="count" fill="#0891B2" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <div className="h-64 flex items-center justify-center text-xs text-text-muted bg-surface-subtle/50 rounded border border-dashed border-border-strong p-4">
              No category records yet.
            </div>
          )}
        </div>
      </div>

      {/* Recent Evaluations Table */}
      <div className="rounded-lg bg-white border border-border-subtle overflow-hidden">
        <div className="px-4 py-3 border-b border-border-subtle flex items-center justify-between">
          <h2 className="text-sm font-semibold text-text-heading">Recent Evaluations</h2>
          <button
            type="button"
            onClick={() => navigate('/history')}
            className="text-xs font-medium text-primary hover:underline"
          >
            View All History →
          </button>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse">
            <thead>
              <tr className="bg-canvas-bg border-b border-border-subtle font-mono text-[11px] uppercase text-text-muted">
                <th className="py-2.5 px-4">Query</th>
                <th className="py-2.5 px-4">Category</th>
                <th className="py-2.5 px-4">Difficulty</th>
                <th className="py-2.5 px-4">Recommended Model</th>
                <th className="py-2.5 px-4">Math Score</th>
                <th className="py-2.5 px-4">Source</th>
                <th className="py-2.5 px-4 text-right">Inspect</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border-subtle text-xs">
              {data?.recent_evaluations?.length > 0 ? (
                data.recent_evaluations.map((row) => (
                  <tr key={row.evaluation_uid} className="hover:bg-canvas-bg transition-colors">
                    <td className="py-2.5 px-4 max-w-xs truncate font-medium text-text-heading">
                      {row.query_text}
                    </td>
                    <td className="py-2.5 px-4 font-mono">{row.category}</td>
                    <td className="py-2.5 px-4 capitalize">{row.difficulty}</td>
                    <td className="py-2.5 px-4 font-mono font-semibold text-primary">
                      {row.recommended_model_id || 'None'}
                    </td>
                    <td className="py-2.5 px-4 font-mono tabular-nums">
                      {row.recommended_score != null ? `${row.recommended_score}/100` : 'N/A'}
                    </td>
                    <td className="py-2.5 px-4">
                      <StatusBadge tone={row.is_sample_data ? 'risk' : 'active'}>
                        {row.is_sample_data ? 'Sample' : 'Live Gemini'}
                      </StatusBadge>
                    </td>
                    <td className="py-2.5 px-4 text-right">
                      <button
                        type="button"
                        onClick={() => handleInspect(row.evaluation_uid)}
                        className="px-2.5 py-1 rounded border border-border-strong bg-white hover:bg-surface-subtle text-[11px] font-medium text-text-heading"
                      >
                        Inspect Math
                      </button>
                    </td>
                  </tr>
                ))
              ) : (
                <tr>
                  <td colSpan={7} className="py-8 text-center text-xs text-text-muted">
                    No evaluations persisted yet. Submit a query in AI Playground or load Demo Samples.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  )
}
