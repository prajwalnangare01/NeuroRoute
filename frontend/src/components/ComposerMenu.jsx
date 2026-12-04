import React, { useEffect, useRef, useState } from 'react'
import { Check, ChevronDown } from 'lucide-react'

export function ComposerMenu({
  value,
  onChange,
  options = [],
  icon: Icon,
  triggerLabel,
  menuTitle,
  disabled = false,
  title,
  ariaLabel,
  align = 'left',
}) {
  const [open, setOpen] = useState(false)
  const rootRef = useRef(null)

  useEffect(() => {
    if (!open) return
    const handleOutside = (e) => {
      if (rootRef.current && !rootRef.current.contains(e.target)) {
        setOpen(false)
      }
    }
    const handleKey = (e) => {
      if (e.key === 'Escape') setOpen(false)
    }
    document.addEventListener('mousedown', handleOutside)
    document.addEventListener('touchstart', handleOutside)
    window.addEventListener('keydown', handleKey)
    return () => {
      document.removeEventListener('mousedown', handleOutside)
      document.removeEventListener('touchstart', handleOutside)
      window.removeEventListener('keydown', handleKey)
    }
  }, [open])

  useEffect(() => {
    if (disabled && open) setOpen(false)
  }, [disabled, open])

  const isCustomActive = Boolean(value)

  return (
    <div ref={rootRef} className="relative min-w-0">
      <button
        type="button"
        disabled={disabled}
        title={title}
        aria-label={ariaLabel}
        aria-haspopup="listbox"
        aria-expanded={open}
        onClick={() => setOpen((prev) => !prev)}
        className={`group inline-flex h-7 max-w-full items-center gap-1 rounded-full px-2.5 text-[11.5px] font-medium transition-all duration-150 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary/35 disabled:opacity-45 disabled:pointer-events-none ${
          open || isCustomActive
            ? 'bg-sky-50/90 text-primary hover:bg-sky-100/80'
            : 'bg-transparent text-text-body hover:bg-slate-100 hover:text-text-heading'
        }`}
      >
        {Icon && (
          <Icon
            className={`h-3 w-3 flex-shrink-0 ${
              open || isCustomActive ? 'text-primary' : 'text-text-muted group-hover:text-text-heading'
            }`}
          />
        )}
        <span className="truncate max-w-[110px] sm:max-w-[150px]">{triggerLabel}</span>
        <ChevronDown
          className={`h-3 w-3 flex-shrink-0 opacity-65 transition-transform duration-150 ${
            open ? 'rotate-180' : ''
          }`}
        />
      </button>

      {open && (
        <div
          role="listbox"
          aria-label={menuTitle || ariaLabel}
          className={`absolute bottom-full z-50 mb-1.5 w-48 sm:w-52 max-w-[calc(100vw-2rem)] rounded-xl border border-border-default bg-white/95 p-1 shadow-[0_8px_24px_rgba(15,23,42,0.10)] backdrop-blur-md animate-toast-in ${
            align === 'right' ? 'right-0 sm:left-0 sm:right-auto' : 'left-0'
          }`}
        >
          {menuTitle && (
            <div className="px-2.5 pt-1 pb-0.5 text-[9.5px] font-mono uppercase tracking-wider text-text-muted">
              {menuTitle}
            </div>
          )}
          <div className="max-h-52 overflow-y-auto space-y-0.5">
            {options.map((opt) => {
              const selected = opt.value === value
              return (
                <button
                  key={opt.value || '__auto__'}
                  type="button"
                  role="option"
                  aria-selected={selected}
                  disabled={opt.disabled}
                  title={opt.description}
                  onClick={() => {
                    onChange(opt.value)
                    setOpen(false)
                  }}
                  className={`flex w-full items-center justify-between gap-2 rounded-lg px-2.5 py-1.5 text-left transition-colors disabled:opacity-45 disabled:pointer-events-none ${
                    selected
                      ? 'bg-sky-50/90 text-primary'
                      : 'text-text-body hover:bg-slate-50 hover:text-text-heading'
                  }`}
                >
                  <span
                    className={`truncate text-xs ${
                      selected ? 'font-semibold text-primary' : 'font-medium text-text-heading'
                    }`}
                  >
                    {opt.label}
                  </span>
                  <div className="flex items-center gap-1.5 flex-shrink-0">
                    {opt.badge && (
                      <span className="font-mono text-[9.5px] text-text-muted">
                        {opt.badge}
                      </span>
                    )}
                    {selected && <Check className="h-3 w-3 text-primary" />}
                  </div>
                </button>
              )
            })}
          </div>
        </div>
      )}
    </div>
  )
}
