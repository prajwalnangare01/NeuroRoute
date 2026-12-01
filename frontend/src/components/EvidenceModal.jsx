import React from 'react'
import { ExternalLink, ShieldAlert, X } from 'lucide-react'
import { Button } from './Button'
import { StatusBadge } from './StatusBadge'

function FieldRow({ label, value }) {
  return (
    <div className="flex flex-col sm:flex-row sm:justify-between gap-1 py-1.5 border-b border-border-subtle/60 last:border-0 text-xs">
      <span className="text-text-muted">{label}</span>
      <span className="font-mono text-text-heading text-right break-all">
        {value != null && value !== '' ? value : <span className="italic text-text-muted">Not available</span>}
      </span>
    </div>
  )
}

function SourceLink({ url, label }) {
  if (!url) return <span className="italic text-text-muted text-xs">Not available</span>
  return (
    <a
      href={url}
      target="_blank"
      rel="noreferrer"
      className="inline-flex items-center gap-1 text-xs font-mono text-primary hover:underline break-all"
    >
      <span>{label || url}</span>
      <ExternalLink className="w-3 h-3 flex-shrink-0" />
    </a>
  )
}

export function EvidenceModal({ catalogueModel, breakdown, onClose }) {
  if (!catalogueModel && !breakdown) return null

  const title = catalogueModel?.display_name || breakdown?.display_name
  const modelId = catalogueModel?.model_id || breakdown?.model_id
  const provider = catalogueModel?.provider_name || breakdown?.provider_name
  const bench = catalogueModel?.benchmark_evidence
  const ttft = catalogueModel?.ttft_evidence
  const pricing = catalogueModel?.reference_pricing
  const compat = catalogueModel?.compatibility

  return (
    <div
      className="fixed inset-0 z-50 bg-slate-900/40 backdrop-blur-[1px] flex items-center justify-center p-4"
      onClick={onClose}
    >
      <div
        className="w-full max-w-2xl max-h-[88vh] overflow-y-auto rounded-xl bg-white border border-border-strong shadow-xl"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="sticky top-0 bg-white px-5 py-4 border-b border-border-subtle flex items-center justify-between">
          <div>
            <div className="flex items-center gap-2">
              <h2 className="text-base font-bold text-text-heading">{title}</h2>
              <StatusBadge tone={catalogueModel?.status === 'deprecated' ? 'breach' : 'verified'}>
                {catalogueModel?.status || breakdown?.model_status || 'active'}
              </StatusBadge>
            </div>
            <div className="font-mono text-[11px] text-text-muted mt-0.5">
              {provider} · {modelId}
            </div>
          </div>
          <Button variant="ghost" size="iconSm" onClick={onClose} aria-label="Close modal">
            <X className="w-4 h-4" />
          </Button>
        </div>

        <div className="p-5 space-y-5">
          {breakdown?.comparability_note && (
            <div className="rounded border border-amber-200 bg-amber-50 p-3 flex items-start gap-2 text-xs text-amber-900">
              <ShieldAlert className="w-4 h-4 text-amber-600 flex-shrink-0 mt-0.5" />
              <div>
                <strong>Comparability Notice:</strong> {breakdown.comparability_note}
              </div>
            </div>
          )}

          {breakdown && (
            <div className="rounded-lg border border-border-subtle bg-canvas-bg p-3.5 space-y-1.5">
              <div className="font-mono text-[10px] uppercase tracking-wider text-primary font-bold">
                Evidence-Derived Confidence &amp; Calibration
              </div>
              <FieldRow label="Calibration Status" value={breakdown.calibration_status} />
              {breakdown.calibration_reason && (
                <FieldRow label="Calibration Note" value={breakdown.calibration_reason} />
              )}
              <FieldRow
                label="Computed Confidence"
                value={`${breakdown.prediction_confidence} (${breakdown.confidence_score}/100)`}
              />
              <div className="text-[11px] text-text-body pt-1">{breakdown.confidence_reason}</div>
            </div>
          )}

          {/* Independent Benchmark Evidence */}
          <div className="rounded-lg border border-border-subtle p-3.5 space-y-1">
            <div className="font-mono text-[10px] uppercase tracking-wider text-text-muted font-bold mb-1">
              A. Independent Benchmark Evidence (Non-Gemini)
            </div>
            <FieldRow label="Benchmark Name" value={bench?.benchmark_name} />
            <FieldRow
              label="Measured Score"
              value={
                bench?.benchmark_score != null
                  ? bench.benchmark_score_min != null && bench.benchmark_score_max != null && bench.benchmark_score_min !== bench.benchmark_score_max
                    ? `${bench.benchmark_score} (range ${bench.benchmark_score_min}–${bench.benchmark_score_max})`
                    : `${bench.benchmark_score}`
                  : null
              }
            />
            <FieldRow label="Methodology" value={bench?.benchmark_methodology} />
            <FieldRow label="Last Verified" value={bench?.benchmark_verified_at} />
            <div className="pt-1 flex justify-between items-center text-xs">
              <span className="text-text-muted">Source URL</span>
              <SourceLink url={bench?.benchmark_source_url} />
            </div>
          </div>

          {/* Independent TTFT Evidence */}
          <div className="rounded-lg border border-border-subtle p-3.5 space-y-1">
            <div className="font-mono text-[10px] uppercase tracking-wider text-text-muted font-bold mb-1">
              B. Independent Latency Evidence (TTFT)
            </div>
            <FieldRow
              label="Measured TTFT"
              value={
                ttft?.ttft_seconds != null
                  ? `${ttft.ttft_seconds}s`
                  : ttft?.ttft_min_seconds != null && ttft?.ttft_max_seconds != null
                    ? `${ttft.ttft_min_seconds}s – ${ttft.ttft_max_seconds}s (range only)`
                    : null
              }
            />
            <FieldRow label="Reasoning Effort" value={ttft?.ttft_reasoning_effort} />
            <FieldRow label="Measurement Conditions" value={ttft?.ttft_conditions} />
            <FieldRow label="Last Verified" value={ttft?.ttft_verified_at} />
            <div className="pt-1 flex justify-between items-center text-xs">
              <span className="text-text-muted">Source URL</span>
              <SourceLink url={ttft?.ttft_source_url} />
            </div>
          </div>

          {/* Official API Pricing */}
          <div className="rounded-lg border border-border-subtle p-3.5 space-y-1">
            <div className="font-mono text-[10px] uppercase tracking-wider text-text-muted font-bold mb-1">
              C. Official API Pricing &amp; Standard Comparison Cost
            </div>
            <FieldRow
              label="Input / Output (per 1M)"
              value={
                pricing?.pricing_available
                  ? `$${pricing.input_cost_per_1m_usd} / $${pricing.output_cost_per_1m_usd} ${pricing.currency}`
                  : null
              }
            />
            <FieldRow
              label="Calculated Cost (1K in + 500 out)"
              value={
                pricing?.calculated_standard_cost_usd != null
                  ? `$${pricing.calculated_standard_cost_usd.toFixed(6)} ${pricing.currency} (comparison only)`
                  : null
              }
            />
            <FieldRow label="Caching Notes" value={pricing?.caching_pricing_notes} />
            <FieldRow label="Billing / Long-Context Notes" value={pricing?.long_context_pricing_notes} />
            <FieldRow label="Last Verified" value={pricing?.pricing_updated_at} />
            <div className="pt-1 flex justify-between items-center text-xs">
              <span className="text-text-muted">Official Pricing URL</span>
              <SourceLink url={pricing?.pricing_url} />
            </div>
          </div>

          {/* Compatibility Documentation */}
          {compat && (
            <div className="rounded-lg border border-border-subtle p-3.5 space-y-2">
              <div className="font-mono text-[10px] uppercase tracking-wider text-text-muted font-bold">
                D. Verified Compatibility &amp; Modalities
              </div>
              <div className="flex flex-wrap gap-1.5 text-[11px] font-mono">
                {[
                  ['Text In', compat.supports_text_in],
                  ['Text Out', compat.supports_text_out],
                  ['Image In', compat.supports_image_in],
                  ['Audio In', compat.supports_audio_in],
                  ['Audio Out', compat.supports_audio_out],
                  ['Video In', compat.supports_video_in],
                  ['Coding', compat.supports_coding],
                  ['Reasoning', compat.supports_reasoning],
                ].map(([label, ok]) => (
                  <span
                    key={label}
                    className={`px-2 py-0.5 rounded border ${
                      ok
                        ? 'bg-emerald-50 border-emerald-200 text-emerald-800'
                        : 'bg-slate-100 border-slate-200 text-text-muted'
                    }`}
                  >
                    {label}: {ok ? 'Yes' : 'No'}
                  </span>
                ))}
              </div>
              <div className="pt-1 flex justify-between items-center text-xs">
                <span className="text-text-muted">Compatibility Docs ({compat.compatibility_verified_at || 'N/A'})</span>
                <SourceLink url={compat.compatibility_source_url} />
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
