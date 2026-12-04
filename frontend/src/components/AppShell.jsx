import React, { useEffect, useState } from 'react'
import { NavLink, useLocation, useNavigate } from 'react-router-dom'
import {
  Activity,
  BarChart3,
  BookOpen,
  Compass,
  Menu,
  MessageSquare,
  Plus,
  Settings,
  Trash2,
  X,
} from 'lucide-react'
import { Button } from './Button'
import { prefetchSession } from '../utils/sessionCache'
import { prefetchSettings } from '../utils/settingsCache'

const UTILITY_NAV = [
  { to: '/about', label: 'About Project', icon: Compass },
  { to: '/knowledge', label: 'Knowledge Base', icon: BookOpen },
  { to: '/benchmarks', label: 'Benchmarks', icon: Activity },
  { to: '/impact', label: 'Usage Impact', icon: BarChart3 },
  { to: '/settings', label: 'Settings & Models', icon: Settings },
]

export function AppShell({
  sessions = [],
  sessionsLoading = false,
  activeSessionUid = null,
  health = null,
  onNewChat,
  onDeleteSession,
  children,
}) {
  const [mobileOpen, setMobileOpen] = useState(false)
  const [pendingDeleteSession, setPendingDeleteSession] = useState(null)
  const [deleting, setDeleting] = useState(false)
  const navigate = useNavigate()
  const location = useLocation()

  useEffect(() => {
    if (!pendingDeleteSession) return
    const onKeyDown = (e) => {
      if (e.key === 'Escape' && !deleting) {
        setPendingDeleteSession(null)
      }
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [pendingDeleteSession, deleting])

  const handleConfirmDelete = async () => {
    if (!pendingDeleteSession || !onDeleteSession || deleting) return
    setDeleting(true)
    try {
      const ok = await onDeleteSession(pendingDeleteSession.session_uid)
      if (ok !== false) {
        setPendingDeleteSession(null)
      }
    } finally {
      setDeleting(false)
    }
  }

  const handleNewChat = () => {
    setMobileOpen(false)
    if (onNewChat) onNewChat()
    navigate('/')
  }

  const handleSelectSession = (uid) => {
    setMobileOpen(false)
    navigate(`/chat/${uid}`)
  }

  const providers = health?.connected_providers || {}
  const liveCount = Object.values(providers).filter(Boolean).length

  const SidebarContent = (
    <div className="flex h-full flex-col bg-white border-r border-border-default">
      {/* Brand header */}
      <div className="flex items-center justify-between px-4 py-3.5 border-b border-border-default">
        <button
          type="button"
          onClick={handleNewChat}
          className="flex items-center gap-2.5 text-left focus:outline-none"
        >
          <img
            src="/logo.png"
            alt="NeuroRoute logo"
            className="h-8 w-8 rounded-lg object-contain border border-border-default bg-surface-subtle p-0.5"
          />
          <div>
            <div className="text-sm font-semibold tracking-tight text-text-heading leading-tight">
              NeuroRoute
            </div>
            <div className="font-mono text-[10px] uppercase tracking-wider text-text-muted">
              Adaptive Inference
            </div>
          </div>
        </button>
        <button
          type="button"
          onClick={() => setMobileOpen(false)}
          className="rounded-md p-1 text-text-muted hover:bg-surface-subtle md:hidden"
          aria-label="Close sidebar"
        >
          <X className="h-4 w-4" />
        </button>
      </div>

      {/* New Chat button */}
      <div className="p-3">
        <button
          type="button"
          onClick={handleNewChat}
          className="flex w-full items-center justify-center gap-2 rounded-lg bg-primary px-3 py-2 text-xs font-medium text-white shadow-sm hover:bg-primary-hover active:scale-[0.99] transition-all"
        >
          <Plus className="h-4 w-4" />
          New Chat
        </button>
      </div>

      {/* Conversation History */}
      <div className="flex-1 overflow-y-auto px-2.5 pb-3">
        <div className="px-2 pb-1.5 font-mono text-[10px] uppercase tracking-wider text-text-muted">
          Conversations
        </div>
        {sessions.length === 0 ? (
          <div className="px-2 py-4 text-xs text-text-muted">
            {sessionsLoading
              ? 'Loading conversations...'
              : 'No conversations yet. Send a prompt to begin adaptive routing.'}
          </div>
        ) : (
          <div className="space-y-1">
            {sessions.map((sess) => {
              const isActive =
                activeSessionUid === sess.session_uid &&
                (location.pathname === '/' || location.pathname.startsWith('/chat'))
              return (
                <div
                  key={sess.session_uid}
                  className={`group flex items-center gap-2 rounded-lg px-2.5 py-2 text-xs transition-colors cursor-pointer ${
                    isActive
                      ? 'bg-sky-50 text-primary font-medium border border-sky-200'
                      : 'text-text-body hover:bg-surface-subtle border border-transparent'
                  }`}
                  onMouseEnter={() => prefetchSession(sess.session_uid, sess.updated_at)}
                  onFocus={() => prefetchSession(sess.session_uid, sess.updated_at)}
                  onClick={() => handleSelectSession(sess.session_uid)}
                >
                  <MessageSquare className="h-3.5 w-3.5 flex-shrink-0 opacity-70" />
                  <div className="min-w-0 flex-1">
                    <div className="truncate">{sess.title || 'New Chat'}</div>
                    {sess.last_model_used && (
                      <div className="truncate font-mono text-[10px] text-text-muted">
                        {sess.last_model_used}
                      </div>
                    )}
                  </div>
                  {onDeleteSession && (
                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation()
                        setPendingDeleteSession(sess)
                      }}
                      title="Delete conversation"
                      aria-label="Delete conversation"
                      className="opacity-100 md:opacity-0 md:group-hover:opacity-100 rounded p-1.5 md:p-1 text-text-muted hover:text-state-breach hover:bg-rose-50 transition-all"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  )}
                </div>
              )
            })}
          </div>
        )}
      </div>

      {/* Bottom Utility Navigation */}
      <div className="border-t border-border-default p-2.5 space-y-1">
        {UTILITY_NAV.map((item) => {
          const Icon = item.icon
          return (
            <NavLink
              key={item.to}
              to={item.to}
              onMouseEnter={() => {
                if (item.to === '/settings') prefetchSettings()
              }}
              onFocus={() => {
                if (item.to === '/settings') prefetchSettings()
              }}
              onClick={() => setMobileOpen(false)}
              className={({ isActive }) =>
                `flex items-center gap-2.5 rounded-lg px-2.5 py-2 text-xs font-medium transition-colors ${
                  isActive
                    ? 'bg-sky-50 text-primary border border-sky-200'
                    : 'text-text-body hover:bg-surface-subtle border border-transparent'
                }`
              }
            >
              <Icon className="h-4 w-4 flex-shrink-0" />
              <span>{item.label}</span>
            </NavLink>
          )
        })}

        {/* Live telemetry pill */}
        <div className="mt-2 rounded-lg border border-border-default bg-surface-subtle px-2.5 py-2">
          <div className="flex items-center justify-between text-[11px]">
            <span className="font-mono uppercase tracking-wider text-text-muted">Providers</span>
            <span className={`font-medium ${liveCount > 0 ? 'text-state-verified' : 'text-state-risk'}`}>
              {liveCount > 0 ? `${liveCount} Live` : 'Needs API Key'}
            </span>
          </div>
          <div className="mt-1 flex items-center justify-between text-[10px] font-mono text-text-muted">
            <span>DB: {health?.database_backend || 'connecting...'}</span>
            <span>{health?.enabled_model_count ?? 0} models</span>
          </div>
        </div>
      </div>
    </div>
  )

  return (
    <div className="flex h-[100dvh] w-full overflow-hidden bg-canvas text-text-body">
      {/* Desktop Sidebar */}
      <aside className="hidden md:block md:w-64 md:flex-shrink-0 h-full">{SidebarContent}</aside>

      {/* Mobile Drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex md:hidden">
          <div className="w-72 max-w-[82vw] h-full shadow-2xl overscroll-contain">{SidebarContent}</div>
          <div
            className="flex-1 bg-slate-900/35 backdrop-blur-[1px]"
            onClick={() => setMobileOpen(false)}
          />
        </div>
      )}

      {/* Main Content Area */}
      <div className="flex flex-1 flex-col min-w-0 h-full">
        {/* Compact mobile top bar */}
        <header className="flex items-center justify-between border-b border-border-default bg-white px-3 py-2 md:hidden flex-shrink-0">
          <button
            type="button"
            onClick={() => setMobileOpen(true)}
            className="inline-flex h-9 w-9 items-center justify-center rounded-lg text-text-heading hover:bg-surface-subtle active:scale-95 transition-all"
            aria-label="Open menu"
          >
            <Menu className="h-5 w-5" />
          </button>
          <button
            type="button"
            onClick={handleNewChat}
            className="flex items-center gap-2 min-w-0"
          >
            <img
              src="/logo.png"
              alt="NeuroRoute"
              className="h-6 w-6 rounded object-contain border border-border-default bg-surface-subtle p-0.5"
            />
            <span className="text-sm font-semibold text-text-heading truncate">NeuroRoute</span>
            <span
              className={`h-2 w-2 rounded-full flex-shrink-0 ${
                liveCount > 0 ? 'bg-emerald-500' : 'bg-amber-500'
              }`}
              title={liveCount > 0 ? `${liveCount} provider(s) live` : 'Needs API key'}
            />
          </button>
          <button
            type="button"
            onClick={handleNewChat}
            className="inline-flex h-9 w-9 items-center justify-center rounded-lg text-primary hover:bg-sky-50 active:scale-95 transition-all"
            aria-label="New Chat"
          >
            <Plus className="h-5 w-5" />
          </button>
        </header>

        <main className="flex-1 min-h-0 overflow-hidden">{children}</main>
      </div>

      {/* Delete Chat Confirmation Modal */}
      {pendingDeleteSession && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 backdrop-blur-[1px] p-4"
          onClick={() => {
            if (!deleting) setPendingDeleteSession(null)
          }}
        >
          <div
            role="dialog"
            aria-modal="true"
            aria-labelledby="delete-chat-title"
            className="w-full max-w-sm rounded-2xl border border-border-default bg-white p-5 shadow-2xl space-y-4"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-start gap-3">
              <div className="flex h-10 w-10 flex-shrink-0 items-center justify-center rounded-xl border border-rose-200 bg-rose-50 text-rose-600">
                <Trash2 className="h-5 w-5" />
              </div>
              <div className="min-w-0 space-y-1">
                <h2 id="delete-chat-title" className="text-sm font-semibold text-text-heading">
                  Delete conversation?
                </h2>
                <p className="text-xs text-text-muted leading-relaxed">
                  Are you sure you want to delete{' '}
                  <span className="font-medium text-text-heading break-words">
                    “{pendingDeleteSession.title || 'New Chat'}”
                  </span>
                  ?
                </p>
              </div>
            </div>

            <div className="flex flex-col-reverse sm:flex-row justify-end gap-2 pt-1">
              <Button
                type="button"
                variant="secondary"
                size="sm"
                disabled={deleting}
                onClick={() => setPendingDeleteSession(null)}
                className="w-full sm:w-auto"
              >
                Cancel
              </Button>
              <Button
                type="button"
                variant="danger"
                size="sm"
                loading={deleting}
                onClick={handleConfirmDelete}
                className="w-full sm:w-auto"
              >
                <Trash2 className="h-3.5 w-3.5" />
                Delete
              </Button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
