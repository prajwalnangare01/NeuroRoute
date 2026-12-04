import React from 'react'
import { Loader2 } from 'lucide-react'

const VARIANTS = {
  primary:
    'bg-gradient-to-b from-primary-container to-primary hover:from-[#0087cc] hover:to-[#005582] text-white border border-[#00517c] shadow-[0_1px_2px_rgba(0,97,148,0.28),inset_0_1px_0_rgba(255,255,255,0.18)] hover:shadow-[0_4px_10px_rgba(0,97,148,0.22),inset_0_1px_0_rgba(255,255,255,0.22)]',
  secondary:
    'bg-white hover:bg-slate-50/90 text-text-heading border border-border-strong hover:border-slate-400 shadow-[0_1px_2px_rgba(15,23,42,0.05)] hover:shadow-[0_2px_6px_rgba(15,23,42,0.07)]',
  subtle:
    'bg-slate-50 hover:bg-sky-50/80 text-text-body hover:text-primary border border-border-subtle hover:border-sky-200',
  ghost:
    'bg-transparent hover:bg-surface-subtle text-text-muted hover:text-text-heading border border-transparent',
  accent:
    'bg-sky-50 hover:bg-sky-100/80 text-primary border border-sky-200 hover:border-sky-300 shadow-[0_1px_2px_rgba(0,97,148,0.06)]',
  success:
    'bg-emerald-50 hover:bg-emerald-100/80 text-emerald-800 border border-emerald-200 hover:border-emerald-300',
  danger:
    'bg-rose-600 hover:bg-rose-700 text-white border border-rose-700 shadow-[0_1px_2px_rgba(225,29,72,0.25)]',
}

const SIZES = {
  xs: 'h-7 px-2.5 text-[11px] rounded-md gap-1.5',
  sm: 'h-8 px-3 text-xs rounded-md gap-1.5',
  md: 'h-9 px-3.5 text-xs rounded-lg gap-2',
  lg: 'h-10 px-5 text-xs rounded-lg gap-2',
  icon: 'h-8 w-8 p-0 rounded-md justify-center',
  iconSm: 'h-7 w-7 p-0 rounded-md justify-center',
}

export const Button = React.forwardRef(function Button(
  {
    variant = 'secondary',
    size = 'md',
    loading = false,
    disabled = false,
    type = 'button',
    className = '',
    children,
    ...props
  },
  ref
) {
  const isDisabled = disabled || loading

  return (
    <button
      ref={ref}
      type={type}
      disabled={isDisabled}
      className={`inline-flex items-center justify-center font-semibold tracking-[-0.005em] whitespace-nowrap select-none cursor-pointer transition-all duration-150 active:scale-[0.98] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary/35 focus-visible:ring-offset-1 disabled:opacity-50 disabled:pointer-events-none disabled:shadow-none ${
        VARIANTS[variant] || VARIANTS.secondary
      } ${SIZES[size] || SIZES.md} ${className}`}
      {...props}
    >
      {loading && <Loader2 className="w-3.5 h-3.5 animate-spin flex-shrink-0" />}
      {children}
    </button>
  )
})
