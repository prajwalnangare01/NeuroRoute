import React from 'react'

const TONES = {
  verified: 'bg-emerald-50 text-emerald-800 border-emerald-200',
  active: 'bg-sky-50 text-sky-800 border-sky-200',
  risk: 'bg-amber-50 text-amber-800 border-amber-200',
  breach: 'bg-rose-50 text-rose-800 border-rose-200',
  neutral: 'bg-slate-100 text-slate-700 border-slate-200',
}

const PIPS = {
  verified: 'bg-emerald-600',
  active: 'bg-sky-600',
  risk: 'bg-amber-600',
  breach: 'bg-rose-600',
  neutral: 'bg-slate-500',
}

export function StatusBadge({ tone = 'neutral', children, showPip = true }) {
  return (
    <span
      className={`inline-flex max-w-full items-center gap-1.5 px-2.5 py-0.5 rounded-full border text-[11px] font-semibold tracking-tight leading-tight ${TONES[tone] || TONES.neutral}`}
    >
      {showPip && <span className={`w-1.5 h-1.5 flex-shrink-0 rounded-full ${PIPS[tone] || PIPS.neutral}`} />}
      <span className="truncate">{children}</span>
    </span>
  )
}
