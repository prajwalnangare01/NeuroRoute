import axios from 'axios'

const baseURL = import.meta.env.VITE_API_BASE_URL || ''

export function resolveAttachmentUrl(attachment) {
  if (!attachment) return ''
  if (attachment.previewUrl) return attachment.previewUrl
  if (attachment.url) {
    return attachment.url.startsWith('http') ? attachment.url : `${baseURL}${attachment.url}`
  }
  if (attachment.attachment_uid) {
    return `${baseURL}/api/chat/attachments/${attachment.attachment_uid}`
  }
  return ''
}

export const api = axios.create({
  baseURL,
  timeout: 45000,
})

export function extractApiError(err) {
  const data = err?.response?.data
  if (data?.detail) {
    return typeof data.detail === 'string' ? data.detail : JSON.stringify(data.detail)
  }
  return err?.message || 'Unexpected network or server error.'
}

export const neurorouteApi = {
  getHealth: () => api.get('/api/health').then((r) => r.data),

  // Chat sessions & adaptive inference
  listSessions: () => api.get('/api/chat/sessions').then((r) => r.data),
  createSession: () => api.post('/api/chat/sessions').then((r) => r.data),
  getSession: (sessionUid) => api.get(`/api/chat/sessions/${sessionUid}`).then((r) => r.data),
  deleteSession: (sessionUid) => api.delete(`/api/chat/sessions/${sessionUid}`).then((r) => r.data),
  sendMessage: ({ query, sessionUid, priority, modelId, mode, budgetUsd, approved, downgradeCheap, files }) => {
    const form = new FormData()
    form.append('query', query || '')
    if (sessionUid) form.append('session_uid', sessionUid)
    if (priority) form.append('priority', priority)
    if (modelId) form.append('model_id', modelId)
    if (mode) form.append('mode', mode)
    if (budgetUsd !== undefined && budgetUsd !== null) form.append('budget_usd', String(budgetUsd))
    if (approved) form.append('approved', 'true')
    if (downgradeCheap) form.append('downgrade_cheap', 'true')
    for (const file of files || []) {
      form.append('files', file)
    }
    return api.post('/api/chat/send', form).then((r) => r.data)
  },
  streamMessage: async ({ query, sessionUid, priority, modelId, mode, budgetUsd, approved, downgradeCheap, files, onEvent }) => {
    const form = new FormData()
    form.append('query', query || '')
    if (sessionUid) form.append('session_uid', sessionUid)
    if (priority) form.append('priority', priority)
    if (modelId) form.append('model_id', modelId)
    if (mode) form.append('mode', mode)
    if (budgetUsd !== undefined && budgetUsd !== null) form.append('budget_usd', String(budgetUsd))
    if (approved) form.append('approved', 'true')
    if (downgradeCheap) form.append('downgrade_cheap', 'true')
    for (const file of files || []) {
      form.append('files', file)
    }
    const resp = await fetch(`${baseURL}/api/chat/stream`, { method: 'POST', body: form })
    if (!resp.ok) {
      let detail = `HTTP ${resp.status}`
      try {
        const errJson = await resp.json()
        detail = errJson?.detail || detail
      } catch {
        // ignore JSON parse failure
      }
      throw new Error(detail)
    }
    const reader = resp.body.getReader()
    const decoder = new TextDecoder()
    let buffer = ''
    while (true) {
      const { value, done } = await reader.read()
      if (done) break
      buffer += decoder.decode(value, { stream: true })
      const frames = buffer.split('\n\n')
      buffer = frames.pop() || ''
      for (const frame of frames) {
        const dataLine = frame
          .split('\n')
          .find((line) => line.startsWith('data: '))
        if (!dataLine) continue
        const payload = JSON.parse(dataLine.slice(6))
        if (onEvent) onEvent(payload)
      }
    }
  },

  // Knowledge Base (RAG)
  listKnowledgeDocs: () => api.get('/api/knowledge').then((r) => r.data),
  uploadKnowledgeDoc: (file) => {
    const form = new FormData()
    form.append('file', file)
    return api.post('/api/knowledge/upload', form).then((r) => r.data)
  },
  deleteKnowledgeDoc: (docUid) => api.delete(`/api/knowledge/${docUid}`).then((r) => r.data),

  // Fixed vs Adaptive Benchmarks
  listBenchmarks: () => api.get('/api/benchmarks').then((r) => r.data),
  runBenchmark: (mode = 'auto') => api.post('/api/benchmarks/run', { mode }).then((r) => r.data),

  // Live Usage Impact & Cumulative Savings
  getImpact: () => api.get('/api/impact').then((r) => r.data),

  // Settings & Model Registry
  getSettings: () => api.get('/api/settings').then((r) => r.data),
  toggleModel: (modelId, isEnabled) =>
    api.patch(`/api/settings/models/${encodeURIComponent(modelId)}`, { is_enabled: isEnabled }).then((r) => r.data),
  updatePolicy: (payload) => api.put('/api/settings/policy', payload).then((r) => r.data),
  updateExecutionControls: (payload) => api.put('/api/settings/controls', payload).then((r) => r.data),
  clearCache: () => api.delete('/api/settings/cache').then((r) => r.data),
}
