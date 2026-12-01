import React, { createContext, useCallback, useContext, useEffect, useRef, useState } from 'react'
import { extractApiError, neurorouteApi } from '../api/client'
import { useToast } from './ToastContext'

const EvaluationContext = createContext(null)

export function EvaluationProvider({ children }) {
  const toast = useToast()
  const [health, setHealth] = useState(null)
  const [activeEvaluation, setActiveEvaluation] = useState(null)
  const [loadingEvaluation, setLoadingEvaluation] = useState(false)
  const offlineNotifiedRef = useRef(false)

  const refreshHealth = useCallback(async () => {
    try {
      const data = await neurorouteApi.getHealth()
      setHealth(data)
      offlineNotifiedRef.current = false
      return data
    } catch (err) {
      const offline = {
        status: 'offline',
        database_connected: false,
        gemini_configured: false,
        demo_mode_enabled: false,
      }
      setHealth(offline)
      if (!offlineNotifiedRef.current) {
        offlineNotifiedRef.current = true
        toast.error('Backend Unreachable', extractApiError(err))
      }
      return offline
    }
  }, [toast])

  const loadLatestIfEmpty = useCallback(async () => {
    if (activeEvaluation) return
    try {
      const currentHealth = health || (await refreshHealth())
      if (currentHealth?.database_connected) {
        const hist = await neurorouteApi.getHistory({ limit: 1 })
        if (hist.items?.length > 0) {
          const detail = await neurorouteApi.getHistoryDetail(hist.items[0].evaluation_uid)
          setActiveEvaluation(detail)
          return
        }
      }
      // Fallback to stateless demo preview if DB isn't configured or empty
      if (currentHealth?.demo_mode_enabled !== false) {
        const preview = await neurorouteApi.previewEvaluationDetail('preview_programming')
        setActiveEvaluation(preview)
      }
    } catch (err) {
      toast.error('Could Not Load Evaluation', extractApiError(err))
    }
  }, [activeEvaluation, health, refreshHealth, toast])

  const selectEvaluationByUid = useCallback(
    async (uid) => {
      setLoadingEvaluation(true)
      try {
        const detail = uid.startsWith('preview_')
          ? await neurorouteApi.previewEvaluationDetail(uid)
          : await neurorouteApi.getHistoryDetail(uid)
        setActiveEvaluation(detail)
        return detail
      } catch (err) {
        toast.error('Failed to Load Evaluation', extractApiError(err))
        throw err
      } finally {
        setLoadingEvaluation(false)
      }
    },
    [toast]
  )

  useEffect(() => {
    refreshHealth()
  }, [refreshHealth])

  return (
    <EvaluationContext.Provider
      value={{
        health,
        refreshHealth,
        activeEvaluation,
        setActiveEvaluation,
        selectEvaluationByUid,
        loadLatestIfEmpty,
        loadingEvaluation,
      }}
    >
      {children}
    </EvaluationContext.Provider>
  )
}

export function useEvaluation() {
  const ctx = useContext(EvaluationContext)
  if (!ctx) throw new Error('useEvaluation must be used inside EvaluationProvider')
  return ctx
}
