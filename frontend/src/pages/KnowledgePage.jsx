import React, { useEffect, useRef, useState } from 'react'
import { BookOpen, FileText, Loader2, Trash2, Upload } from 'lucide-react'
import { extractApiError, neurorouteApi } from '../api/client'
import { Button } from '../components/Button'
import { StatusBadge } from '../components/StatusBadge'
import { useToast } from '../context/ToastContext'

export function KnowledgePage() {
  const [docs, setDocs] = useState([])
  const [loading, setLoading] = useState(true)
  const [uploading, setUploading] = useState(false)
  const fileRef = useRef(null)
  const toast = useToast()

  const loadDocs = async () => {
    setLoading(true)
    try {
      const res = await neurorouteApi.listKnowledgeDocs()
      setDocs(res.documents || [])
    } catch (err) {
      toast.error('Failed to load Knowledge Base', extractApiError(err))
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    loadDocs()
  }, [])

  const handleUpload = async (e) => {
    const file = e.target.files?.[0]
    if (!file) return
    e.target.value = ''
    setUploading(true)
    try {
      const res = await neurorouteApi.uploadKnowledgeDoc(file)
      toast.success('Document indexed for RAG', `${res.document.filename} (${res.document.chunk_count} chunks)`)
      await loadDocs()
    } catch (err) {
      toast.error('Upload failed', extractApiError(err))
    } finally {
      setUploading(false)
    }
  }

  const handleDelete = async (docUid, filename) => {
    try {
      await neurorouteApi.deleteKnowledgeDoc(docUid)
      toast.info('Removed from Knowledge Base', filename)
      setDocs((prev) => prev.filter((d) => d.doc_uid !== docUid))
    } catch (err) {
      toast.error('Delete failed', extractApiError(err))
    }
  }

  return (
    <div className="h-full overflow-y-auto px-4 py-5 sm:px-6 sm:py-8">
      <div className="mx-auto max-w-4xl space-y-5 sm:space-y-6">
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 border-b border-border-default pb-5">
          <div>
            <div className="flex items-center gap-2">
              <BookOpen className="h-5 w-5 text-primary flex-shrink-0" />
              <h1 className="text-lg sm:text-xl font-semibold text-text-heading">Knowledge Base (RAG Corpus)</h1>
            </div>
            <p className="mt-1 text-xs sm:text-sm text-text-muted">
              Upload PDF, Markdown, CSV, JSON, code, or text files. NeuroRoute indexes overlapping chunks and triggers BM25 retrieval automatically when user questions need them.
            </p>
          </div>

          <div className="w-full sm:w-auto flex-shrink-0">
            <input
              ref={fileRef}
              type="file"
              accept=".pdf,.txt,.md,.csv,.json,.py,.js,.ts"
              onChange={handleUpload}
              className="hidden"
            />
            <Button onClick={() => fileRef.current?.click()} loading={uploading} size="md" className="w-full sm:w-auto">
              <Upload className="h-4 w-4" />
              Upload Document
            </Button>
          </div>
        </div>

        {loading ? (
          <div className="flex items-center gap-2 py-12 text-xs text-text-muted">
            <Loader2 className="h-4 w-4 animate-spin text-primary" />
            Loading indexed documents...
          </div>
        ) : docs.length === 0 ? (
          <div className="rounded-xl border border-border-default bg-white p-8 text-center text-sm text-text-muted">
            No documents in the knowledge base yet. Upload a PDF or text file to enable retrieval grounding.
          </div>
        ) : (
          <div className="space-y-3">
            {docs.map((doc) => (
              <div
                key={doc.doc_uid}
                className="flex items-start sm:items-center justify-between gap-3 sm:gap-4 rounded-xl border border-border-default bg-white p-3.5 sm:p-4 shadow-sm"
              >
                <div className="flex items-start gap-3 min-w-0 flex-1">
                  <div className="rounded-lg border border-border-default bg-surface-subtle p-2 text-primary flex-shrink-0">
                    <FileText className="h-5 w-5" />
                  </div>
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-medium text-sm text-text-heading break-all sm:break-normal sm:truncate">
                        {doc.filename}
                      </span>
                      {doc.is_builtin_sample ? (
                        <StatusBadge tone="active">Built-in Sample</StatusBadge>
                      ) : (
                        <StatusBadge tone="verified">Indexed Upload</StatusBadge>
                      )}
                    </div>
                    <div className="mt-1 font-mono text-[11px] sm:text-xs text-text-muted break-words">
                      {doc.content_type} • {doc.chunk_count} chunk(s) • {doc.char_count.toLocaleString()} chars
                    </div>
                  </div>
                </div>

                <button
                  type="button"
                  onClick={() => handleDelete(doc.doc_uid, doc.filename)}
                  className="flex-shrink-0 rounded-lg p-2 text-text-muted hover:bg-rose-50 hover:text-state-breach transition-colors"
                  title="Delete document"
                  aria-label={`Delete ${doc.filename}`}
                >
                  <Trash2 className="h-4 w-4" />
                </button>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  )
}
