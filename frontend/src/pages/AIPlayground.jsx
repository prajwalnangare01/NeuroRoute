import React, { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { AlertCircle, Award, Calculator, GitBranch, Scale, Sparkles } from 'lucide-react'
import { extractApiError, neurorouteApi } from '../api/client'
import { useEvaluation } from '../context/EvaluationContext'
import { EstimateBanner } from '../components/EstimateBanner'
import { StatusBadge } from '../components/StatusBadge'

const SAMPLE_PROMPTS = [
  'Write a Java program to find the longest palindromic substring and explain its time complexity.',
  'Solve the system of linear equations 3x + 2y - z = 1, 2x - 2y + 4z = -2 step by step.',
  'What is recursion in computer science, and when should iteration be preferred instead?',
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
  const [queryText, setQueryText] = useState(SAMPLE_PROMPTS[0])
  const [documentExcerpt, setDocumentExcerpt] = useState('')
  const [priorityMode, setPriorityMode] = useState('best_overall')
  const [useDemoSample, setUseDemoSample] = useState(!health?.gemini_configured)
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState(null)

  const handleSubmit = async (e) => {
    e.preventDefault()
    setError(null)
    if (!queryText.trim()) {
      setError('Please enter a query before evaluating.')
      return
    }
    setSubmitting(true)
    try {
      const result = await neurorouteApi.evaluateQuery({
        query_text: queryText,
        document_excerpt: documentExcerpt,
        priority_mode: priorityMode,
        use_demo_sample: useDemoSample,
      })
      setActiveEvaluation(result)
    } catch (err) {
      setError(extractApiError(err))
    } finally {
      setSubmitting(false)
    }
  }

  const evalData = activeEvaluation

  return (
    <div className="space-y-5">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
        <div>
          <div className="font-mono text-[11px] uppercase tracking-wider text-text-muted">
            Step 1 &amp; 2 / Query Evaluation
          </div>
          <h1 className="text-2xl font-bold text-text-heading tracking-tight">
            AI Playground &amp; Model Recommender
          </h1>
        </div>
        <div className="flex items-center gap-2">
          <StatusBadge tone={health?.gemini_configured ? 'verified' : 'risk'}>
            {health?.gemini_configured ? 'Gemini Key Ready' : 'Gemini Key Not Set (Demo Available)'}
          </StatusBadge>
        </div>
      </div>

      {/* Input Form Card */}
      <form
        onSubmit={handleSubmit}
        className="rounded-lg bg-white border border-border-subtle p-5 space-y-4"
      >
        <div className="flex flex-wrap items-center justify-between gap-2">
          <label className="text-xs font-semibold text-text-heading uppercase font-mono tracking-wider">
            User Query
          </label>
          <div className="flex flex-wrap gap-1.5">
            {SAMPLE_PROMPTS.map((p, idx) => (
              <button
                key={idx}
                type="button"
                onClick={() => setQueryText(p)}
                className="px-2 py-1 rounded bg-surface-subtle hover:bg-slate-200/70 border border-border-subtle text-[11px] text-text-body"
              >
                Sample #{idx + 1}
              </button>
            ))}
          </div>
        </div>

        <textarea
          rows={4}
          value={queryText}
          onChange={(e) => setQueryText(e.target.value)}
          placeholder="Enter any general-purpose query (programming, math, reasoning, document analysis, writing...)"
          className="w-full rounded border border-border-strong bg-white px-3 py-2 text-sm text-text-heading focus:outline-none focus:border-primary focus:ring-1 focus:ring-primary"
        />

        <div>
          <label className="block text-xs font-semibold text-text-muted uppercase font-mono tracking-wider mb-1.5">
            Optional Document Excerpt (Context Only)
          </label>
          <textarea
            rows={2}
            value={documentExcerpt}
            onChange={(e) => setDocumentExcerpt(e.target.value)}
            placeholder="Paste optional text/data excerpt for Gemini to factor into complexity and capability requirements..."
            className="w-full rounded border border-border-subtle bg-canvas-bg px-3 py-2 text-xs text-text-body focus:outline-none focus:border-primary"
          />
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-4 pt-1 items-end">
          <div>
            <label className="block text-xs font-semibold text-text-heading uppercase font-mono mb-1.5">
              Routing Priority
            </label>
            <select
              value={priorityMode}
              onChange={(e) => setPriorityMode(e.target.value)}
              className="w-full rounded border border-border-strong bg-white px-3 py-2 text-sm text-text-heading focus:outline-none focus:border-primary"
            >
              {PRIORITIES.map((p) => (
                <option key={p.value} value={p.value}>
                  {p.label}
                </option>
              ))}
            </select>
          </div>

          <div className="rounded border border-border-subtle bg-canvas-bg px-3 py-2 flex items-center justify-between">
            <div>
              <div className="text-xs font-semibold text-text-heading">Evaluation Mode</div>
              <div className="text-[11px] text-text-muted">
                {useDemoSample ? 'Zero-quota Sample Data' : 'Live Google Gemini API'}
              </div>
            </div>
            <label className="inline-flex items-center gap-2 cursor-pointer text-xs font-medium">
              <input
                type="checkbox"
                checked={useDemoSample}
                onChange={(e) => setUseDemoSample(e.target.checked)}
                className="rounded border-border-strong text-primary focus:ring-primary"
              />
              <span>Demo Mode</span>
            </label>
          </div>

          <button
            type="submit"
            disabled={submitting}
            className="h-10 inline-flex items-center justify-center gap-2 px-5 rounded bg-primary hover:bg-primary-dark text-white text-sm font-semibold disabled:opacity-60 transition-colors"
          >
            <Sparkles className="w-4 h-4" />
            <span>{submitting ? 'Evaluating & Ranking...' : 'Analyze & Recommend Model'}</span>
          </button>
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

          {/* Top Winner & Query Analysis Grid */}
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
            <div className="lg:col-span-5 rounded-lg bg-white border border-border-strong p-5 space-y-3">
              <div className="flex items-center justify-between">
                <span className="font-mono text-[11px] uppercase tracking-wider text-state-verified font-semibold flex items-center gap-1.5">
                  <Award className="w-4 h-4" /> Top Mathematical Recommendation
                </span>
                <span className="font-mono text-xs px-2 py-0.5 rounded bg-emerald-50 text-emerald-800 border border-emerald-200 font-bold">
                  Score: {evalData.ranking.recommended_score ?? 'N/A'}/100
                </span>
              </div>
              <div className="text-2xl font-bold text-text-heading font-mono">
                {evalData.ranking.recommended_model_id || 'No Eligible Model'}
              </div>
              <p className="text-xs text-text-body leading-relaxed">
                {evalData.ranking.selection_reason}
              </p>
              <div className="pt-2 border-t border-border-subtle font-mono text-[11px] text-text-muted">
                {evalData.ranking.formula_summary}
              </div>
              <div className="flex flex-wrap gap-2 pt-1">
                <button
                  type="button"
                  onClick={() => navigate('/decision-visualizer')}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded border border-border-strong bg-white hover:bg-surface-subtle text-xs font-medium text-text-heading"
                >
                  <Calculator className="w-3.5 h-3.5 text-primary" /> Inspect Math Breakdown
                </button>
                <button
                  type="button"
                  onClick={() => navigate('/comparison')}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded border border-border-strong bg-white hover:bg-surface-subtle text-xs font-medium text-text-heading"
                >
                  <Scale className="w-3.5 h-3.5 text-accent-teal" /> Compare Predictions
                </button>
                <button
                  type="button"
                  onClick={() => navigate('/route-visualizer')}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded border border-border-strong bg-white hover:bg-surface-subtle text-xs font-medium text-text-heading"
                >
                  <GitBranch className="w-3.5 h-3.5 text-state-verified" /> View Pipeline Graph
                </button>
              </div>
            </div>

            <div className="lg:col-span-7 rounded-lg bg-white border border-border-subtle p-5 space-y-3">
              <div className="flex items-center justify-between">
                <h2 className="text-sm font-semibold text-text-heading">
                  Query Classification &amp; Requirements ({evalData.analyzer_model})
                </h2>
                {evalData.gemini_latency_ms != null && (
                  <span className="font-mono text-xs text-text-muted">
                    Gemini Call: {evalData.gemini_latency_ms} ms
                    {evalData.gemini_input_tokens != null
                      ? ` · ${evalData.gemini_input_tokens}/${evalData.gemini_output_tokens} tok`
                      : ''}
                  </span>
                )}
              </div>

              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                <div className="p-2.5 rounded bg-canvas-bg border border-border-subtle">
                  <div className="font-mono text-[10px] uppercase text-text-muted">Category</div>
                  <div className="font-mono text-xs font-semibold text-text-heading mt-0.5">
                    {evalData.query_analysis.category}
                  </div>
                </div>
                <div className="p-2.5 rounded bg-canvas-bg border border-border-subtle">
                  <div className="font-mono text-[10px] uppercase text-text-muted">Subcategory</div>
                  <div className="font-mono text-xs font-semibold text-text-heading mt-0.5 truncate">
                    {evalData.query_analysis.subcategory}
                  </div>
                </div>
                <div className="p-2.5 rounded bg-canvas-bg border border-border-subtle">
                  <div className="font-mono text-[10px] uppercase text-text-muted">Difficulty</div>
                  <div className="font-mono text-xs font-semibold capitalize text-text-heading mt-0.5">
                    {evalData.query_analysis.difficulty}
                  </div>
                </div>
                <div className="p-2.5 rounded bg-canvas-bg border border-border-subtle">
                  <div className="font-mono text-[10px] uppercase text-text-muted">Complexity</div>
                  <div className="font-mono text-xs font-semibold tabular-nums text-primary mt-0.5">
                    {evalData.query_analysis.complexity_score} / 1.0
                  </div>
                </div>
              </div>

              <div>
                <div className="font-mono text-[10px] uppercase text-text-muted mb-1.5">
                  Required Capabilities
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

              <div className="text-xs text-text-muted">
                <strong>Uncertainty / Note:</strong> {evalData.query_analysis.confidence_or_uncertainty}
              </div>
            </div>
          </div>

          {/* Ranked Candidate Models Table */}
          <div className="rounded-lg bg-white border border-border-subtle overflow-hidden">
            <div className="px-4 py-3 border-b border-border-subtle flex items-center justify-between">
              <h2 className="text-sm font-semibold text-text-heading">
                Candidate Rankings (Predicted Ranges vs. Mathematical Score)
              </h2>
              <span className="font-mono text-[11px] text-text-muted">
                Priority: {evalData.ranking.priority_mode}
              </span>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-left border-collapse">
                <thead>
                  <tr className="bg-canvas-bg border-b border-border-subtle font-mono text-[11px] uppercase text-text-muted">
                    <th className="py-2.5 px-4">Rank</th>
                    <th className="py-2.5 px-4">Model</th>
                    <th className="py-2.5 px-4">Predicted Suitability</th>
                    <th className="py-2.5 px-4">Predicted Latency</th>
                    <th className="py-2.5 px-4">Estimated Cost</th>
                    <th className="py-2.5 px-4">Compatibility</th>
                    <th className="py-2.5 px-4">Final Score</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border-subtle text-xs">
                  {evalData.ranking.ranked_models.map((m) => (
                    <tr
                      key={m.model_id}
                      className={m.rank === 1 ? 'bg-sky-50/40' : 'hover:bg-canvas-bg'}
                    >
                      <td className="py-2.5 px-4 font-mono font-bold">
                        {m.rank != null ? `#${m.rank}` : '—'}
                      </td>
                      <td className="py-2.5 px-4">
                        <div className="font-semibold text-text-heading">{m.display_name}</div>
                        <div className="font-mono text-[10px] text-text-muted">{m.provider_name}</div>
                      </td>
                      <td className="py-2.5 px-4 font-mono tabular-nums">
                        {m.suitability_min != null
                          ? `${m.suitability_min}–${m.suitability_max}`
                          : 'Not available'}
                      </td>
                      <td className="py-2.5 px-4 font-mono tabular-nums">
                        {m.predicted_latency_min_s != null
                          ? `${m.predicted_latency_min_s}–${m.predicted_latency_max_s}s`
                          : 'Not available'}
                      </td>
                      <td className="py-2.5 px-4 font-mono tabular-nums">
                        {m.estimated_cost_min != null
                          ? `$${m.estimated_cost_min}–$${m.estimated_cost_max}`
                          : 'Not available'}
                      </td>
                      <td className="py-2.5 px-4">
                        <StatusBadge tone={m.is_compatible ? 'verified' : 'breach'}>
                          {m.is_compatible ? 'Eligible' : 'Incompatible'}
                        </StatusBadge>
                      </td>
                      <td className="py-2.5 px-4 font-mono font-bold tabular-nums text-primary">
                        {m.final_score != null ? `${m.final_score}/100` : 'N/A'}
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
