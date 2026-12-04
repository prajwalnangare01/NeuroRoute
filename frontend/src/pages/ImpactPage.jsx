import React, { useCallback, useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { BarChart3, Clock, Coins, Database, Info, Loader2, RefreshCw, ShieldCheck, Zap } from 'lucide-react'
import { extractApiError, neurorouteApi } from '../api/client'
import { Button } from '../components/Button'
import { StatusBadge } from '../components/StatusBadge'
import { useToast } from '../context/ToastContext'

const TIER_COLORS = {
  cache: '#059669',
  small: '#0EA5E9',
  medium: '#006194',
  large: '#64748B',
}

function formatDurationMs(ms) {
  const val = Number(ms || 0)
  if (val >= 60000) return `${(val / 60000).toFixed(1)} min`
  if (val >= 1000) return `${(val / 1000).toFixed(2)} s`
  return `${Math.round(val)} ms`
}

function formatUsd(usd) {
  const val = Number(usd || 0)
  if (val === 0) return '$0.0000'
  if (val < 0.01) return `$${val.toFixed(6)}`
  return `$${val.toFixed(4)}`
}

const IMPACT_CACHE_KEY = 'neuroroute_impact_cache'

function readImpactCache() {
  try {
    const raw = localStorage.getItem(IMPACT_CACHE_KEY)
    return raw ? JSON.parse(raw) : null
  } catch {
    return null
  }
}

export function ImpactPage() {
  const [data, setData] = useState(() => readImpactCache())
  const [loading, setLoading] = useState(() => readImpactCache() === null)
  const [refreshing, setRefreshing] = useState(false)
  const navigate = useNavigate()
  const toast = useToast()

  const loadImpact = useCallback(
    async (silent = false) => {
      if (!silent && data === null) setLoading(true)
      else setRefreshing(true)
      try {
        const res = await neurorouteApi.getImpact()
        setData(res)
        try {
          localStorage.setItem(IMPACT_CACHE_KEY, JSON.stringify(res))
        } catch {
          // ignore storage limits
        }
      } catch (err) {
        toast.error('Could not load usage impact', extractApiError(err))
      } finally {
        setLoading(false)
        setRefreshing(false)
      }
    },
    [toast]
  )

  useEffect(() => {
    loadImpact(data !== null)
  }, [])

  const totals = data?.totals
  const methodology = data?.methodology

  return (
    <div className="h-full overflow-y-auto px-4 py-5 sm:px-6 sm:py-8">
      <div className="mx-auto max-w-5xl space-y-5 sm:space-y-6">
        {/* Page Header */}
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 border-b border-border-default pb-5">
          <div>
            <div className="flex items-center gap-2">
              <BarChart3 className="h-5 w-5 text-primary flex-shrink-0" />
              <h1 className="text-lg sm:text-xl font-semibold text-text-heading">Live Usage Impact & Savings</h1>
            </div>
            <p className="mt-1 text-xs sm:text-sm text-text-muted">
              Cumulative cost, latency, and compute saved across your real NeuroRoute conversations vs. an always-large model baseline.
            </p>
          </div>

          <Button
            variant="secondary"
            onClick={() => loadImpact(true)}
            loading={refreshing}
            className="w-full sm:w-auto"
          >
            <RefreshCw className="h-4 w-4" />
            Refresh Ledger
          </Button>
        </div>

        {loading ? (
          <div className="flex items-center gap-2 py-12 text-xs text-text-muted">
            <Loader2 className="h-4 w-4 animate-spin text-primary" />
            Aggregating cumulative telemetry...
          </div>
        ) : !totals || totals.total_queries === 0 ? (
          <div className="rounded-xl border border-border-default bg-white p-10 text-center space-y-3 shadow-sm">
            <div className="mx-auto flex h-10 w-10 items-center justify-center rounded-full bg-sky-50 text-primary">
              <BarChart3 className="h-5 w-5" />
            </div>
            <div className="text-sm font-medium text-text-heading">No recorded chat turns yet</div>
            <p className="text-xs text-text-muted max-w-md mx-auto">
              Send prompts in Chat (including multi-part prompts in NeuroRoute Plus or repeat queries that trigger the Prompt Cache) to track real cumulative savings here.
            </p>
            <div className="pt-1">
              <Button onClick={() => navigate('/')}>Go to Chat</Button>
            </div>
          </div>
        ) : (
          <>
            {/* Status strip */}
            <div className="flex flex-wrap items-center gap-2">
              <StatusBadge tone="verified">
                {totals.total_queries} Queries • {totals.total_sessions} Sessions
              </StatusBadge>
              <StatusBadge tone="active">
                Baseline: {methodology.baseline_model_name}
              </StatusBadge>
              {totals.plus_parallel_count > 0 && (
                <StatusBadge tone="neutral" showPip={false}>
                  {totals.plus_parallel_count} Plus Parallel Turns
                </StatusBadge>
              )}
              {totals.cache_hits > 0 && (
                <StatusBadge tone="verified" showPip={false}>
                  {totals.cache_hits} Prompt Cache Hits ($0)
                </StatusBadge>
              )}
            </div>

            {/* 4 Hero KPI Cards */}
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 sm:gap-4">
              <div className="rounded-xl border border-border-default bg-white p-4 shadow-sm">
                <div className="flex items-center justify-between font-mono text-[10px] uppercase tracking-wider text-text-muted">
                  <span>Est. Cost Saved</span>
                  <Coins className="h-3.5 w-3.5 text-state-verified" />
                </div>
                <div className="mt-1 flex items-baseline gap-2">
                  <span className="text-2xl font-semibold text-state-verified tabular-nums">
                    {formatUsd(totals.estimated_cost_saved_usd)}
                  </span>
                  <span className="font-mono text-xs font-medium text-state-verified">
                    ({totals.cost_saved_pct}%)
                  </span>
                </div>
                <div className="mt-1 font-mono text-[11px] text-text-muted">
                  Spent {formatUsd(totals.actual_cost_usd)} vs est. {formatUsd(totals.estimated_baseline_cost_usd)}
                </div>
              </div>

              <div className="rounded-xl border border-border-default bg-white p-4 shadow-sm">
                <div className="flex items-center justify-between font-mono text-[10px] uppercase tracking-wider text-text-muted">
                  <span>Est. Time Saved</span>
                  <Clock className="h-3.5 w-3.5 text-state-verified" />
                </div>
                <div className="mt-1 flex items-baseline gap-2">
                  <span className="text-2xl font-semibold text-state-verified tabular-nums">
                    {formatDurationMs(totals.estimated_time_saved_ms)}
                  </span>
                  <span className="font-mono text-xs font-medium text-state-verified">
                    ({totals.time_saved_pct}%)
                  </span>
                </div>
                <div className="mt-1 font-mono text-[11px] text-text-muted">
                  Avg turn: {Math.round(totals.avg_latency_ms)} ms • {totals.total_tokens.toLocaleString()} tokens
                </div>
              </div>

              <div className="rounded-xl border border-border-default bg-white p-4 shadow-sm">
                <div className="flex items-center justify-between font-mono text-[10px] uppercase tracking-wider text-text-muted">
                  <span>Fast-Tier & Cache Offload</span>
                  <Zap className="h-3.5 w-3.5 text-primary" />
                </div>
                <div className="mt-1 text-2xl font-semibold text-text-heading tabular-nums">
                  {totals.fast_tier_offload_pct}%
                </div>
                <div className="mt-1 font-mono text-[11px] text-text-muted">
                  Cache hits: {totals.cache_hits} ({totals.cache_entry_count} cached entries)
                </div>
              </div>

              <div className="rounded-xl border border-border-default bg-white p-4 shadow-sm">
                <div className="flex items-center justify-between font-mono text-[10px] uppercase tracking-wider text-text-muted">
                  <span>Verifier Calls Avoided</span>
                  <ShieldCheck className="h-3.5 w-3.5 text-primary" />
                </div>
                <div className="mt-1 text-2xl font-semibold text-primary tabular-nums">
                  {totals.early_stop_rate_pct}%
                </div>
                <div className="mt-1 font-mono text-[11px] text-text-muted">
                  {totals.early_stopped_count} early stops • {totals.escalated_count} escalated • {totals.avg_confidence_pct}% conf
                </div>
              </div>
            </div>

            {/* Visual Charts */}
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
              <div className="rounded-xl border border-border-default bg-white p-4 sm:p-5 shadow-sm">
                <div className="mb-3 flex items-center justify-between">
                  <h2 className="text-sm font-semibold text-text-heading">Routing Distribution by Compute Tier</h2>
                  <span className="font-mono text-[10px] uppercase text-text-muted">Measured turns</span>
                </div>
                <div className="h-56 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={data.tier_breakdown}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                      <XAxis dataKey="label" tick={{ fontSize: 11, fill: '#475569' }} />
                      <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: '#475569' }} />
                      <Tooltip
                        formatter={(value, name) =>
                          name === 'count' ? [`${value} queries`, 'Queries'] : [value, name]
                        }
                      />
                      <Bar dataKey="count" name="Queries" radius={[4, 4, 0, 0]}>
                        {data.tier_breakdown.map((entry) => (
                          <Cell key={entry.key} fill={TIER_COLORS[entry.key] || '#006194'} />
                        ))}
                      </Bar>
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </div>

              <div className="rounded-xl border border-border-default bg-white p-4 sm:p-5 shadow-sm">
                <div className="mb-3 flex items-center justify-between">
                  <h2 className="text-sm font-semibold text-text-heading">Cumulative Cost Saved Across Turns (USD)</h2>
                  <span className="font-mono text-[10px] uppercase text-text-muted">Last {data.timeline.length} turns</span>
                </div>
                <div className="h-56 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <AreaChart data={data.timeline}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                      <XAxis dataKey="turn" tick={{ fontSize: 11, fill: '#475569' }} />
                      <YAxis
                        tick={{ fontSize: 10, fill: '#475569' }}
                        tickFormatter={(v) => `$${Number(v).toFixed(4)}`}
                      />
                      <Tooltip
                        formatter={(value) => [`$${Number(value).toFixed(6)}`, 'Cumulative Saved']}
                      />
                      <Area
                        type="monotone"
                        dataKey="cumulative_cost_saved_usd"
                        stroke="#059669"
                        fill="#D1FAE5"
                        strokeWidth={2}
                      />
                    </AreaChart>
                  </ResponsiveContainer>
                </div>
              </div>
            </div>

            {/* Model Execution Breakdown */}
            <div className="rounded-xl border border-border-default bg-white p-4 sm:p-5 shadow-sm space-y-3">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <Database className="h-4 w-4 text-primary" />
                  <h2 className="text-sm font-semibold text-text-heading">Measured Execution by Model</h2>
                </div>
                <span className="font-mono text-[10px] uppercase text-text-muted">
                  {data.model_breakdown.length} models used
                </span>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
                {data.model_breakdown.map((m) => (
                  <div
                    key={`${m.model_name}-${m.tier}`}
                    className="rounded-lg border border-border-default bg-surface-subtle/60 p-3 text-xs space-y-1.5"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-semibold text-text-heading truncate">{m.model_name}</span>
                      <StatusBadge
                        tone={m.tier === 'cache' || m.tier === 'small' ? 'verified' : m.tier === 'medium' ? 'active' : 'neutral'}
                        showPip={false}
                      >
                        {m.tier}
                      </StatusBadge>
                    </div>
                    <div className="flex items-center justify-between font-mono text-[11px] text-text-muted tabular-nums">
                      <span>{m.runs} runs</span>
                      <span>{m.avg_latency_ms} ms avg</span>
                      <span>{formatUsd(m.actual_cost_usd)}</span>
                    </div>
                  </div>
                ))}
              </div>
            </div>

            {/* Recent Queries Ledger */}
            <div className="space-y-2.5">
              <div className="flex items-center justify-between">
                <h2 className="text-sm font-semibold text-text-heading">Recent Query Savings Ledger</h2>
                <span className="font-mono text-[10px] uppercase text-text-muted">
                  Latest {data.recent_queries.length} turns
                </span>
              </div>

              {/* Mobile cards */}
              <div className="space-y-2.5 md:hidden">
                {data.recent_queries.map((q) => (
                  <div
                    key={`mobile-impact-${q.message_id}`}
                    className="rounded-xl border border-border-default bg-white p-3.5 shadow-sm space-y-2 text-xs"
                  >
                    <div className="font-medium text-text-heading line-clamp-2">{q.query_preview}</div>
                    <div className="flex flex-wrap items-center gap-1.5">
                      <StatusBadge tone={q.cache_hit ? 'verified' : 'active'} showPip={false}>
                        {q.cache_hit ? 'Cache Hit' : `${q.model_used} (${q.tier_used})`}
                      </StatusBadge>
                      {q.plus_used && <StatusBadge tone="neutral" showPip={false}>Plus Parallel</StatusBadge>}
                      {q.escalated && <StatusBadge tone="risk" showPip={false}>Escalated</StatusBadge>}
                    </div>
                    <div className="grid grid-cols-2 gap-2 pt-1 border-t border-border-default/70 font-mono text-[11px] text-text-muted tabular-nums">
                      <div>Spent: <span className="text-text-heading">{formatUsd(q.actual_cost_usd)}</span></div>
                      <div>Saved: <span className="text-state-verified">{formatUsd(q.cost_saved_usd)}</span></div>
                      <div>Latency: <span className="text-text-heading">{q.actual_latency_ms} ms</span></div>
                      <div>Time saved: <span className="text-state-verified">{formatDurationMs(q.time_saved_ms)}</span></div>
                    </div>
                  </div>
                ))}
              </div>

              {/* Desktop table */}
              <div className="hidden md:block overflow-x-auto rounded-xl border border-border-default bg-white shadow-sm">
                <table className="w-full text-left text-xs">
                  <thead className="bg-surface-subtle font-mono text-[10px] uppercase text-text-muted border-b border-border-default">
                    <tr>
                      <th className="px-4 py-3">Query</th>
                      <th className="px-4 py-3">Routed Path</th>
                      <th className="px-4 py-3">Actual Cost</th>
                      <th className="px-4 py-3">Est. Cost Saved</th>
                      <th className="px-4 py-3">Actual Latency</th>
                      <th className="px-4 py-3">Est. Time Saved</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border-default">
                    {data.recent_queries.map((q) => (
                      <tr key={`impact-row-${q.message_id}`} className="hover:bg-surface-subtle/40">
                        <td className="px-4 py-2.5 max-w-xs truncate text-text-heading" title={q.query_preview}>
                          {q.query_preview}
                        </td>
                        <td className="px-4 py-2.5">
                          <div className="flex flex-wrap items-center gap-1.5">
                            <StatusBadge tone={q.cache_hit ? 'verified' : 'active'} showPip={false}>
                              {q.cache_hit ? 'Cache ($0)' : `${q.model_used} (${q.tier_used})`}
                            </StatusBadge>
                            {q.plus_used && <StatusBadge tone="neutral" showPip={false}>Plus</StatusBadge>}
                            {q.escalated && <StatusBadge tone="risk" showPip={false}>Escalated</StatusBadge>}
                          </div>
                        </td>
                        <td className="px-4 py-2.5 font-mono tabular-nums text-text-body">
                          {formatUsd(q.actual_cost_usd)}
                        </td>
                        <td className="px-4 py-2.5 font-mono tabular-nums font-medium text-state-verified">
                          +{formatUsd(q.cost_saved_usd)}
                        </td>
                        <td className="px-4 py-2.5 font-mono tabular-nums text-text-body">
                          {q.actual_latency_ms} ms
                        </td>
                        <td className="px-4 py-2.5 font-mono tabular-nums font-medium text-state-verified">
                          +{formatDurationMs(q.time_saved_ms)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>

            {/* Transparent Methodology Disclosure */}
            <div className="rounded-xl border border-border-default bg-surface-subtle/70 p-4 text-xs text-text-muted space-y-1.5">
              <div className="flex items-center gap-1.5 font-semibold text-text-heading">
                <Info className="h-3.5 w-3.5 text-primary" />
                Savings Methodology & Scope
              </div>
              <p>{methodology.cost_note}</p>
              <p>{methodology.latency_note}</p>
              <p className="font-mono text-[11px]">{methodology.scope_note}</p>
            </div>
          </>
        )}
      </div>
    </div>
  )
}
