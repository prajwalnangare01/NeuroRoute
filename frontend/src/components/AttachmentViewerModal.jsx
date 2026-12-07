import React, { useEffect } from 'react'
import { Download, ExternalLink, FileText, Image as ImageIcon, Music, X } from 'lucide-react'
import { resolveAttachmentUrl } from '../api/client'

export function isImageAttachment(att) {
  if (!att) return false
  return (
    att.modality === 'image' ||
    att.content_type?.startsWith('image/') ||
    /\.(png|jpe?g|webp|gif)$/i.test(att.filename || '')
  )
}

export function isPdfAttachment(att) {
  if (!att) return false
  return (
    att.content_type === 'application/pdf' ||
    /\.pdf$/i.test(att.filename || '')
  )
}

export function isAudioAttachment(att) {
  if (!att) return false
  return (
    att.modality === 'audio' ||
    att.content_type?.startsWith('audio/') ||
    /\.(mp3|wav|ogg|m4a|webm|flac)$/i.test(att.filename || '')
  )
}

function formatFileSize(bytes) {
  if (!bytes || bytes <= 0) return ''
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`
}

export function AttachmentViewerModal({ attachment, onClose }) {
  const url = resolveAttachmentUrl(attachment)

  useEffect(() => {
    if (!attachment) return
    const onKeyDown = (e) => {
      if (e.key === 'Escape') onClose?.()
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [attachment, onClose])

  if (!attachment || !url) return null

  const isImg = isImageAttachment(attachment)
  const isPdf = isPdfAttachment(attachment)
  const isAudio = isAudioAttachment(attachment)
  const Icon = isImg ? ImageIcon : isAudio ? Music : FileText

  const metaParts = [
    attachment.page_count ? `${attachment.page_count} ${attachment.page_count === 1 ? 'page' : 'pages'}` : '',
    formatFileSize(attachment.size_bytes),
  ].filter(Boolean)

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/65 p-3 sm:p-6 backdrop-blur-sm"
      onClick={onClose}
      role="dialog"
      aria-modal="true"
      aria-label={`Viewing ${attachment.filename || 'attachment'}`}
    >
      <div
        className="flex max-h-[92vh] w-full max-w-4xl flex-col overflow-hidden rounded-2xl border border-border-default bg-white shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Header */}
        <div className="flex items-center justify-between gap-3 border-b border-border-default px-4 py-3">
          <div className="flex min-w-0 items-center gap-2.5">
            <div className="flex h-8 w-8 flex-shrink-0 items-center justify-center rounded-lg bg-sky-50 text-primary">
              <Icon className="h-4 w-4" />
            </div>
            <div className="min-w-0">
              <h3 className="truncate text-sm font-semibold text-text-heading">
                {attachment.filename || 'Attachment'}
              </h3>
              {metaParts.length > 0 && (
                <p className="text-[11px] font-medium text-text-muted">
                  {metaParts.join(' • ')}
                </p>
              )}
            </div>
          </div>

          <div className="flex flex-shrink-0 items-center gap-1.5">
            <a
              href={url}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex items-center gap-1.5 rounded-lg border border-border-default bg-white px-2.5 py-1.5 text-xs font-medium text-text-heading hover:bg-surface-subtle transition-colors"
              title="Open in new browser tab"
            >
              <ExternalLink className="h-3.5 w-3.5" />
              <span className="hidden sm:inline">Open in tab</span>
            </a>
            <a
              href={url}
              download={attachment.filename || 'attachment'}
              className="inline-flex items-center gap-1.5 rounded-lg border border-border-default bg-white px-2.5 py-1.5 text-xs font-medium text-text-heading hover:bg-surface-subtle transition-colors"
              title="Download file"
            >
              <Download className="h-3.5 w-3.5" />
              <span className="hidden sm:inline">Download</span>
            </a>
            <button
              type="button"
              onClick={onClose}
              className="rounded-lg p-1.5 text-text-muted hover:bg-surface-subtle hover:text-text-heading transition-colors"
              aria-label="Close document viewer"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
        </div>

        {/* Viewer Body */}
        <div className="flex-1 overflow-auto bg-slate-50 p-3 sm:p-4 flex items-center justify-center min-h-[240px]">
          {isImg ? (
            <img
              src={url}
              alt={attachment.filename || 'Attached image'}
              className="max-h-[76vh] max-w-full rounded-lg object-contain shadow-sm bg-white"
            />
          ) : isAudio ? (
            <div className="w-full max-w-md rounded-xl border border-border-default bg-white p-6 text-center shadow-sm space-y-3">
              <Music className="mx-auto h-8 w-8 text-primary" />
              <div className="text-sm font-medium text-text-heading truncate">
                {attachment.filename}
              </div>
              <audio controls src={url} className="w-full" />
            </div>
          ) : (
            <iframe
              src={url}
              title={attachment.filename || (isPdf ? 'PDF Preview' : 'Document Preview')}
              className="h-[74vh] w-full rounded-xl border border-border-default bg-white"
            />
          )}
        </div>
      </div>
    </div>
  )
}
