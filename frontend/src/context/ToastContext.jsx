import React, { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from 'react'
import { AlertCircle, AlertTriangle, CheckCircle2, Info, X } from 'lucide-react'

const ToastContext = createContext(null)

const MAX_TOASTS = 4

const VARIANT_STYLES = {
  success: {
    container: 'border-emerald-200 bg-white',
    accent: 'bg-emerald-500',
    iconWrap: 'bg-emerald-50 text-state-verified border-emerald-200',
    title: 'text-text-heading',
    Icon: CheckCircle2,
    defaultDuration: 4000,
  },
  error: {
    container: 'border-rose-200 bg-white',
    accent: 'bg-rose-500',
    iconWrap: 'bg-rose-50 text-state-breach border-rose-200',
    title: 'text-rose-950',
    Icon: AlertCircle,
    defaultDuration: 5500,
  },
  warning: {
    container: 'border-amber-200 bg-white',
    accent: 'bg-amber-500',
    iconWrap: 'bg-amber-50 text-state-risk border-amber-200',
    title: 'text-amber-950',
    Icon: AlertTriangle,
    defaultDuration: 5000,
  },
  info: {
    container: 'border-sky-200 bg-white',
    accent: 'bg-primary',
    iconWrap: 'bg-sky-50 text-primary border-sky-200',
    title: 'text-text-heading',
    Icon: Info,
    defaultDuration: 3500,
  },
}

function ToastItem({ item, onDismiss }) {
  const style = VARIANT_STYLES[item.type] || VARIANT_STYLES.info
  const { Icon } = style

  return (
    <div
      role={item.type === 'error' || item.type === 'warning' ? 'alert' : 'status'}
      className={`pointer-events-auto relative w-full max-w-sm overflow-hidden rounded-lg border shadow-lg transition-all duration-200 animate-toast-in ${style.container}`}
    >
      <div className={`absolute left-0 top-0 bottom-0 w-1 ${style.accent}`} />
      <div className="flex items-start gap-3 p-3.5 pl-4">
        <div
          className={`mt-0.5 flex h-6 w-6 flex-shrink-0 items-center justify-center rounded border ${style.iconWrap}`}
        >
          <Icon className="h-3.5 w-3.5" />
        </div>
        <div className="min-w-0 flex-1">
          <div className={`text-xs font-semibold leading-snug ${style.title}`}>{item.title}</div>
          {item.description && (
            <div className="mt-0.5 text-[11px] leading-relaxed text-text-body break-words">
              {item.description}
            </div>
          )}
        </div>
        <button
          type="button"
          onClick={() => onDismiss(item.id)}
          aria-label="Dismiss notification"
          className="flex-shrink-0 rounded-md p-1 text-text-muted hover:bg-surface-subtle hover:text-text-heading active:scale-95 transition-all focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary/35"
        >
          <X className="h-3.5 w-3.5" />
        </button>
      </div>
    </div>
  )
}

export function ToastProvider({ children }) {
  const [toasts, setToasts] = useState([])
  const timersRef = useRef(new Map())
  const idCounterRef = useRef(0)

  const dismiss = useCallback((id) => {
    const timer = timersRef.current.get(id)
    if (timer) {
      clearTimeout(timer)
      timersRef.current.delete(id)
    }
    setToasts((prev) => prev.filter((t) => t.id !== id))
  }, [])

  useEffect(() => {
    const timers = timersRef.current
    return () => {
      timers.forEach((timer) => clearTimeout(timer))
      timers.clear()
    }
  }, [])

  const push = useCallback(
    ({ type = 'info', title, description = '', duration }) => {
      if (!title) return null
      const style = VARIANT_STYLES[type] || VARIANT_STYLES.info
      const id = `toast-${++idCounterRef.current}-${Date.now()}`
      const ttl = duration ?? style.defaultDuration

      setToasts((prev) => {
        const next = [...prev, { id, type, title, description }]
        if (next.length > MAX_TOASTS) {
          const evicted = next.slice(0, next.length - MAX_TOASTS)
          evicted.forEach((item) => {
            const timer = timersRef.current.get(item.id)
            if (timer) {
              clearTimeout(timer)
              timersRef.current.delete(item.id)
            }
          })
          return next.slice(-MAX_TOASTS)
        }
        return next
      })

      if (ttl > 0) {
        const timer = setTimeout(() => {
          dismiss(id)
        }, ttl)
        timersRef.current.set(id, timer)
      }

      return id
    },
    [dismiss]
  )

  const toast = useMemo(
    () => ({
      show: push,
      dismiss,
      success: (title, description, duration) =>
        push({ type: 'success', title, description, duration }),
      error: (title, description, duration) =>
        push({ type: 'error', title, description, duration }),
      warning: (title, description, duration) =>
        push({ type: 'warning', title, description, duration }),
      info: (title, description, duration) =>
        push({ type: 'info', title, description, duration }),
    }),
    [push, dismiss]
  )

  return (
    <ToastContext.Provider value={toast}>
      {children}
      <div
        aria-live="polite"
        aria-atomic="false"
        className="pointer-events-none fixed top-14 left-3 right-3 z-[60] flex flex-col items-center gap-2 sm:top-auto sm:left-auto sm:bottom-5 sm:right-5 sm:w-[calc(100%-2.5rem)] sm:max-w-sm sm:items-end"
      >
        {toasts.map((item) => (
          <ToastItem key={item.id} item={item} onDismiss={dismiss} />
        ))}
      </div>
    </ToastContext.Provider>
  )
}

export function useToast() {
  const ctx = useContext(ToastContext)
  if (!ctx) throw new Error('useToast must be used inside ToastProvider')
  return ctx
}
