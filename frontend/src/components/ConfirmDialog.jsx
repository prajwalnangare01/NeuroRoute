import React, { useEffect, useId } from 'react'
import { Trash2 } from 'lucide-react'
import { Button } from './Button'

export function ConfirmDialog({
  open,
  title,
  description,
  confirmLabel = 'Confirm',
  cancelLabel = 'Cancel',
  loading = false,
  icon: Icon = Trash2,
  onConfirm,
  onCancel,
}) {
  const titleId = useId()

  useEffect(() => {
    if (!open) return
    const onKeyDown = (e) => {
      if (e.key === 'Escape' && !loading && onCancel) {
        onCancel()
      }
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [open, loading, onCancel])

  if (!open) return null

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 backdrop-blur-[1px] p-4 animate-backdrop-in"
      onClick={() => {
        if (!loading && onCancel) onCancel()
      }}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        className="w-full max-w-sm rounded-2xl border border-border-default bg-white p-5 shadow-2xl space-y-4 animate-modal-in"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-start gap-3">
          <div className="flex h-10 w-10 flex-shrink-0 items-center justify-center rounded-xl border border-rose-200 bg-rose-50 text-rose-600">
            <Icon className="h-5 w-5" />
          </div>
          <div className="min-w-0 space-y-1">
            <h2 id={titleId} className="text-sm font-semibold text-text-heading">
              {title}
            </h2>
            <div className="text-xs text-text-muted leading-relaxed">{description}</div>
          </div>
        </div>

        <div className="flex flex-col-reverse sm:flex-row justify-end gap-2 pt-1">
          <Button
            type="button"
            variant="secondary"
            size="sm"
            disabled={loading}
            onClick={onCancel}
            className="w-full sm:w-auto"
          >
            {cancelLabel}
          </Button>
          <Button
            type="button"
            variant="danger"
            size="sm"
            loading={loading}
            onClick={onConfirm}
            className="w-full sm:w-auto"
          >
            <Icon className="h-3.5 w-3.5" />
            {confirmLabel}
          </Button>
        </div>
      </div>
    </div>
  )
}
