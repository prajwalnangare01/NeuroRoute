import React, { createContext, useCallback, useContext, useEffect, useState } from 'react'
import { neurorouteApi } from '../api/client'

const EvaluationContext = createContext(null)

export function EvaluationProvider({ children }) {
  const [health, setHealth] = useState(null)
  const [activeEvaluation, setActiveEvaluation] = useState(null)
  const [loadingEvaluation, setLoadingEvaluation] = useState(false)

  const refreshHealth = useCallback(async () => {
    try {
      const data = await neurorouteApi.getHealth()
      setHealth(data)
    } catch {
      setHealth({
        status: 'offline',
        database_connected: false,
        gemini_configured: false,
        demo_mode_enabled: false,
      })
    }
  }, [])

  const loadLatestIfEmpty = useCallback(async () => {
    if (activeEvaluation) return
    try {
      const hist = await neurorouteApi.getHistory({ limit: 1 })
      if (hist.items?.length > 0) {
        const detail = await neurorouteApi.getHistoryDetail(hist.items[0].evaluation_uid)
        setActiveEvaluation(detail)
      }
    } catch {
      // Backend or DB may not be ready yet; pages handle empty state gracefully
    }
  }, [activeEvaluation])

  const selectEvaluationByUid = useCallback(async (uid) => {
    setLoadingEvaluation(true)
    try {
      const detail = await neurorouteApi.getHistoryDetail(uid)
      setActiveEvaluation(detail)
      return detail
    } finally {
      setLoadingEvaluation(false)
    }
  }, [])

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
