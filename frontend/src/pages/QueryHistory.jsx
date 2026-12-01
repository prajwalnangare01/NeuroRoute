import React, { useCallback, useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Calculator, GitBranch, Search } from 'lucide-react'
import { extractApiError, neurorouteApi } from '../api/client'
import { useEvaluation } from '../context/EvaluationContext'
import { StatusBadge } from '../components/StatusBadge'

export default function QueryHistory() {
  const navigate = useNavigate()
  const { selectEvaluationByUid } = useEvaluation()
  const [items, setItems] = useState([])
  const [total, setTotal] = useState(0)
  const [search, setSearch] = useState('')
  const [dataType, setDataType] = useState('all')
  const [difficulty, setDifficulty] = useState('all')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)

  const loadHistory = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const res = await neurorouteApi.getHistory({
        q: search || undefined,
        data_type: dataType,
        difficulty: difficulty === 'all' ? undefined : difficulty,
        limit: 50,
      })
      setItems(res.items || [])
      setTotal(res.total || 0)
    } catch (err) {
      setError(extractApiError(err))
    } finally {
      setLoading(false)
    }
  }, [search, dataType, difficulty])

  useEffect(() => {
    loadHistory()
  }, [loadHistory])

  const openIn = async (uid, path) => {
    await selectEvaluationByUid(uid)
    navigate(path)
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
        <div>
          <div className="font-mono text-[11px] uppercase tracking-wider text-text-muted">
            Supabase Persisted Logs
          </div>
          <h1 className="text-2xl font-bold text-text-heading tracking-tight">
            Query Evaluation History
          </h1>
        </div>
        <div className="font-mono text-xs bg-white border border-border-subtle px-3 py-1.5 rounded">
          Total Records: <strong>{total}</strong>
        </div>
      </div>

      {/* Filters */}
      <div className="rounded-lg bg-white border border-border-subtle p-4 flex flex-col md:flex-row gap-3 items-center">
        <div className="relative flex-1 w-full">
          <Search className="w-4 h-4 text-text-muted absolute left-3 top-2.5" />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search query text..."
            className="w-full pl-9 pr-3 py-1.5 rounded border border-border-strong text-xs text-text-heading focus:outline-none focus:border-primary"
          />
        </div>
        <select
          value={dataType}
          onChange={(e) => setDataType(e.target.value)}
          className="rounded border border-border-strong bg-white px-3 py-1.5 text-xs text-text-heading"
        >
          <option value="all">All Sources (Live + Sample)</option>
          <option value="live">Live Gemini Only</option>
          <option value="sample">Sample Demo Data Only</option>
        </select>
        <select
          value={difficulty}
          onChange={(e) => setDifficulty(e.target.value)}
          className="rounded border border-border-strong bg-white px-3 py-1.5 text-xs text-text-heading"
        >
          <option value="all">All Difficulties</option>
          <option value="easy">Easy</option>
          <option value="medium">Medium</option>
          <option value="hard">Hard</option>
        </select>
      </div>

      {error && (
        <div className="rounded border border-rose-200 bg-rose-50 px-4 py-3 text-xs text-rose-800">
          {error}
        </div>
      )}

      <div className="rounded-lg bg-white border border-border-subtle overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse">
            <thead>
              <tr className="bg-canvas-bg border-b border-border-subtle font-mono text-[11px] uppercase text-text-muted">
                <th className="py-2.5 px-4">ID</th>
                <th className="py-2.5 px-4">Query</th>
                <th className="py-2.5 px-4">Category / Difficulty</th>
                <th className="py-2.5 px-4">Priority</th>
                <th className="py-2.5 px-4">Recommended Model</th>
                <th className="py-2.5 px-4">Score</th>
                <th className="py-2.5 px-4">Data Source</th>
                <th className="py-2.5 px-4 text-right">Inspect</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border-subtle text-xs">
              {loading ? (
                <tr>
                  <td colSpan={8} className="py-8 text-center text-text-muted">
                    Loading evaluation history...
                  </td>
                </tr>
              ) : items.length === 0 ? (
                <tr>
                  <td colSpan={8} className="py-8 text-center text-text-muted">
                    No matching evaluations found.
                  </td>
                </tr>
              ) : (
                items.map((row) => (
                  <tr key={row.evaluation_uid} className="hover:bg-canvas-bg">
                    <td className="py-2.5 px-4 font-mono text-[11px] text-text-muted">
                      {row.evaluation_uid}
                    </td>
                    <td className="py-2.5 px-4 max-w-xs truncate font-medium text-text-heading">
                      {row.query_text}
                    </td>
                    <td className="py-2.5 px-4 font-mono">
                      {row.category} · <span className="capitalize">{row.difficulty}</span>
                    </td>
                    <td className="py-2.5 px-4 font-mono text-[11px]">{row.priority_mode}</td>
                    <td className="py-2.5 px-4 font-mono font-semibold text-primary">
                      {row.recommended_model_id || 'None'}
                    </td>
                    <td className="py-2.5 px-4 font-mono tabular-nums">
                      {row.recommended_score != null ? `${row.recommended_score}/100` : 'N/A'}
                    </td>
                    <td className="py-2.5 px-4">
                      <StatusBadge tone={row.is_sample_data ? 'risk' : 'active'}>
                        {row.is_sample_data ? 'Sample Data' : 'Live Gemini'}
                      </StatusBadge>
                    </td>
                    <td className="py-2.5 px-4 text-right">
                      <div className="inline-flex items-center gap-1.5">
                        <button
                          type="button"
                          onClick={() => openIn(row.evaluation_uid, '/decision-visualizer')}
                          title="Open in Decision Visualizer"
                          className="p-1.5 rounded border border-border-strong bg-white hover:bg-surface-subtle text-primary"
                        >
                          <Calculator className="w-3.5 h-3.5" />
                        </button>
                        <button
                          type="button"
                          onClick={() => openIn(row.evaluation_uid, '/route-visualizer')}
                          title="Open in Route Visualizer"
                          className="p-1.5 rounded border border-border-strong bg-white hover:bg-surface-subtle text-state-verified"
                        >
                          <GitBranch className="w-3.5 h-3.5" />
                        </button>
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  )
}
