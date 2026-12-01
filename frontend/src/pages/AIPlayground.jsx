import React, { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { AlertCircle, Award, Calculator, GitBranch, Scale, Sparkles } from 'lucide-react'
import { extractApiError, neurorouteApi } from '../api/client'
import { useEvaluation } from '../context/EvaluationContext'
import { useToast } from '../context/ToastContext'
import { Button } from '../components/Button'
import { EstimateBanner } from '../components/EstimateBanner'
import { StatusBadge } from '../components/StatusBadge'

const SAMPLE_PROMPTS = [
  {
    label: 'CS Concepts',
    difficulty: 'Easy',
    badgeClass: 'bg-emerald-50 text-emerald-700 border-emerald-200',
    text: 'What is recursion in computer science, and when should iteration be preferred instead?',
  },
  {
    label: 'REST vs GraphQL',
    difficulty: 'Easy',
    badgeClass: 'bg-emerald-50 text-emerald-700 border-emerald-200',
    text: 'Summarize the main advantages and trade-offs of REST APIs versus GraphQL in 4 concise bullet points.',
  },
  {
    label: 'Java Algorithm',
    difficulty: 'Medium',
    badgeClass: 'bg-sky-50 text-sky-700 border-sky-200',
    text: 'Write a Java program to find the longest palindromic substring and explain its time complexity.',
  },
  {
    label: 'Linear Algebra',
    difficulty: 'Medium',
    badgeClass: 'bg-sky-50 text-sky-700 border-sky-200',
    text: 'Solve the system of linear equations 3x + 2y - z = 1, 2x - 2y + 4z = -2, -x + 0.5y - z = 0 step by step.',
  },
  {
    label: 'Financial JSON',
    difficulty: 'Hard',
    badgeClass: 'bg-amber-50 text-amber-800 border-amber-200',
    text: 'Analyze the quarterly revenue figures ($1.24M Q1, $1.18M Q2, $1.41M Q3, $1.62M Q4), compute QoQ percentage changes, identify the inflection point, and output a structured JSON summary.',
  },
  {
    label: 'Distributed Systems',
    difficulty: 'Hardest',
    badgeClass: 'bg-rose-50 text-rose-800 border-rose-200',
    text: 'Design an idempotent webhook processor handling out-of-order delivery, network partitions, and exactly-once ledger updates across two distributed microservices, and prove where race conditions could still occur.',
  },
]

const PRIORITIES = [
  { value: 'best_overall', label: 'Best Overall' },
  { value: 'best_quality', label: 'Best Quality' },
  { value: 'fastest_response', label: 'Fastest Response' },
  { value: 'lowest_cost', label: 'Lowest Cost' },
]

export default function AIPlayground() {
  const navigate = useNavigate()
  const { health, activeEvaluation, setActiveEvaluation } = useEvaluation()
  const toast = useToast()
  const [queryText, setQueryText] = useState(SAMPLE_PROMPTS[0].text)
  const [documentExcerpt, setDocumentExcerpt] = useState('')
  const [showDocInput, setShowDocInput] = useState(false)
  const [priorityMode, setPriorityMode] = useState('best_overall')
  const [useDemoSample, setUseDemoSample] = useState(!health?.gemini_configured)
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState(null)

  useEffect(() => {
    if (health && !health.gemini_configured) {
      setUseDemoSample(true)
    }
  }, [health])

  const runEvaluation = async (selectedPriority = priorityMode) => {
    setError(null)
    if (!queryText.trim()) {
      const msg = 'Please enter a query before evaluating.'
      setError(msg)
      toast.warning('Query Required', msg)
      return
    }
    setSubmitting(true)
    try {
      const dbConnected = Boolean(health?.database_connected)
      const payload = {
        query_text: queryText,
        document_excerpt: documentExcerpt,
        priority_mode: selectedPriority,
        use_demo_sample: useDemoSample,
      }
      const result =
        !dbConnected && useDemoSample
          ? await neurorouteApi.previewEvaluate(payload)
          : await neurorouteApi.evaluateQuery(payload)
      setActiveEvaluation(result)
      const winner = result?.ranking?.recommended_model_id || 'No Eligible Model'
      const score =
        result?.ranking?.recommended_score != null ? ` (${result.ranking.recommended_score}/100)` : ''
      toast.success(
        result?.is_sample_data ? 'Demo Evaluation Complete' : 'Gemini Evaluation Complete',
        `Recommended: ${winner}${score}`
      )
    } catch (err) {
      const msg = extractApiError(err)
      setError(msg)
      toast.error('Evaluation Failed', msg)
    } finally {
      setSubmitting(false)
    }
  }

  const handleSubmit = async (e) => {
    e.preventDefault()
    await runEvaluation(priorityMode)
  }

  const handlePrioritySelect = (nextPriority) => {
    if (nextPriority === priorityMode) return
    setPriorityMode(nextPriority)
    if (!submitting) {
      runEvaluation(nextPriority)
    }
  }

  const evalData = activeEvaluation

  return (
    <div className="space-y-5">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
        <div>
          <div className="font-mono text-[11px] uppercase tracking-wider text-text-muted">
            Interactive Evaluation Console
          </div>
          <h1 className="text-2xl font-bold text-text-heading tracking-tight">
            AI Playground &amp; Model Recommender
          </h1>
        </div>
        <div className="flex items-center gap-2">
          <StatusBadge tone={health?.gemini_configured ? 'verified' : 'risk'}>
            {health?.gemini_configured ? 'Live Gemini Ready' : 'Demo Mode Ready (₹0)'}
          </StatusBadge>
        </div>
      </div>

      {/* Command Input Card */}
      <form
        onSubmit={handleSubmit}
        className="rounded-lg bg-white border border-border-subtle p-5 shadow-sm space-y-4"
      >
        <div className="space-y-2">
          <div className="flex items-center justify-between flex-wrap gap-2">
            <label className="font-mono text-[11px] font-semibold text-text-heading uppercase tracking-wider">
              General-Purpose User Query
            </label>
            <span className="font-mono text-[10px] text-text-muted uppercase">
              Test Presets: Easy → Hardest
            </span>
          </div>
          <div className="flex flex-wrap items-center gap-1.5">
            {SAMPLE_PROMPTS.map((p) => {
              const isSelected = queryText.trim() === p.text.trim()
              return (
                <button
                  key={p.label}
                  type="button"
                  onClick={() => {
                    setError(null)
                    setQueryText(p.text)
                  }}
                  className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md border text-[11px] font-medium transition-all duration-150 active:scale-[0.98] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary/35 ${
                    isSelected
                      ? 'bg-sky-50 border-primary text-primary font-semibold shadow-sm ring-1 ring-primary/20'
                      : 'bg-white hover:bg-slate-50 border-border-subtle hover:border-border-strong text-text-heading shadow-[0_1px_1px_rgba(15,23,42,0.03)]'
                  }`}
                >
                  <span
                    className={`font-mono text-[9px] uppercase px-1.5 py-0.5 rounded border font-semibold ${p.badgeClass}`}
                  >
                    {p.difficulty}
                  </span>
                  <span>{p.label}</span>
                </button>
              )
            })}
          </div>
        </div>

        <textarea
          rows={3}
          value={queryText}
          onChange={(e) => setQueryText(e.target.value)}
          placeholder="Enter any query (programming, math, reasoning, document analysis, writing...)"
          className="w-full rounded-lg border border-border-strong bg-white px-3.5 py-2.5 text-sm text-text-heading focus:outline-none focus:border-primary focus:ring-1 focus:ring-primary"
        />

        <div className="flex items-center justify-between">
          <Button
            variant="ghost"
            size="xs"
            onClick={() => setShowDocInput((v) => !v)}
            className="!px-2 text-primary hover:text-primary hover:bg-sky-50/70"
          >
            {showDocInput ? '− Hide optional document excerpt' : '+ Attach document excerpt (optional)'}
          </Button>
          <span className="font-mono text-[11px] text-text-muted">
            {queryText.length} chars
          </span>
        </div>

        {showDocInput && (
          <textarea
            rows={2}
            value={documentExcerpt}
            onChange={(e) => setDocumentExcerpt(e.target.value)}
            placeholder="Paste optional text/data excerpt for Gemini to factor into complexity and capability requirements..."
            className="w-full rounded border border-border-subtle bg-canvas-bg px-3 py-2 text-xs text-text-body focus:outline-none focus:border-primary"
          />
        )}

        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4 pt-2 border-t border-border-subtle">
          {/* Segmented Priority Selector */}
          <div className="space-y-1.5">
            <div className="font-mono text-[10px] uppercase text-text-muted">
              Mathematical Priority Policy
            </div>
            <div className="inline-flex flex-wrap rounded-lg bg-surface-subtle p-1 border border-border-subtle gap-1">
              {PRIORITIES.map((p) => (
                <button
                  key={p.value}
                  type="button"
                  disabled={submitting}
                  onClick={() => handlePrioritySelect(p.value)}
                  className={`px-3 py-1.5 rounded-md text-xs font-medium transition-all duration-150 active:scale-[0.98] disabled:opacity-60 disabled:pointer-events-none focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary/35 ${
                    priorityMode === p.value
                      ? 'bg-white text-primary font-semibold shadow-sm border border-border-subtle'
                      : 'text-text-muted hover:text-text-heading border border-transparent'
                  }`}
                >
                  {p.label}
                </button>
              ))}
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-3">
            <label className="inline-flex items-center gap-2 px-3 py-2 rounded-lg border border-border-subtle bg-canvas-bg cursor-pointer text-xs">
              <input
                type="checkbox"
                checked={useDemoSample}
                onChange={(e) => setUseDemoSample(e.target.checked)}
                className="rounded border-border-strong text-primary focus:ring-primary"
              />
              <div>
                <span className="font-semibold text-text-heading">Demo Mode</span>
                <span className="text-text-muted ml-1.5">(Sample predictions)</span>
              </div>
            </label>

            <Button type="submit" variant="primary" size="lg" loading={submitting}>
              {!submitting && <Sparkles className="w-4 h-4" />}
              <span>{submitting ? 'Evaluating & Ranking...' : 'Analyze & Recommend Model'}</span>
            </Button>
          </div>
        </div>

        {error && (
          <div className="rounded border border-rose-200 bg-rose-50 px-3.5 py-2.5 flex items-start gap-2 text-xs text-rose-800">
            <AlertCircle className="w-4 h-4 flex-shrink-0 mt-0.5" />
            <div>{error}</div>
          </div>
        )}
      </form>

      {/* Evaluation Output */}
      {evalData && (
        <div className="space-y-4">
          <EstimateBanner evaluation={evalData} />

          <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
            {/* Hero Recommendation Card */}
            <div className="lg:col-span-5 rounded-lg bg-white border border-border-strong p-5 shadow-sm space-y-3.5">
              <div className="flex items-center justify-between">
                <span className="font-mono text-[11px] uppercase tracking-wider text-state-verified font-bold flex items-center gap-1.5">
                  <Award className="w-4 h-4" /> #1 Mathematical Recommendation
                </span>
                <span className="font-mono text-xs px-2.5 py-0.5 rounded bg-emerald-50 text-emerald-800 border border-emerald-200 font-bold">
                  {evalData.ranking.recommended_score ?? 'N/A'} / 100
                </span>
              </div>

              <div>
                <div className="text-2xl font-bold text-text-heading font-mono">
                  {evalData.ranking.recommended_model_id || 'Pending calibration'}
                </div>
                {evalData.ranking.recommended_score != null && (
                  <div className="mt-2 w-full h-2 rounded-full bg-surface-subtle overflow-hidden">
                    <div
                      className="h-full bg-primary rounded-full transition-all"
                      style={{ width: `${Math.min(100, evalData.ranking.recommended_score)}%` }}
                    />
                  </div>
                )}
              </div>

              <p className="text-xs text-text-body leading-relaxed">
                {evalData.ranking.selection_reason}
              </p>

              <div className="p-2.5 rounded bg-canvas-bg border border-border-subtle font-mono text-[11px] text-primary">
                {evalData.ranking.formula_summary}
              </div>

              <div className="flex flex-wrap gap-2 pt-1">
                <Button
                  variant="secondary"
                  size="sm"
                  onClick={() => navigate('/decision-visualizer')}
                >
                  <Calculator className="w-3.5 h-3.5 text-primary" /> Math Breakdown
                </Button>
                <Button variant="secondary" size="sm" onClick={() => navigate('/comparison')}>
                  <Scale className="w-3.5 h-3.5 text-accent-teal" /> Compare Models
                </Button>
                <Button
                  variant="secondary"
                  size="sm"
                  onClick={() => navigate('/route-visualizer')}
                >
                  <GitBranch className="w-3.5 h-3.5 text-state-verified" /> Pipeline Graph
                </Button>
              </div>
            </div>

            {/* Query Classification Card */}
            <div className="lg:col-span-7 rounded-lg bg-white border border-border-subtle p-5 shadow-sm space-y-3.5">
              <div className="flex items-center justify-between flex-wrap gap-2">
                <h2 className="text-sm font-semibold text-text-heading">
                  Query Classification ({evalData.analyzer_model})
                </h2>
                {evalData.gemini_latency_ms != null && (
                  <span className="font-mono text-[11px] px-2 py-0.5 rounded bg-sky-50 text-sky-800 border border-sky-200">
                    Gemini Call: {evalData.gemini_latency_ms} ms
                    {evalData.gemini_input_tokens != null
                      ? ` · ${evalData.gemini_input_tokens}/${evalData.gemini_output_tokens} tok`
                      : ''}
                  </span>
                )}
              </div>

              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                <div className="p-3 rounded bg-canvas-bg border border-border-subtle">
                  <div className="font-mono text-[10px] uppercase text-text-muted">Category</div>
                  <div className="font-mono text-xs font-bold text-text-heading mt-1">
                    {evalData.query_analysis.category}
                  </div>
                </div>
                <div className="p-3 rounded bg-canvas-bg border border-border-subtle">
                  <div className="font-mono text-[10px] uppercase text-text-muted">Subcategory</div>
                  <div className="font-mono text-xs font-semibold text-text-heading mt-1 truncate">
                    {evalData.query_analysis.subcategory}
                  </div>
                </div>
                <div className="p-3 rounded bg-canvas-bg border border-border-subtle">
                  <div className="font-mono text-[10px] uppercase text-text-muted">Difficulty</div>
                  <div className="font-mono text-xs font-bold capitalize text-text-heading mt-1">
                    {evalData.query_analysis.difficulty}
                  </div>
                </div>
                <div className="p-3 rounded bg-canvas-bg border border-border-subtle">
                  <div className="font-mono text-[10px] uppercase text-text-muted">Complexity</div>
                  <div className="font-mono text-xs font-bold tabular-nums text-primary mt-1">
                    {evalData.query_analysis.complexity_score} / 1.0
                  </div>
                </div>
              </div>

              <div>
                <div className="font-mono text-[10px] uppercase text-text-muted mb-1.5">
                  Required Capabilities Extracted
                </div>
                <div className="flex flex-wrap gap-1.5">
                  {evalData.query_analysis.required_capabilities.map((cap) => (
                    <span
                      key={cap}
                      className="px-2 py-0.5 rounded bg-sky-50 text-sky-800 border border-sky-200 font-mono text-[11px]"
                    >
                      {cap}
                    </span>
                  ))}
                </div>
              </div>

              <div className="p-3 rounded bg-canvas-bg border border-border-subtle text-xs text-text-muted">
                <strong className="text-text-heading">Confidence / Uncertainty:</strong>{' '}
                {evalData.query_analysis.confidence_or_uncertainty}
              </div>
            </div>
          </div>

          {/* Ranked Table */}
          <div className="rounded-lg bg-white border border-border-subtle shadow-sm overflow-hidden">
            <div className="px-5 py-3.5 border-b border-border-subtle flex items-center justify-between">
              <h2 className="text-sm font-semibold text-text-heading">
                Candidate Model Predictions &amp; Mathematical Ranking
              </h2>
              <span className="font-mono text-[11px] text-text-muted">
                Priority: {evalData.ranking.priority_mode}
              </span>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-left border-collapse">
                <thead>
                  <tr className="bg-canvas-bg border-b border-border-subtle font-mono text-[10px] uppercase tracking-wider text-text-muted">
                    <th className="py-2.5 px-4">Rank</th>
                    <th className="py-2.5 px-4">Candidate Model</th>
                    <th className="py-2.5 px-4">Suitability Range (Est.)</th>
                    <th className="py-2.5 px-4">Latency Range (Est.)</th>
                    <th className="py-2.5 px-4">Cost Range (Est.)</th>
                    <th className="py-2.5 px-4">Compatibility</th>
                    <th className="py-2.5 px-4">Final Score</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border-subtle text-xs">
                  {evalData.ranking.ranked_models.map((m) => (
                    <tr
                      key={m.model_id}
                      className={m.rank === 1 ? 'bg-sky-50/40 border-l-2 border-primary' : 'hover:bg-canvas-bg'}
                    >
                      <td className="py-3 px-4 font-mono font-bold">
                        {m.rank != null ? `#${m.rank}` : '—'}
                      </td>
                      <td className="py-3 px-4">
                        <div className="font-semibold text-text-heading">{m.display_name}</div>
                        <div className="font-mono text-[10px] text-text-muted">{m.provider_name}</div>
                      </td>
                      <td className="py-3 px-4 font-mono tabular-nums">
                        {m.suitability_min != null
                          ? `${m.suitability_min}–${m.suitability_max}`
                          : 'Not available'}
                      </td>
                      <td className="py-3 px-4 font-mono tabular-nums">
                        {m.predicted_latency_min_s != null
                          ? `${m.predicted_latency_min_s}–${m.predicted_latency_max_s}s`
                          : 'Not available'}
                      </td>
                      <td className="py-3 px-4 font-mono tabular-nums">
                        {m.estimated_cost_min != null
                          ? `$${m.estimated_cost_min}–$${m.estimated_cost_max}`
                          : 'Not available'}
                      </td>
                      <td className="py-3 px-4">
                        <StatusBadge tone={m.is_compatible ? 'verified' : 'breach'}>
                          {m.is_compatible ? 'Eligible' : 'Incompatible'}
                        </StatusBadge>
                      </td>
                      <td className="py-3 px-4 font-mono font-bold tabular-nums text-primary">
                        {m.calibration_status === 'pending_calibration' ? (
                          <span className="text-amber-700 font-semibold">Pending calibration</span>
                        ) : (
                          <div className="flex items-center gap-2">
                            <span>{m.final_score != null ? `${m.final_score}` : 'N/A'}</span>
                            {m.final_score != null && (
                              <div className="w-16 h-1.5 rounded-full bg-surface-subtle overflow-hidden">
                                <div
                                  className="h-full bg-primary rounded-full"
                                  style={{ width: `${Math.min(100, m.final_score)}%` }}
                                />
                              </div>
                            )}
                          </div>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
