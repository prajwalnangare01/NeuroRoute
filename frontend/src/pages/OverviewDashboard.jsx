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
  PieChart,
  Pie,
} from 'recharts'
import {
  Activity,
  BookOpen,
  Clock,
  Cpu,
  Database,
  Layers,
  RefreshCw,
  ShieldCheck,
  Sparkles,
  Terminal,
  Zap,
} from 'lucide-react'
import { extractApiError, neurorouteApi } from '../api/client'
import { useEvaluation } from '../context/EvaluationContext'
import { useToast } from '../context/ToastContext'
import { Button } from '../components/Button'
import { StatusBadge } from '../components/StatusBadge'

const CHART_COLORS = ['#006194', '#059669', '#D97706', '#0891B2', '#64748B']

export default function OverviewDashboard() {
  const navigate = useNavigate()
  const { health, selectEvaluationByUid } = useEvaluation()
  const toast = useToast()
  const [data, setData] = useState(null)
  const [isPreviewMode, setIsPreviewMode] = useState(false)
  const [chartTab, setChartTab] = useState('models')
  const [loading, setLoading] = useState(true)
  const [seeding, setSeeding] = useState(false)
  const [error, setError] = useState(null)

  const loadOverview = useCallback(
    async (isManual = false) => {
      setLoading(true)
      setError(null)
      try {
        const currentHealth = health || (await neurorouteApi.getHealth())
        if (currentHealth?.database_connected) {
          const res = await neurorouteApi.getOverviewAnalytics()
          setData(res)
          setIsPreviewMode(false)
          if (isManual) {
            toast.success('Telemetry Refreshed', 'Loaded latest Supabase analytics.')
          }
        } else {
          const preview = await neurorouteApi.previewOverview()
          setData(preview)
          setIsPreviewMode(true)
        }
      } catch (err) {
        try {
          const preview = await neurorouteApi.previewOverview()
          setData(preview)
          setIsPreviewMode(true)
          toast.warning(
            'Using Preview Telemetry',
            'Database analytics unavailable; showing demo preview.'
          )
        } catch {
          const msg = extractApiError(err)
          setError(msg)
          toast.error('Failed to Load Overview', msg)
        }
      } finally {
        setLoading(false)
      }
    },
    [health, toast]
  )

  useEffect(() => {
    loadOverview(false)
  }, [loadOverview])

  const handleSeedDemo = async () => {
    setSeeding(true)
    setError(null)
    try {
      const res = await neurorouteApi.seedDemoSamples()
      await loadOverview(false)
      toast.success(
        'Demo Samples Seeded',
        res?.message || 'Sample evaluations added to Supabase.'
      )
    } catch (err) {
      const msg = extractApiError(err)
      setError(msg)
      toast.error('Seeding Failed', msg)
    } finally {
      setSeeding(false)
    }
  }

  const handleInspect = async (uid) => {
    try {
      await selectEvaluationByUid(uid)
      navigate('/decision-visualizer')
    } catch {
      // Error toast already shown by EvaluationContext
    }
  }

  const totalDist = (data?.recommended_model_distribution || []).reduce(
    (acc, item) => acc + item.count,
    0
  )
  const activeChartData =
    chartTab === 'models'
      ? data?.recommended_model_distribution || []
      : data?.category_distribution || []

  return (
    <div className="space-y-5">
      {/* Stitch-style Gradient Telemetry Banner */}
      <div className="relative overflow-hidden rounded-lg bg-white border border-border-subtle p-4 shadow-sm">
        <div className="absolute inset-0 bg-gradient-to-r from-sky-50/70 via-emerald-50/30 to-transparent pointer-events-none" />
        <div className="relative z-10 flex flex-col md:flex-row md:items-center justify-between gap-3">
          <div className="flex items-center gap-3 min-w-0">
            <div className="w-9 h-9 rounded-lg bg-sky-50 border border-sky-100 flex items-center justify-center text-primary flex-shrink-0">
              <Zap className="w-4 h-4" />
            </div>
            <div className="min-w-0">
              <div className="flex items-center gap-2 flex-wrap">
                <span className="font-mono text-[11px] uppercase tracking-wider text-primary font-bold">
                  {isPreviewMode
                    ? 'Stateless Demo Preview Active'
                    : 'Gemini Evaluation & Mathematical Routing Active'}
                </span>
                <span className="w-1 h-1 rounded-full bg-border-strong" />
                <span className="font-mono text-[10px] text-emerald-700 bg-emerald-50 border border-emerald-200 px-2 py-0.5 rounded font-semibold">
                  No External Model Execution
                </span>
              </div>
              <p className="text-xs text-text-body mt-0.5 truncate">
                {isPreviewMode
                  ? 'Running live Python math on curated sample evaluations. Add Supabase DATABASE_URL in .env to persist evaluations.'
                  : 'Gemini classifies queries and predicts capability ranges; NeuroRoute ranks candidates with transparent Python math.'}
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2 flex-shrink-0">
            {!isPreviewMode && (
              <Button
                variant="secondary"
                size="sm"
                onClick={handleSeedDemo}
                loading={seeding}
              >
                {!seeding && <Database className="w-3.5 h-3.5 text-amber-600" />}
                <span>{seeding ? 'Seeding...' : 'Seed Samples'}</span>
              </Button>
            )}
            <Button
              variant="subtle"
              size="sm"
              onClick={() => loadOverview(true)}
              disabled={loading}
            >
              <RefreshCw className={`w-3.5 h-3.5 text-text-muted ${loading ? 'animate-spin' : ''}`} />
              <span>Refresh</span>
            </Button>
          </div>
        </div>
      </div>

      {/* Title Row */}
      <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-3">
        <div>
          <div className="flex items-center gap-2 font-mono text-[11px] text-text-muted uppercase tracking-wider mb-0.5">
            <span>Operational Telemetry</span>
            <span>/</span>
            <span className="text-primary font-semibold">Adaptive Recommendation Core</span>
          </div>
          <h1 className="text-2xl lg:text-[26px] font-bold text-text-heading tracking-tight">
            System Performance &amp; Model Recommendations
          </h1>
        </div>
        <div className="flex items-center gap-2 flex-wrap">
          <Button variant="secondary" size="md" onClick={() => navigate('/history')}>
            <Layers className="w-3.5 h-3.5 text-text-muted" />
            <span>View All History</span>
          </Button>
          <Button variant="secondary" size="md" onClick={() => navigate('/catalogue')}>
            <BookOpen className="w-3.5 h-3.5 text-text-muted" />
            <span>Model Catalogue</span>
          </Button>
          <Button variant="primary" size="md" onClick={() => navigate('/playground')}>
            <Terminal className="w-3.5 h-3.5" />
            <span>Test AI in Playground</span>
          </Button>
        </div>
      </div>

      {error && (
        <div className="rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-xs text-rose-800">
          <strong>Backend Notice:</strong> {error}
        </div>
      )}

      {/* 5 Stitch Bento KPI Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-5 gap-4">
        <div className="rounded-lg bg-white border border-border-subtle p-4 shadow-sm flex flex-col justify-between">
          <div className="flex items-center justify-between">
            <span className="font-mono text-[10px] uppercase tracking-wider text-text-muted">
              Total Evaluations
            </span>
            <span className="w-6 h-6 rounded bg-sky-50 text-primary flex items-center justify-center">
              <Activity className="w-3.5 h-3.5" />
            </span>
          </div>
          <div className="mt-2 text-2xl font-bold font-mono tabular-nums text-text-heading">
            {data ? data.total_evaluations : '0'}
          </div>
          <div className="mt-3 pt-2 border-t border-border-subtle flex items-center justify-between gap-2 text-[11px]">
            <span className="text-text-muted truncate">{isPreviewMode ? 'Demo preview' : 'Supabase rows'}</span>
            <span className="font-mono text-primary font-semibold whitespace-nowrap">Tracked</span>
          </div>
        </div>

        <div className="rounded-lg bg-white border border-border-subtle p-4 shadow-sm flex flex-col justify-between">
          <div className="flex items-center justify-between">
            <span className="font-mono text-[10px] uppercase tracking-wider text-text-muted">
              Live Gemini Runs
            </span>
            <span className="w-6 h-6 rounded bg-emerald-50 text-state-verified flex items-center justify-center">
              <Sparkles className="w-3.5 h-3.5" />
            </span>
          </div>
          <div className="mt-2 text-2xl font-bold font-mono tabular-nums text-text-heading">
            {data ? data.live_evaluations : '0'}
          </div>
          <div className="mt-3 pt-2 border-t border-border-subtle flex items-center justify-between text-[11px]">
            <span className="text-text-muted">Real API calls</span>
            <span className="font-mono text-state-verified font-semibold">
              {health?.gemini_configured ? 'Key Ready' : 'Key Unset'}
            </span>
          </div>
        </div>

        <div className="rounded-lg bg-white border border-border-subtle p-4 shadow-sm flex flex-col justify-between">
          <div className="flex items-center justify-between">
            <span className="font-mono text-[10px] uppercase tracking-wider text-text-muted">
              Sample Demo Runs
            </span>
            <span className="w-6 h-6 rounded bg-amber-50 text-state-risk flex items-center justify-center">
              <Database className="w-3.5 h-3.5" />
            </span>
          </div>
          <div className="mt-2 text-2xl font-bold font-mono tabular-nums text-text-heading">
            {data ? data.sample_evaluations : '0'}
          </div>
          <div className="mt-3 pt-2 border-t border-border-subtle flex items-center justify-between text-[11px]">
            <span className="text-text-muted">Zero-quota mode</span>
            <span className="font-mono text-state-risk font-semibold">Labelled</span>
          </div>
        </div>

        <div className="rounded-lg bg-white border border-border-subtle p-4 shadow-sm flex flex-col justify-between">
          <div className="flex items-center justify-between">
            <span className="font-mono text-[10px] uppercase tracking-wider text-text-muted">
              Avg Gemini Latency
            </span>
            <span className="w-6 h-6 rounded bg-cyan-50 text-accent-teal flex items-center justify-center">
              <Clock className="w-3.5 h-3.5" />
            </span>
          </div>
          <div className="mt-2 text-2xl font-bold font-mono tabular-nums text-text-heading whitespace-nowrap">
            {data?.avg_gemini_latency_ms != null ? `${data.avg_gemini_latency_ms} ms` : 'N/A'}
          </div>
          <div className="mt-3 pt-2 border-t border-border-subtle flex items-center justify-between text-[11px]">
            <span className="text-text-muted">Analyzer only</span>
            <span className="font-mono text-text-muted">
              {data?.avg_gemini_latency_ms != null ? 'Measured' : 'No live runs'}
            </span>
          </div>
        </div>

        <div className="rounded-lg bg-white border border-border-subtle p-4 shadow-sm flex flex-col justify-between">
          <div className="flex items-center justify-between">
            <span className="font-mono text-[10px] uppercase tracking-wider text-text-muted">
              Catalogue Models
            </span>
            <span className="w-6 h-6 rounded bg-sky-50 text-primary flex items-center justify-center">
              <Cpu className="w-3.5 h-3.5" />
            </span>
          </div>
          <div className="mt-2 text-2xl font-bold font-mono tabular-nums text-text-heading">
            {data ? `${data.catalogue_enabled_models} / ${data.catalogue_total_models}` : '0 / 0'}
          </div>
          <div className="mt-3 pt-2 border-t border-border-subtle">
            <div className="w-full h-1.5 rounded-full bg-surface-subtle overflow-hidden">
              <div
                className="h-full bg-state-verified rounded-full"
                style={{
                  width: data?.catalogue_total_models
                    ? `${Math.round((data.catalogue_enabled_models / data.catalogue_total_models) * 100)}%`
                    : '0%',
                }}
              />
            </div>
          </div>
        </div>
      </div>

      {/* 8-col + 4-col Stitch Analytics Split */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
        <div className="lg:col-span-8 rounded-lg bg-white border border-border-subtle p-5 shadow-sm">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 mb-4">
            <div>
              <div className="font-mono text-[10px] uppercase tracking-wider text-text-muted">
                Evaluation Telemetry
              </div>
              <h2 className="text-base font-semibold text-text-heading">
                {chartTab === 'models'
                  ? 'Recommended Model Win Volume'
                  : 'Query Category Breakdown'}
              </h2>
            </div>
            <div className="inline-flex rounded-lg bg-surface-subtle p-1 border border-border-subtle text-xs gap-1">
              <button
                type="button"
                onClick={() => setChartTab('models')}
                className={`px-3 py-1 rounded-md font-medium transition-all duration-150 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary/35 ${
                  chartTab === 'models'
                    ? 'bg-white text-text-heading font-semibold shadow-sm border border-border-subtle'
                    : 'text-text-muted hover:text-text-heading border border-transparent'
                }`}
              >
                Recommended Models
              </button>
              <button
                type="button"
                onClick={() => setChartTab('categories')}
                className={`px-3 py-1 rounded-md font-medium transition-all duration-150 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary/35 ${
                  chartTab === 'categories'
                    ? 'bg-white text-text-heading font-semibold shadow-sm border border-border-subtle'
                    : 'text-text-muted hover:text-text-heading border border-transparent'
                }`}
              >
                Query Categories
              </button>
            </div>
          </div>

          {activeChartData.length > 0 ? (
            <div className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart
                  data={activeChartData}
                  margin={{ top: 10, right: 16, left: -16, bottom: 16 }}
                >
                  <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                  <XAxis dataKey="label" tick={{ fontSize: 11, fill: '#64748B' }} />
                  <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: '#64748B' }} />
                  <Tooltip />
                  <Bar dataKey="count" radius={[4, 4, 0, 0]} maxBarSize={56}>
                    {activeChartData.map((_, idx) => (
                      <Cell key={idx} fill={CHART_COLORS[idx % CHART_COLORS.length]} />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <div className="h-64 flex items-center justify-center text-xs text-text-muted bg-canvas-bg rounded border border-dashed border-border-strong">
              No evaluation records yet. Run a query in AI Playground to populate live telemetry.
            </div>
          )}
        </div>

        {/* Right 4-col Donut Card matching Stitch Route Distribution */}
        <div className="lg:col-span-4 rounded-lg bg-white border border-border-subtle p-5 shadow-sm flex flex-col justify-between">
          <div>
            <div className="font-mono text-[10px] uppercase tracking-wider text-text-muted">
              Classification
            </div>
            <h2 className="text-base font-semibold text-text-heading">
              Recommendation Share
            </h2>
          </div>

          {data?.recommended_model_distribution?.length > 0 ? (
            <>
              <div className="relative h-44 flex items-center justify-center my-2">
                <ResponsiveContainer width="100%" height="100%">
                  <PieChart>
                    <Pie
                      data={data.recommended_model_distribution}
                      dataKey="count"
                      nameKey="label"
                      innerRadius={52}
                      outerRadius={74}
                      paddingAngle={3}
                    >
                      {data.recommended_model_distribution.map((_, idx) => (
                        <Cell key={idx} fill={CHART_COLORS[idx % CHART_COLORS.length]} />
                      ))}
                    </Pie>
                    <Tooltip />
                  </PieChart>
                </ResponsiveContainer>
                <div className="absolute inset-0 flex flex-col items-center justify-center pointer-events-none">
                  <span className="text-xl font-bold font-mono text-text-heading">
                    {totalDist}
                  </span>
                  <span className="font-mono text-[9px] uppercase text-text-muted">
                    EVALUATED
                  </span>
                </div>
              </div>

              <div className="space-y-2 pt-2 border-t border-border-subtle">
                {data.recommended_model_distribution.map((item, idx) => {
                  const pct = totalDist > 0 ? Math.round((item.count / totalDist) * 100) : 0
                  return (
                    <div key={item.label} className="flex items-center justify-between text-xs">
                      <div className="flex items-center gap-2 min-w-0">
                        <span
                          className="w-2.5 h-2.5 rounded-full flex-shrink-0"
                          style={{ backgroundColor: CHART_COLORS[idx % CHART_COLORS.length] }}
                        />
                        <span className="font-mono text-text-heading truncate">{item.label}</span>
                      </div>
                      <span className="font-mono font-semibold tabular-nums text-text-muted">
                        {pct}% ({item.count})
                      </span>
                    </div>
                  )
                })}
              </div>
            </>
          ) : (
            <div className="h-52 flex items-center justify-center text-xs text-text-muted">
              No distribution data yet.
            </div>
          )}
        </div>
      </div>

      {/* Recent Evaluations Table */}
      <div className="rounded-lg bg-white border border-border-subtle shadow-sm overflow-hidden">
        <div className="px-5 py-3.5 border-b border-border-subtle flex items-center justify-between">
          <div>
            <div className="flex items-center gap-2">
              <h2 className="text-sm font-semibold text-text-heading">Recent Evaluations</h2>
              <StatusBadge tone={isPreviewMode ? 'risk' : 'verified'}>
                {isPreviewMode ? 'Demo Preview' : 'Supabase Live'}
              </StatusBadge>
            </div>
            <p className="text-xs text-text-muted mt-0.5">
              Incoming prompts classified by Gemini (or Demo Sample) and ranked mathematically.
            </p>
          </div>
          <Button variant="secondary" size="sm" onClick={() => navigate('/history')}>
            Audit Log →
          </Button>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse">
            <thead>
              <tr className="bg-canvas-bg border-b border-border-subtle font-mono text-[10px] uppercase tracking-wider text-text-muted">
                <th className="py-2.5 px-4">Eval ID</th>
                <th className="py-2.5 px-4">User Query</th>
                <th className="py-2.5 px-4">Category</th>
                <th className="py-2.5 px-4">Recommended Model</th>
                <th className="py-2.5 px-4">Math Score</th>
                <th className="py-2.5 px-4">Source</th>
                <th className="py-2.5 px-4 text-right">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border-subtle text-xs">
              {data?.recent_evaluations?.length > 0 ? (
                data.recent_evaluations.map((row) => (
                  <tr key={row.evaluation_uid} className="hover:bg-canvas-bg transition-colors">
                    <td className="py-3 px-4 font-mono text-[11px] text-primary font-medium">
                      {row.evaluation_uid}
                    </td>
                    <td className="py-3 px-4 max-w-[220px] truncate font-medium text-text-heading">
                      {row.query_text}
                    </td>
                    <td className="py-3 px-4">
                      <span className="px-2 py-0.5 rounded bg-surface-subtle border border-border-subtle font-mono text-[11px]">
                        {row.category}
                      </span>
                    </td>
                    <td className="py-3 px-4 font-mono font-semibold text-text-heading">
                      {row.recommended_model_id || 'None'}
                    </td>
                    <td className="py-3 px-4 font-mono tabular-nums">
                      <div className="flex items-center gap-2">
                        <span className="font-semibold text-primary">
                          {row.recommended_score != null ? `${row.recommended_score}` : 'N/A'}
                        </span>
                        {row.recommended_score != null && (
                          <div className="w-16 h-1.5 rounded-full bg-surface-subtle overflow-hidden">
                            <div
                              className="h-full bg-primary rounded-full"
                              style={{ width: `${Math.min(100, row.recommended_score)}%` }}
                            />
                          </div>
                        )}
                      </div>
                    </td>
                    <td className="py-3 px-4">
                      <StatusBadge tone={row.is_sample_data ? 'risk' : 'active'}>
                        {row.is_sample_data ? 'Sample' : 'Live Gemini'}
                      </StatusBadge>
                    </td>
                    <td className="py-3 px-4 text-right">
                      <Button
                        variant="accent"
                        size="xs"
                        onClick={() => handleInspect(row.evaluation_uid)}
                      >
                        Inspect Math
                      </Button>
                    </td>
                  </tr>
                ))
              ) : (
                <tr>
                  <td colSpan={7} className="py-8 text-center text-xs text-text-muted">
                    No evaluations found yet.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Bottom 5-Card Subsystem Architecture Matrix matching Stitch */}
      <div className="rounded-lg bg-white border border-border-subtle p-4 shadow-sm space-y-3">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2 text-sm font-semibold text-text-heading">
            <ShieldCheck className="w-4 h-4 text-primary" />
            <span>Architecture Pipeline &amp; Subsystem Matrix</span>
          </div>
          <span className="font-mono text-[10px] px-2 py-0.5 rounded bg-emerald-50 text-emerald-700 border border-emerald-200 font-semibold">
            Evaluation-Only Architecture
          </span>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3 text-xs">
          {[
            {
              title: 'INPUT GUARD',
              name: 'Prompt Sanitizer',
              desc: 'Length & injection delimiters',
              stat: 'Active',
              ok: true,
            },
            {
              title: 'AI ANALYZER',
              name: 'Google Gemini API',
              desc: 'Structured JSON range predictions',
              stat: health?.gemini_configured ? 'Configured' : 'Demo Mode',
              ok: Boolean(health?.gemini_configured),
            },
            {
              title: 'MATH ENGINE',
              name: 'Python Ranker',
              desc: 'Normalization & dynamic weights',
              stat: 'Deterministic',
              ok: true,
            },
            {
              title: 'PERSISTENCE',
              name: 'Supabase PostgreSQL',
              desc: 'History, predictions & configs',
              stat: health?.database_connected ? 'Connected' : 'Unset (.env)',
              ok: Boolean(health?.database_connected),
            },
            {
              title: 'POLICY GUARD',
              name: 'Zero External Calls',
              desc: 'No GPT/Grok/Claude execution',
              stat: 'Enforced',
              ok: true,
            },
          ].map((card) => (
            <div
              key={card.title}
              className="p-3 rounded border border-border-subtle bg-canvas-bg space-y-1"
            >
              <div className="flex items-center justify-between font-mono text-[10px] text-text-muted">
                <span>{card.title}</span>
                <span
                  className={`w-2 h-2 rounded-full ${card.ok ? 'bg-emerald-500' : 'bg-amber-500'}`}
                />
              </div>
              <div className="font-semibold text-text-heading">{card.name}</div>
              <div className="text-[11px] text-text-muted">{card.desc}</div>
              <div className="pt-1 font-mono text-[10px] font-semibold text-primary">
                {card.stat}
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  )
}
