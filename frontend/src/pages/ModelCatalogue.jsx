import React, { useEffect, useState } from 'react'
import { BookOpen, FileSearch, Info } from 'lucide-react'
import { extractApiError, neurorouteApi } from '../api/client'
import { useEvaluation } from '../context/EvaluationContext'
import { useToast } from '../context/ToastContext'
import { Button } from '../components/Button'
import { EvidenceModal } from '../components/EvidenceModal'
import { StatusBadge } from '../components/StatusBadge'

export default function ModelCatalogue() {
  const { health } = useEvaluation()
  const toast = useToast()
  const [models, setModels] = useState([])
  const [statusFilter, setStatusFilter] = useState('active')
  const [providerFilter, setProviderFilter] = useState('all')
  const [inspectedModel, setInspectedModel] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)

  useEffect(() => {
    const load = async () => {
      setLoading(true)
      setError(null)
      try {
        const currentHealth = health || (await neurorouteApi.getHealth())
        const res = currentHealth?.database_connected
          ? await neurorouteApi.getModels()
          : await neurorouteApi.previewModels()
        setModels(res || [])
      } catch (err) {
        try {
          const fallback = await neurorouteApi.previewModels()
          setModels(fallback || [])
          toast.warning(
            'Using Preview Catalogue',
            'Database catalogue unavailable; showing reference preview.'
          )
        } catch {
          const msg = extractApiError(err)
          setError(msg)
          toast.error('Failed to Load Catalogue', msg)
        }
      } finally {
        setLoading(false)
      }
    }
    load()
  }, [health, toast])

  const statusFiltered =
    statusFilter === 'all' ? models : models.filter((m) => m.status === statusFilter)
  const providers = ['all', ...Array.from(new Set(statusFiltered.map((m) => m.provider_name)))]
  const filtered =
    providerFilter === 'all'
      ? statusFiltered
      : statusFiltered.filter((m) => m.provider_name === providerFilter)

  return (
    <div className="space-y-5">
      <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-3">
        <div>
          <div className="font-mono text-[11px] uppercase tracking-wider text-text-muted">
            Research-Backed Model Provenance
          </div>
          <h1 className="text-2xl font-bold text-text-heading tracking-tight">Model Catalogue</h1>
        </div>
        <div className="flex items-center gap-2 flex-wrap">
          <div className="inline-flex rounded-lg bg-surface-subtle p-1 border border-border-subtle text-xs gap-1">
            {[
              { id: 'active', label: `Active (${models.filter((m) => m.status === 'active').length})` },
              {
                id: 'deprecated',
                label: `Deprecated (${models.filter((m) => m.status === 'deprecated').length})`,
              },
              { id: 'all', label: `All (${models.length})` },
            ].map((tab) => (
              <button
                key={tab.id}
                type="button"
                onClick={() => {
                  setStatusFilter(tab.id)
                  setProviderFilter('all')
                }}
                className={`px-3 py-1 rounded-md font-medium transition-all duration-150 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary/35 ${
                  statusFilter === tab.id
                    ? 'bg-white text-text-heading font-semibold shadow-sm border border-border-subtle'
                    : 'text-text-muted hover:text-text-heading border border-transparent'
                }`}
              >
                {tab.label}
              </button>
            ))}
          </div>

          <select
            value={providerFilter}
            onChange={(e) => setProviderFilter(e.target.value)}
            className="rounded border border-border-strong bg-white px-3 py-1.5 text-xs text-text-heading"
          >
            {providers.map((p) => (
              <option key={p} value={p}>
                {p === 'all' ? 'All Providers' : p}
              </option>
            ))}
          </select>
        </div>
      </div>

      <div className="rounded-lg border border-sky-200 bg-sky-50/70 px-4 py-3 flex items-start gap-2.5 text-xs text-slate-800">
        <Info className="w-4 h-4 text-primary flex-shrink-0 mt-0.5" />
        <div>
          <strong>Strict Provenance &amp; Zero-Execution Policy:</strong> Official prices, context windows, and independent Artificial Analysis scores/TTFTs are verified separately from Gemini predictions. Unavailable fields are marked <em>Not available</em>, and deprecated models are preserved for reproducibility while excluded from active ranking.
        </div>
      </div>

      {error && (
        <div className="rounded border border-rose-200 bg-rose-50 px-4 py-3 text-xs text-rose-800">
          {error}
        </div>
      )}

      {loading ? (
        <div className="rounded-lg bg-white border border-border-subtle p-8 text-center text-xs text-text-muted">
          Loading verified model catalogue...
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {filtered.map((m) => (
            <div
              key={m.model_id}
              className={`rounded-lg bg-white border p-4 shadow-sm space-y-3 ${
                m.status === 'deprecated' ? 'border-rose-200/80 opacity-85' : 'border-border-subtle'
              }`}
            >
              <div className="flex items-start justify-between gap-2">
                <div>
                  <div className="flex items-center gap-2">
                    <BookOpen className="w-4 h-4 text-primary" />
                    <h2 className="text-sm font-bold text-text-heading">{m.display_name}</h2>
                  </div>
                  <div className="font-mono text-[11px] text-text-muted mt-0.5">
                    {m.provider_name} · {m.model_id}
                  </div>
                </div>
                <div className="flex items-center gap-1.5">
                  <StatusBadge tone={m.status === 'deprecated' ? 'breach' : 'verified'}>
                    {m.status === 'deprecated' ? 'Deprecated' : 'Active'}
                  </StatusBadge>
                </div>
              </div>

              <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 text-xs bg-canvas-bg p-2.5 rounded border border-border-subtle font-mono">
                <div>
                  <div className="text-[10px] text-text-muted uppercase">AA Index</div>
                  <div className="font-semibold text-text-heading">
                    {m.benchmark_evidence?.benchmark_score != null
                      ? m.benchmark_evidence.benchmark_score
                      : 'Not available'}
                  </div>
                </div>
                <div>
                  <div className="text-[10px] text-text-muted uppercase">TTFT</div>
                  <div className="font-semibold text-text-heading">
                    {m.ttft_evidence?.ttft_seconds != null
                      ? `${m.ttft_evidence.ttft_seconds}s`
                      : m.ttft_evidence?.ttft_min_seconds != null
                        ? `${m.ttft_evidence.ttft_min_seconds}–${m.ttft_evidence.ttft_max_seconds}s`
                        : 'Not available'}
                  </div>
                </div>
                <div>
                  <div className="text-[10px] text-text-muted uppercase">Price / 1M</div>
                  <div className="font-semibold text-text-heading">
                    {m.reference_pricing?.pricing_available
                      ? `$${m.reference_pricing.input_cost_per_1m_usd}/$${m.reference_pricing.output_cost_per_1m_usd}`
                      : 'Not available'}
                  </div>
                </div>
                <div>
                  <div className="text-[10px] text-text-muted uppercase">1K+500 Cost</div>
                  <div className="font-semibold text-primary">
                    {m.reference_pricing?.calculated_standard_cost_usd != null
                      ? `$${m.reference_pricing.calculated_standard_cost_usd.toFixed(5)}`
                      : 'Not available'}
                  </div>
                </div>
              </div>

              <div className="flex flex-wrap gap-1">
                {m.capabilities.slice(0, 7).map((c) => (
                  <span
                    key={c}
                    className="px-1.5 py-0.5 rounded bg-surface-subtle border border-border-subtle font-mono text-[10px] text-text-body"
                  >
                    {c}
                  </span>
                ))}
              </div>

              <div className="text-[11px] text-text-muted flex items-center justify-between gap-2 pt-2 border-t border-border-subtle">
                <span className="truncate">{m.reference_notes}</span>
                <Button
                  variant="accent"
                  size="xs"
                  onClick={() => setInspectedModel(m)}
                  className="flex-shrink-0"
                >
                  <FileSearch className="w-3.5 h-3.5" />
                  <span>Inspect Evidence</span>
                </Button>
              </div>
            </div>
          ))}
        </div>
      )}

      {inspectedModel && (
        <EvidenceModal catalogueModel={inspectedModel} onClose={() => setInspectedModel(null)} />
      )}
    </div>
  )
}
