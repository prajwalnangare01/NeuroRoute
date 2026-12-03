import React, { useEffect, useMemo, useState } from 'react'
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { Activity, Loader2, Play, Zap } from 'lucide-react'
import { extractApiError, neurorouteApi } from '../api/client'
import { Button } from '../components/Button'
import { StatusBadge } from '../components/StatusBadge'
import { useToast } from '../context/ToastContext'

export function BenchmarkPage() {
  const [latest, setLatest] = useState(null)
  const [loading, setLoading] = useState(true)
  const [running, setRunning] = useState(false)
  const toast = useToast()

  const loadBenchmarks = async () => {
    setLoading(true)
    try {
      const res = await neurorouteApi.listBenchmarks()
      setLatest(res.latest || null)
    } catch (err) {
      toast.error('Could not load benchmark runs', extractApiError(err))
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    loadBenchmarks()
  }, [])

  const handleRun = async (mode) => {
    setRunning(true)
    try {
      const res = await neurorouteApi.runBenchmark(mode)
      setLatest(res.run)
      toast.success(
        'Benchmark completed',
        `Mode: ${res.run.mode} • ${res.run.summary.latency_reduction_pct}% latency saved`
      )
    } catch (err) {
      toast.error('Benchmark run failed', extractApiError(err))
    } finally {
      setRunning(false)
    }
  }

  const chartData = useMemo(() => {
    if (!latest?.results) return []
    const byCase = {}
    for (const row of latest.results) {
      if (!byCase[row.case_id]) {
        byCase[row.case_id] = { case_id: row.case_id, difficulty: row.difficulty }
      }
      if (row.pipeline === 'fixed_heavy') {
        byCase[row.case_id].fixed_ms = row.latency_ms
      } else {
        byCase[row.case_id].adaptive_ms = row.latency_ms
      }
    }
    return Object.values(byCase)
  }, [latest])

  const summary = latest?.summary

  return (
    <div className="h-full overflow-y-auto px-4 py-5 sm:px-6 sm:py-8">
      <div className="mx-auto max-w-5xl space-y-5 sm:space-y-6">
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 border-b border-border-default pb-5">
          <div>
            <div className="flex items-center gap-2">
              <Activity className="h-5 w-5 text-primary flex-shrink-0" />
              <h1 className="text-lg sm:text-xl font-semibold text-text-heading">Fixed Pipeline vs Adaptive NeuroRoute</h1>
            </div>
            <p className="mt-1 text-xs sm:text-sm text-text-muted">
              Measures real latency, token count, USD cost, escalation rate, and pass rate across Easy, Moderate, and High-Risk test cases.
            </p>
          </div>

          <div className="flex flex-col sm:flex-row sm:flex-wrap items-stretch sm:items-center gap-2">
            <Button
              variant="secondary"
              onClick={() => handleRun('simulated_offline')}
              loading={running}
              className="w-full sm:w-auto"
            >
              <Zap className="h-4 w-4" />
              Run Offline Benchmark
            </Button>
            <Button onClick={() => handleRun('live')} loading={running} className="w-full sm:w-auto">
              <Play className="h-4 w-4" />
              Run Live API Benchmark
            </Button>
          </div>
        </div>

        {loading ? (
          <div className="flex items-center gap-2 py-12 text-xs text-text-muted">
            <Loader2 className="h-4 w-4 animate-spin text-primary" />
            Loading benchmark results...
          </div>
        ) : !latest ? (
          <div className="rounded-xl border border-border-default bg-white p-10 text-center space-y-3">
            <div className="text-sm font-medium text-text-heading">No benchmark suite has been executed yet.</div>
            <p className="text-xs text-text-muted max-w-md mx-auto">
              Run the Live API Benchmark (requires API keys in backend/.env) or Offline Architecture Benchmark to verify latency & cost gains over a fixed heavy pipeline.
            </p>
          </div>
        ) : (
          <>
            <div className="flex flex-wrap items-center gap-2">
              <StatusBadge tone={latest.mode === 'live' ? 'verified' : 'risk'}>
                Mode: {latest.mode === 'live' ? 'Live Provider APIs' : 'Simulated Offline Reference'}
              </StatusBadge>
              <span className="font-mono text-xs text-text-muted">Run #{latest.run_uid}</span>
            </div>

            {/* Summary KPI Cards */}
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 sm:gap-4">
              <div className="rounded-xl border border-border-default bg-white p-4 shadow-sm">
                <div className="font-mono text-[10px] uppercase tracking-wider text-text-muted">Latency Saved</div>
                <div className="mt-1 text-2xl font-semibold text-state-verified tabular-nums">
                  {summary.latency_reduction_pct}%
                </div>
                <div className="mt-1 font-mono text-[11px] text-text-muted">
                  {summary.avg_latency_adaptive_ms} ms vs {summary.avg_latency_fixed_ms} ms
                </div>
              </div>
              <div className="rounded-xl border border-border-default bg-white p-4 shadow-sm">
                <div className="font-mono text-[10px] uppercase tracking-wider text-text-muted">Cost Saved</div>
                <div className="mt-1 text-2xl font-semibold text-state-verified tabular-nums">
                  {summary.cost_reduction_pct}%
                </div>
                <div className="mt-1 font-mono text-[11px] text-text-muted break-words">
                  ${summary.total_cost_adaptive_usd.toFixed(6)} vs ${summary.total_cost_fixed_usd.toFixed(6)}
                </div>
              </div>
              <div className="rounded-xl border border-border-default bg-white p-4 shadow-sm">
                <div className="font-mono text-[10px] uppercase tracking-wider text-text-muted">Pass Rate</div>
                <div className="mt-1 text-2xl font-semibold text-text-heading tabular-nums">
                  {(summary.adaptive_pass_rate * 100).toFixed(0)}%
                </div>
                <div className="mt-1 font-mono text-[11px] text-text-muted">
                  Fixed baseline: {(summary.fixed_pass_rate * 100).toFixed(0)}%
                </div>
              </div>
              <div className="rounded-xl border border-border-default bg-white p-4 shadow-sm">
                <div className="font-mono text-[10px] uppercase tracking-wider text-text-muted">Early Stop / Escalation</div>
                <div className="mt-1 text-2xl font-semibold text-primary tabular-nums">
                  {(summary.early_stop_rate * 100).toFixed(0)}% / {(summary.escalation_rate * 100).toFixed(0)}%
                </div>
                <div className="mt-1 font-mono text-[11px] text-text-muted">
                  Tokens saved: {summary.token_reduction_pct}%
                </div>
              </div>
            </div>

            {/* Chart */}
            <div className="rounded-xl border border-border-default bg-white p-3.5 sm:p-5 shadow-sm">
              <h2 className="text-sm font-semibold text-text-heading mb-4">Latency Comparison by Test Case (ms)</h2>
              <div className="h-56 sm:h-64 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={chartData}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                    <XAxis dataKey="case_id" tick={{ fontSize: 11, fill: '#475569' }} />
                    <YAxis tick={{ fontSize: 11, fill: '#475569' }} />
                    <Tooltip />
                    <Legend wrapperStyle={{ fontSize: '12px' }} />
                    <Bar dataKey="fixed_ms" name="Fixed Heavy Pipeline (ms)" fill="#94A3B8" radius={[4, 4, 0, 0]} />
                    <Bar dataKey="adaptive_ms" name="Adaptive NeuroRoute (ms)" fill="#006194" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>

            {/* Mobile Per-case Cards */}
            <div className="space-y-3 md:hidden">
              {latest.results.map((r, idx) => (
                <div
                  key={`mobile-${r.case_id}-${r.pipeline}-${idx}`}
                  className={`rounded-xl border border-border-default p-3.5 shadow-sm space-y-2 text-xs ${
                    r.pipeline === 'adaptive_neuroroute' ? 'bg-sky-50/40' : 'bg-white'
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <div>
                      <span className="font-mono font-semibold text-text-heading">{r.case_id}</span>
                      <span className="ml-2 text-[10px] font-mono uppercase text-text-muted">{r.difficulty}</span>
                    </div>
                    <div className="flex items-center gap-1.5">
                      <StatusBadge tone={r.pipeline === 'adaptive_neuroroute' ? 'active' : 'neutral'} showPip={false}>
                        {r.pipeline === 'adaptive_neuroroute' ? 'Adaptive' : 'Fixed Heavy'}
                      </StatusBadge>
                      <StatusBadge tone={r.passed ? 'verified' : 'breach'} showPip={false}>
                        {r.passed ? 'Pass' : 'Fail'}
                      </StatusBadge>
                    </div>
                  </div>
                  <div className="font-medium text-text-heading">
                    {r.model_used}
                    {r.escalated && <span className="ml-1.5 text-[10px] text-state-risk">(escalated)</span>}
                  </div>
                  <div className="grid grid-cols-2 gap-2 pt-1 border-t border-border-default/70 font-mono text-[11px] text-text-muted tabular-nums">
                    <div>Latency: <span className="text-text-heading">{r.latency_ms} ms</span></div>
                    <div>Tokens: <span className="text-text-heading">{r.tokens_total}</span></div>
                    <div>Cost: <span className="text-text-heading">${Number(r.cost_usd || 0).toFixed(6)}</span></div>
                    <div>Conf: <span className="text-text-heading">{(r.confidence_score * 100).toFixed(0)}%</span></div>
                  </div>
                </div>
              ))}
            </div>

            {/* Desktop Per-case Table */}
            <div className="hidden md:block overflow-x-auto rounded-xl border border-border-default bg-white shadow-sm">
              <table className="w-full text-left text-xs">
                <thead className="bg-surface-subtle font-mono text-[10px] uppercase text-text-muted border-b border-border-default">
                  <tr>
                    <th className="px-4 py-3">Case</th>
                    <th className="px-4 py-3">Pipeline</th>
                    <th className="px-4 py-3">Model Executed</th>
                    <th className="px-4 py-3">Latency</th>
                    <th className="px-4 py-3">Tokens</th>
                    <th className="px-4 py-3">Cost (USD)</th>
                    <th className="px-4 py-3">Confidence</th>
                    <th className="px-4 py-3">Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border-default">
                  {latest.results.map((r, idx) => (
                    <tr
                      key={`${r.case_id}-${r.pipeline}-${idx}`}
                      className={r.pipeline === 'adaptive_neuroroute' ? 'bg-sky-50/40' : 'bg-white'}
                    >
                      <td className="px-4 py-2.5 font-mono text-text-heading">
                        {r.case_id}
                        <div className="text-[10px] text-text-muted">{r.difficulty}</div>
                      </td>
                      <td className="px-4 py-2.5">
                        <StatusBadge tone={r.pipeline === 'adaptive_neuroroute' ? 'active' : 'neutral'} showPip={false}>
                          {r.pipeline === 'adaptive_neuroroute' ? 'Adaptive' : 'Fixed Heavy'}
                        </StatusBadge>
                      </td>
                      <td className="px-4 py-2.5 font-medium text-text-heading">
                        {r.model_used}
                        {r.escalated && <span className="ml-1.5 text-[10px] text-state-risk">(escalated)</span>}
                      </td>
                      <td className="px-4 py-2.5 font-mono tabular-nums">{r.latency_ms} ms</td>
                      <td className="px-4 py-2.5 font-mono tabular-nums">{r.tokens_total}</td>
                      <td className="px-4 py-2.5 font-mono tabular-nums">${Number(r.cost_usd || 0).toFixed(6)}</td>
                      <td className="px-4 py-2.5 font-mono tabular-nums">{(r.confidence_score * 100).toFixed(0)}%</td>
                      <td className="px-4 py-2.5">
                        <StatusBadge tone={r.passed ? 'verified' : 'breach'} showPip={false}>
                          {r.passed ? 'Pass' : 'Fail'}
                        </StatusBadge>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </>
        )}
      </div>
    </div>
  )
}
