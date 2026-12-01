import React from 'react'
import { AlertTriangle, Sparkles } from 'lucide-react'
import { StatusBadge } from './StatusBadge'

export function EstimateBanner({ evaluation }) {
  if (!evaluation) return null

  const isSample = evaluation.is_sample_data

  return (
    <div
      className={`rounded-lg border px-4 py-3 flex flex-col sm:flex-row sm:items-center justify-between gap-2 ${
        isSample
          ? 'bg-amber-50/70 border-amber-200 text-amber-900'
          : 'bg-sky-50/70 border-sky-200 text-slate-800'
      }`}
    >
      <div className="flex items-start sm:items-center gap-2.5">
        {isSample ? (
          <AlertTriangle className="w-4 h-4 text-amber-600 flex-shrink-0 mt-0.5 sm:mt-0" />
        ) : (
          <Sparkles className="w-4 h-4 text-primary flex-shrink-0 mt-0.5 sm:mt-0" />
        )}
        <div className="text-xs leading-relaxed">
          <span className="font-semibold">
            {isSample ? 'Sample Demo Data: ' : 'Gemini Prediction Notice: '}
          </span>
          {evaluation.estimate_disclaimer}
        </div>
      </div>
      <div className="flex items-center gap-2 flex-shrink-0">
        <StatusBadge tone={isSample ? 'risk' : 'active'}>
          {isSample ? 'Sample Data' : 'Live Gemini'}
        </StatusBadge>
        <StatusBadge tone="neutral" showPip={false}>
          No External Execution
        </StatusBadge>
      </div>
    </div>
  )
}
