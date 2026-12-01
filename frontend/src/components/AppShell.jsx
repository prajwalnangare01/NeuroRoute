import React, { useEffect, useState } from 'react'
import { NavLink, useNavigate } from 'react-router-dom'
import {
  BookOpen,
  Calculator,
  GitBranch,
  History,
  LayoutDashboard,
  Menu,
  Play,
  Scale,
  Search,
  Settings,
  Sparkles,
  X,
} from 'lucide-react'
import { useEvaluation } from '../context/EvaluationContext'
import { Button } from './Button'
import { StatusBadge } from './StatusBadge'

const NAV_ITEMS = [
  { to: '/', label: 'Overview Dashboard', icon: LayoutDashboard },
  { to: '/playground', label: 'AI Playground', icon: Sparkles, badge: 'Interactive' },
  { to: '/comparison', label: 'Model Comparison', icon: Scale },
  { to: '/decision-visualizer', label: 'Decision Visualizer', icon: Calculator },
  { to: '/route-visualizer', label: 'Route Visualizer', icon: GitBranch },
  { to: '/history', label: 'Query History', icon: History },
  { to: '/catalogue', label: 'Model Catalogue', icon: BookOpen },
  { to: '/settings', label: 'Settings', icon: Settings },
]

export function AppShell({ children }) {
  const { health, activeEvaluation } = useEvaluation()
  const navigate = useNavigate()
  const [mobileOpen, setMobileOpen] = useState(false)
  const [quickOpen, setQuickOpen] = useState(false)
  const [quickQuery, setQuickQuery] = useState('')

  const dbOk = Boolean(health?.database_connected)
  const geminiOk = Boolean(health?.gemini_configured)

  useEffect(() => {
    const onKeyDown = (e) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault()
        setQuickOpen((prev) => !prev)
      }
      if (e.key === 'Escape') setQuickOpen(false)
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [])

  const filteredNav = NAV_ITEMS.filter((item) =>
    item.label.toLowerCase().includes(quickQuery.toLowerCase())
  )

  return (
    <div className="min-h-screen bg-canvas-bg text-text-body">
      {mobileOpen && (
        <div
          className="fixed inset-0 bg-slate-900/30 z-40 lg:hidden"
          onClick={() => setMobileOpen(false)}
        />
      )}

      {/* Quick Inspect Command Modal (⌘K) */}
      {quickOpen && (
        <div
          className="fixed inset-0 z-50 bg-slate-900/30 backdrop-blur-[1px] flex items-start justify-center pt-24 px-4"
          onClick={() => setQuickOpen(false)}
        >
          <div
            className="w-full max-w-lg rounded-xl bg-white border border-border-strong shadow-xl overflow-hidden"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-center gap-2 px-4 py-3 border-b border-border-subtle">
              <Search className="w-4 h-4 text-text-muted" />
              <input
                autoFocus
                type="text"
                value={quickQuery}
                onChange={(e) => setQuickQuery(e.target.value)}
                placeholder="Jump to page or inspector..."
                className="w-full text-sm text-text-heading focus:outline-none"
              />
              <kbd className="px-1.5 py-0.5 rounded bg-surface-subtle text-[10px] font-mono text-text-muted">
                ESC
              </kbd>
            </div>
            <div className="p-2 max-h-72 overflow-y-auto divide-y divide-border-subtle/50">
              {filteredNav.map(({ to, label, icon: Icon }) => (
                <button
                  key={to}
                  type="button"
                  onClick={() => {
                    navigate(to)
                    setQuickOpen(false)
                    setQuickQuery('')
                  }}
                  className="w-full flex items-center justify-between px-3 py-2.5 rounded-md hover:bg-sky-50/80 text-left text-xs font-medium text-text-heading transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary/35"
                >
                  <span className="flex items-center gap-2.5">
                    <Icon className="w-4 h-4 text-primary" />
                    {label}
                  </span>
                  <span className="font-mono text-[10px] text-text-muted">{to}</span>
                </button>
              ))}
            </div>
          </div>
        </div>
      )}

      {/* Fixed Sidebar matching Stitch Kinetic Clarity */}
      <aside
        className={`fixed left-0 top-0 h-screen w-72 bg-white z-50 flex flex-col justify-between border-r border-border-subtle shadow-sm transition-transform duration-200 ${
          mobileOpen ? 'translate-x-0' : '-translate-x-full lg:translate-x-0'
        }`}
      >
        <div className="flex flex-col flex-1 min-h-0">
          <div className="h-16 px-4 flex items-center justify-between border-b border-border-subtle bg-white">
            <div className="flex items-center gap-2.5">
              <div className="w-9 h-9 rounded-lg bg-white border border-border-subtle p-1 flex items-center justify-center flex-shrink-0 shadow-sm">
                <img
                  src="/logo.png"
                  alt="NeuroRoute logo"
                  className="w-full h-full object-contain"
                />
              </div>
              <div className="flex items-center gap-1.5">
                <span className="text-[18px] font-bold tracking-tight text-text-heading">
                  NeuroRoute
                </span>
                <span className="font-mono text-[9px] uppercase px-1.5 py-0.5 rounded bg-sky-50 text-sky-700 font-bold border border-sky-200">
                  KINETIC
                </span>
              </div>
            </div>
            <Button
              variant="ghost"
              size="iconSm"
              onClick={() => setMobileOpen(false)}
              aria-label="Close navigation"
              className="lg:hidden"
            >
              <X className="w-4 h-4" />
            </Button>
          </div>

          <nav className="flex-1 px-3 py-4 space-y-1 overflow-y-auto">
            {NAV_ITEMS.map(({ to, label, icon: Icon, badge }) => (
              <NavLink
                key={to}
                to={to}
                end={to === '/'}
                onClick={() => setMobileOpen(false)}
                className={({ isActive }) =>
                  `flex items-center justify-between px-3 py-2 rounded text-[13px] transition-all ${
                    isActive
                      ? 'bg-sky-50 text-primary font-semibold border-l-2 border-primary shadow-sm'
                      : 'text-text-muted hover:bg-slate-50 hover:text-text-heading font-medium'
                  }`
                }
              >
                <div className="flex items-center gap-2.5">
                  <Icon className="w-[17px] h-[17px] flex-shrink-0" />
                  <span>{label}</span>
                </div>
                {badge && (
                  <span className="inline-flex items-center gap-1 font-mono text-[10px] text-emerald-700 bg-emerald-50 px-1.5 py-0.5 rounded border border-emerald-200">
                    <span className="w-1.5 h-1.5 rounded-full bg-emerald-500 animate-pulse" />
                    {badge}
                  </span>
                )}
              </NavLink>
            ))}
          </nav>
        </div>

        {/* Bottom Stitch-style Engine Status & Mode Card */}
        <div className="p-3 space-y-2.5 border-t border-border-subtle bg-slate-50/70">
          <div className="p-3 rounded-lg bg-white border border-border-subtle shadow-sm space-y-1.5">
            <div className="flex items-center justify-between font-mono text-[10px] text-text-muted">
              <span>ENGINE STATUS</span>
              <span
                className={`w-2 h-2 rounded-full ${
                  dbOk && geminiOk ? 'bg-emerald-500 animate-pulse' : 'bg-amber-500'
                }`}
              />
            </div>
            <div className="font-mono text-[11px] text-text-heading font-semibold flex items-center justify-between">
              <span>Gemini Analyzer</span>
              <span className={geminiOk ? 'text-state-verified' : 'text-state-risk'}>
                {geminiOk ? 'Ready' : 'Demo Mode'}
              </span>
            </div>
            <div className="font-mono text-[11px] text-text-heading font-semibold flex items-center justify-between">
              <span>Supabase DB</span>
              <span className={dbOk ? 'text-state-verified' : 'text-state-risk'}>
                {dbOk ? 'Connected' : 'Preview Only'}
              </span>
            </div>
            <div className="font-mono text-[10px] text-text-muted truncate pt-0.5 border-t border-border-subtle">
              {health?.gemini_analyzer_model || 'gemini-2.5-flash'} · Math Engine v1
            </div>
          </div>

          <div className="flex items-center justify-between pt-0.5">
            <div className="flex items-center gap-2.5 min-w-0">
              <div className="w-8 h-8 rounded-full bg-white flex items-center justify-center p-1 ring-1 ring-border-subtle flex-shrink-0 overflow-hidden">
                <img
                  src="/logo.png"
                  alt="NeuroRoute"
                  className="w-full h-full object-contain"
                />
              </div>
              <div className="min-w-0">
                <div className="text-xs font-semibold text-text-heading truncate">
                  NeuroRoute Core
                </div>
                <div className="font-mono text-[10px] text-text-muted truncate">
                  SNH&apos;26 · SNH-AI-02
                </div>
              </div>
            </div>
            <StatusBadge tone={geminiOk && dbOk ? 'verified' : 'risk'} showPip={false}>
              {geminiOk && dbOk ? 'Live' : 'Demo'}
            </StatusBadge>
          </div>
        </div>
      </aside>

      {/* Top Sticky Telemetry Header + Main Content */}
      <div className="lg:pl-72">
        <header className="fixed top-0 left-0 lg:left-72 right-0 h-16 bg-white/90 backdrop-blur-md border-b border-border-subtle z-40 px-4 lg:px-6 flex items-center justify-between gap-3">
          <div className="flex items-center gap-4 min-w-0">
            <Button
              variant="secondary"
              size="icon"
              onClick={() => setMobileOpen(true)}
              aria-label="Open navigation"
              className="lg:hidden"
            >
              <Menu className="w-4 h-4" />
            </Button>
            <div className="flex items-center gap-2 font-mono text-xs text-text-muted whitespace-nowrap">
              <span className="text-text-heading font-semibold">NeuroRoute</span>
              <span className="text-border-strong">/</span>
              <span className="text-text-heading font-medium">Evaluation Core</span>
            </div>

            <div className="hidden 2xl:flex items-center gap-4 pl-4 border-l border-border-subtle font-mono text-[11px] whitespace-nowrap">
              <div className="flex items-center gap-1.5">
                <span className="text-text-muted">Analyzer:</span>
                <span className="text-primary font-semibold">
                  {health?.gemini_analyzer_model || 'gemini-2.5-flash'}
                </span>
              </div>
              <div className="flex items-center gap-1.5">
                <span className="text-text-muted">Trace:</span>
                <span className="text-state-verified font-semibold">
                  {activeEvaluation ? activeEvaluation.evaluation_uid : 'Ready'}
                </span>
              </div>
              <div className="flex items-center gap-1.5">
                <span className="text-text-muted">Policy:</span>
                <span className="text-state-risk font-semibold">Eval Only</span>
              </div>
            </div>
          </div>

          <div className="flex items-center gap-2 flex-shrink-0">
            <Button
              variant="subtle"
              size="sm"
              onClick={() => setQuickOpen(true)}
              className="hidden sm:inline-flex font-mono text-[11px] font-medium"
            >
              <Search className="w-3.5 h-3.5 text-text-muted" />
              <span>Quick Inspect</span>
              <kbd className="px-1.5 py-0.5 rounded bg-white border border-border-subtle text-text-muted text-[9px] shadow-[0_1px_0_rgba(15,23,42,0.06)]">
                ⌘K
              </kbd>
            </Button>
            <Button
              variant="primary"
              size="sm"
              onClick={() => navigate('/playground')}
              className="font-mono text-[11px]"
            >
              <Play className="w-3.5 h-3.5 fill-current" />
              <span>Test in Playground</span>
            </Button>
          </div>
        </header>

        <main className="pt-16 min-h-screen">
          <div className="max-w-[1440px] mx-auto p-4 lg:p-6 space-y-5">{children}</div>
        </main>
      </div>
    </div>
  )
}
