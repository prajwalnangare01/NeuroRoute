import React, { useEffect, useState } from 'react'
import { BookOpen, Info } from 'lucide-react'
import { extractApiError, neurorouteApi } from '../api/client'
import { StatusBadge } from '../components/StatusBadge'

export default function ModelCatalogue() {
  const [models, setModels] = useState([])
  const [providerFilter, setProviderFilter] = useState('all')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)

  useEffect(() => {
    neurorouteApi
      .getModels()
      .then((res) => setModels(res || []))
      .catch((err) => setError(extractApiError(err)))
      .finally(() => setLoading(false))
  }, [])

  const providers = ['all', ...Array.from(new Set(models.map((m) => m.provider_name)))]
  const filtered =
    providerFilter === 'all' ? models : models.filter((m) => m.provider_name === providerFilter)

  return (
    <div className="space-y-5">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
        <div>
          <div className="font-mono text-[11px] uppercase tracking-wider text-text-muted">
            Reference Specifications
          </div>
          <h1 className="text-2xl font-bold text-text-heading tracking-tight">Model Catalogue</h1>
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

      <div className="rounded-lg border border-sky-200 bg-sky-50/70 px-4 py-3 flex items-start gap-2.5 text-xs text-slate-800">
        <Info className="w-4 h-4 text-primary flex-shrink-0 mt-0.5" />
        <div>
          <strong>Reference Catalogue Only:</strong> NeuroRoute uses these capabilities and public reference prices as context when asking Google Gemini to evaluate a query. NeuroRoute does <strong>not</strong> call OpenAI, Anthropic, xAI, or Meta APIs directly.
        </div>
      </div>

      {error && (
        <div className="rounded border border-rose-200 bg-rose-50 px-4 py-3 text-xs text-rose-800">
          {error}
        </div>
      )}

      {loading ? (
        <div className="rounded-lg bg-white border border-border-subtle p-8 text-center text-xs text-text-muted">
          Loading model catalogue...
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {filtered.map((m) => (
            <div key={m.model_id} className="rounded-lg bg-white border border-border-subtle p-4 space-y-3">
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
                <StatusBadge tone={m.is_enabled ? 'verified' : 'neutral'}>
                  {m.is_enabled ? 'Enabled' : 'Disabled'}
                </StatusBadge>
              </div>

              <div className="grid grid-cols-3 gap-2 text-xs bg-canvas-bg p-2.5 rounded border border-border-subtle font-mono">
                <div>
                  <div className="text-[10px] text-text-muted uppercase">Context</div>
                  <div className="font-semibold text-text-heading">
                    {m.context_window ? m.context_window.toLocaleString() : 'N/A'}
                  </div>
                </div>
                <div>
                  <div className="text-[10px] text-text-muted uppercase">Modalities</div>
                  <div className="font-semibold text-text-heading">
                    {m.supported_modalities.join(', ')}
                  </div>
                </div>
                <div>
                  <div className="text-[10px] text-text-muted uppercase">Ref. Pricing / 1M</div>
                  <div className="font-semibold text-text-heading">
                    {m.reference_pricing?.pricing_available
                      ? `$${m.reference_pricing.input_cost_per_1m_usd} / $${m.reference_pricing.output_cost_per_1m_usd}`
                      : 'Not available'}
                  </div>
                </div>
              </div>

              <div>
                <div className="font-mono text-[10px] uppercase text-text-muted mb-1">
                  Capabilities
                </div>
                <div className="flex flex-wrap gap-1">
                  {m.capabilities.map((c) => (
                    <span
                      key={c}
                      className="px-1.5 py-0.5 rounded bg-surface-subtle border border-border-subtle font-mono text-[10px] text-text-body"
                    >
                      {c}
                    </span>
                  ))}
                </div>
              </div>

              <div className="text-[11px] text-text-muted flex flex-wrap justify-between gap-2 pt-2 border-t border-border-subtle">
                <span>{m.reference_notes}</span>
                {m.reference_pricing?.pricing_source && (
                  <span className="font-mono">
                    Source: {m.reference_pricing.pricing_source} ({m.reference_pricing.pricing_updated_at})
                  </span>
                )}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
