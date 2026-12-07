import React, { useCallback, useEffect, useState } from 'react'
import { BrowserRouter, Route, Routes, useNavigate, useLocation } from 'react-router-dom'
import { neurorouteApi } from './api/client'
import { AppShell } from './components/AppShell'
import { ToastProvider, useToast } from './context/ToastContext'
import { AboutPage } from './pages/AboutPage'
import { ChatPage } from './pages/ChatPage'
import { ImpactPage } from './pages/ImpactPage'
import { NotFoundPage } from './pages/NotFoundPage'
import { SettingsPage } from './pages/SettingsPage'
import { evictCachedSession, prefetchSession } from './utils/sessionCache'

const SESSIONS_CACHE_KEY = 'neuroroute_sessions_cache'
const HEALTH_CACHE_KEY = 'neuroroute_health_cache'

function readJsonStorage(key, fallback) {
  try {
    const raw = localStorage.getItem(key)
    return raw ? JSON.parse(raw) : fallback
  } catch {
    return fallback
  }
}

function writeJsonStorage(key, value) {
  try {
    localStorage.setItem(key, JSON.stringify(value))
  } catch {
    // Ignore storage quota or private browsing errors
  }
}

function NeuroRouteAppContent() {
  const [sessions, setSessions] = useState(() => readJsonStorage(SESSIONS_CACHE_KEY, []))
  const [sessionsLoading, setSessionsLoading] = useState(true)
  const [health, setHealth] = useState(() => readJsonStorage(HEALTH_CACHE_KEY, null))
  const navigate = useNavigate()
  const location = useLocation()
  const toast = useToast()

  const activeSessionUid = location.pathname.startsWith('/chat/')
    ? location.pathname.replace('/chat/', '')
    : null

  const refreshSidebar = useCallback(async () => {
    const [sessResult, healthResult] = await Promise.allSettled([
      neurorouteApi.listSessions(),
      neurorouteApi.getHealth(),
    ])

    if (sessResult.status === 'fulfilled') {
      const next = sessResult.value.sessions || []
      setSessions(next)
      writeJsonStorage(SESSIONS_CACHE_KEY, next)
      for (const sess of next.slice(0, 3)) {
        prefetchSession(sess.session_uid, sess.updated_at)
      }
    }
    setSessionsLoading(false)

    if (healthResult.status === 'fulfilled') {
      setHealth(healthResult.value)
      writeJsonStorage(HEALTH_CACHE_KEY, healthResult.value)
    }

    return sessResult.status === 'fulfilled' && healthResult.status === 'fulfilled'
  }, [])

  useEffect(() => {
    let active = true
    let retryTimer = null
    let attempts = 0

    const load = () => {
      refreshSidebar().then((ok) => {
        if (!active || ok) return
        attempts += 1
        if (attempts < 8) {
          retryTimer = window.setTimeout(load, 3000)
        }
      })
    }

    load()
    return () => {
      active = false
      if (retryTimer) window.clearTimeout(retryTimer)
    }
  }, [refreshSidebar])

  const handleSessionUpdated = useCallback((updatedSession) => {
    if (!updatedSession) return
    setSessions((prev) => {
      const filtered = prev.filter((s) => s.session_uid !== updatedSession.session_uid)
      const next = [updatedSession, ...filtered]
      writeJsonStorage(SESSIONS_CACHE_KEY, next)
      return next
    })
  }, [])

  const handleDeleteSession = async (uid) => {
    try {
      await neurorouteApi.deleteSession(uid)
      evictCachedSession(uid)
      setSessions((prev) => {
        const next = prev.filter((s) => s.session_uid !== uid)
        writeJsonStorage(SESSIONS_CACHE_KEY, next)
        return next
      })
      if (activeSessionUid === uid) navigate('/')
      return true
    } catch {
      toast.error('Delete failed', 'Could not delete conversation.')
      return false
    }
  }

  return (
    <AppShell
      sessions={sessions}
      sessionsLoading={sessionsLoading}
      activeSessionUid={activeSessionUid}
      health={health}
      onNewChat={() => navigate('/')}
      onDeleteSession={handleDeleteSession}
    >
      <Routes>
        <Route path="/" element={<ChatPage onSessionUpdated={handleSessionUpdated} health={health} />} />
        <Route
          path="/chat/:sessionUid"
          element={<ChatPage onSessionUpdated={handleSessionUpdated} health={health} />}
        />
        <Route path="/about" element={<AboutPage />} />
        <Route path="/impact" element={<ImpactPage />} />
        <Route path="/settings" element={<SettingsPage onSettingsUpdated={refreshSidebar} />} />
        <Route path="*" element={<NotFoundPage />} />
      </Routes>
    </AppShell>
  )
}

export default function App() {
  return (
    <ToastProvider>
      <BrowserRouter>
        <NeuroRouteAppContent />
      </BrowserRouter>
    </ToastProvider>
  )
}
