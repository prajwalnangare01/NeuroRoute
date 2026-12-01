import React, { useCallback, useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Calculator, GitBranch, Search } from 'lucide-react'
import { extractApiError, neurorouteApi } from '../api/client'
import { useEvaluation } from '../context/EvaluationContext'
import { useToast } from '../context/ToastContext'
import { Button } from '../components/Button'
import { StatusBadge } from '../components/StatusBadge'

export default function QueryHistory() {
  const navigate = useNavigate()
  const { health, selectEvaluationByUid } = useEvaluation()
  const toast = useToast()
  const [items, setItems] = useState([])
  const [total, setTotal] = useState(0)
  const [isPreview, setIsPreview] = useState(false)
  const [search, setSearch] = useState('')
  const [dataType, setDataType] = useState('all')
  const [difficulty, setDifficulty] = useState('all')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)

  const loadHistory = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const currentHealth = health || (await neurorouteApi.getHealth())
      if (currentHealth?.database_connected) {
        const res = await neurorouteApi.getHistory({
          q: search || undefined,
          data_type: dataType,
          difficulty: difficulty === 'all' ? undefined : difficulty,
          limit: 50,
        })
        setItems(res.items || [])
        setTotal(res.total || 0)
        setIsPreview(false)
      } else {
        const preview = await neurorouteApi.previewOverview()
        let list = preview.recent_evaluations || []
        if (search.trim()) {
          list = list.filter((i) =>
            i.query_text.toLowerCase().includes(search.trim().toLowerCase())
          )
        }
        if (difficulty !== 'all') {
          list = list.filter((i) => i.difficulty === difficulty)
        }
        if (dataType === 'live') list = []
        setItems(list)
        setTotal(list.length)
        setIsPreview(true)
      }
    } catch (err) {
      const msg = extractApiError(err)
      setError(msg)
      toast.error('Failed to Load History', msg)
    } finally {
      setLoading(false)
    }
  }, [health, search, dataType, difficulty, toast])

  useEffect(() => {
    loadHistory()
  }, [loadHistory])

  const openIn = async (uid, path) => {
    try {
      await selectEvaluationByUid(uid)
      navigate(path)
    } catch {
      // Error toast already shown by EvaluationContext
    }
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
        <div>
          <div className="font-mono text-[11px] uppercase tracking-wider text-text-muted">
            {isPreview ? 'Demo Preview Log' : 'Supabase Persisted Audit Trail'}
          </div>
          <h1 className="text-2xl font-bold text-text-heading tracking-tight">
            Query Evaluation History
          </h1>
        </div>
        <div className="flex items-center gap-2">
          <StatusBadge tone={isPreview ? 'risk' : 'verified'}>
            {isPreview ? 'Preview Only (DB Unset)' : 'Supabase Connected'}
          </StatusBadge>
          <span className="font-mono text-xs bg-white border border-border-subtle px-3 py-1.5 rounded shadow-sm">
            Records: <strong>{total}</strong>
          </span>
        </div>
      </div>

      {/* Stitch-style Multi-Faceted Filter Bar */}
      <div className="rounded-lg bg-white border border-border-subtle p-4 shadow-sm space-y-3">
        <div className="flex flex-col md:flex-row gap-3 items-center">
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
          <div className="flex items-center gap-1.5 flex-wrap">
            {[
              { id: 'all', label: 'All Sources' },
              { id: 'live', label: 'Live Gemini' },
              { id: 'sample', label: 'Sample Data' },
            ].map((pill) => (
              <Button
                key={pill.id}
                variant={dataType === pill.id ? 'accent' : 'secondary'}
                size="sm"
                onClick={() => setDataType(pill.id)}
              >
                {pill.label}
              </Button>
            ))}
          </div>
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
      </div>

      {error && (
        <div className="rounded border border-rose-200 bg-rose-50 px-4 py-3 text-xs text-rose-800">
          {error}
        </div>
      )}

      <div className="rounded-lg bg-white border border-border-subtle shadow-sm overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse">
            <thead>
              <tr className="bg-canvas-bg border-b border-border-subtle font-mono text-[10px] uppercase tracking-wider text-text-muted">
                <th className="py-2.5 px-4">Eval ID</th>
                <th className="py-2.5 px-4">User Query</th>
                <th className="py-2.5 px-4">Classification</th>
                <th className="py-2.5 px-4">Priority</th>
                <th className="py-2.5 px-4">Recommended Model</th>
                <th className="py-2.5 px-4">Score</th>
                <th className="py-2.5 px-4">Source</th>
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
                  <tr key={row.evaluation_uid} className="hover:bg-canvas-bg transition-colors">
                    <td className="py-3 px-4 font-mono text-[11px] text-primary font-medium">
                      {row.evaluation_uid}
                    </td>
                    <td className="py-3 px-4 max-w-xs truncate font-medium text-text-heading">
                      {row.query_text}
                    </td>
                    <td className="py-3 px-4 font-mono text-[11px]">
                      {row.category} · <span className="capitalize">{row.difficulty}</span>
                    </td>
                    <td className="py-3 px-4 font-mono text-[11px]">{row.priority_mode}</td>
                    <td className="py-3 px-4 font-mono font-semibold text-text-heading">
                      {row.recommended_model_id || 'None'}
                    </td>
                    <td className="py-3 px-4 font-mono tabular-nums text-primary font-bold">
                      {row.recommended_score != null ? `${row.recommended_score}/100` : 'N/A'}
                    </td>
                    <td className="py-3 px-4">
                      <StatusBadge tone={row.is_sample_data ? 'risk' : 'active'}>
                        {row.is_sample_data ? 'Sample Data' : 'Live Gemini'}
                      </StatusBadge>
                    </td>
                    <td className="py-3 px-4 text-right">
                      <div className="inline-flex items-center gap-1.5">
                        <Button
                          variant="secondary"
                          size="iconSm"
                          onClick={() => openIn(row.evaluation_uid, '/decision-visualizer')}
                          title="Inspect Mathematical Decision"
                          aria-label="Inspect Mathematical Decision"
                          className="hover:!bg-sky-50 hover:!border-primary/40 text-primary"
                        >
                          <Calculator className="w-3.5 h-3.5" />
                        </Button>
                        <Button
                          variant="secondary"
                          size="iconSm"
                          onClick={() => openIn(row.evaluation_uid, '/route-visualizer')}
                          title="Inspect Pipeline Route"
                          aria-label="Inspect Pipeline Route"
                          className="hover:!bg-emerald-50 hover:!border-emerald-300 text-state-verified"
                        >
                          <GitBranch className="w-3.5 h-3.5" />
                        </Button>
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
