import React, { useCallback, useEffect, useState } from 'react'
import { BrowserRouter, Navigate, Route, Routes, useNavigate, useLocation } from 'react-router-dom'
import { neurorouteApi } from './api/client'
import { AppShell } from './components/AppShell'
import { ToastProvider, useToast } from './context/ToastContext'
import { BenchmarkPage } from './pages/BenchmarkPage'
import { ChatPage } from './pages/ChatPage'
import { KnowledgePage } from './pages/KnowledgePage'
import { SettingsPage } from './pages/SettingsPage'

function NeuroRouteAppContent() {
  const [sessions, setSessions] = useState([])
  const [health, setHealth] = useState(null)
  const navigate = useNavigate()
  const location = useLocation()
  const toast = useToast()

  const activeSessionUid = location.pathname.startsWith('/chat/')
    ? location.pathname.replace('/chat/', '')
    : null

  const refreshSidebar = useCallback(async () => {
    try {
      const [sessRes, healthRes] = await Promise.all([
        neurorouteApi.listSessions(),
        neurorouteApi.getHealth(),
      ])
      setSessions(sessRes.sessions || [])
      setHealth(healthRes)
    } catch {
      // Backend might still be starting up; individual pages surface actionable errors.
    }
  }, [])

  useEffect(() => {
    refreshSidebar()
  }, [refreshSidebar])

  const handleSessionUpdated = useCallback((updatedSession) => {
    if (!updatedSession) return
    setSessions((prev) => {
      const filtered = prev.filter((s) => s.session_uid !== updatedSession.session_uid)
      return [updatedSession, ...filtered]
    })
  }, [])

  const handleDeleteSession = async (uid) => {
    try {
      await neurorouteApi.deleteSession(uid)
      setSessions((prev) => prev.filter((s) => s.session_uid !== uid))
      if (activeSessionUid === uid) navigate('/')
    } catch {
      toast.error('Delete failed', 'Could not delete conversation.')
    }
  }

  return (
    <AppShell
      sessions={sessions}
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
        <Route path="/knowledge" element={<KnowledgePage />} />
        <Route path="/benchmarks" element={<BenchmarkPage />} />
        <Route path="/settings" element={<SettingsPage />} />
        <Route path="*" element={<Navigate to="/" replace />} />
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
