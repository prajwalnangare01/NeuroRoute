import axios from 'axios'

const baseURL = import.meta.env.VITE_API_BASE_URL || ''

export const api = axios.create({
  baseURL,
  timeout: 30000,
  headers: {
    'Content-Type': 'application/json',
  },
})

export function extractApiError(err) {
  if (err?.response?.data?.detail) {
    const detail = err.response.data.detail
    return typeof detail === 'string' ? detail : JSON.stringify(detail)
  }
  return err?.message || 'Unexpected network or server error.'
}

export const neurorouteApi = {
  getHealth: () => api.get('/api/health').then((r) => r.data),
  getModels: (params) => api.get('/api/models', { params }).then((r) => r.data),
  getSettings: () => api.get('/api/settings').then((r) => r.data),
  updateSettings: (payload) => api.put('/api/settings', payload).then((r) => r.data),
  evaluateQuery: (payload) => api.post('/api/evaluate', payload).then((r) => r.data),
  recalculateEvaluation: (uid, payload) =>
    api.post(`/api/evaluate/${uid}/recalculate`, payload).then((r) => r.data),
  seedDemoSamples: () => api.post('/api/demo/seed').then((r) => r.data),
  getHistory: (params) => api.get('/api/history', { params }).then((r) => r.data),
  getHistoryDetail: (uid) => api.get(`/api/history/${uid}`).then((r) => r.data),
  getOverviewAnalytics: () => api.get('/api/analytics/overview').then((r) => r.data),
}
