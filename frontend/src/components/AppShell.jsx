import React, { useState } from 'react'
import { NavLink, useNavigate } from 'react-router-dom'
import {
  Activity,
  BookOpen,
  Calculator,
  GitBranch,
  History,
  LayoutDashboard,
  Menu,
  Play,
  Scale,
  Settings,
  Sparkles,
  X,
} from 'lucide-react'
import { useEvaluation } from '../context/EvaluationContext'
import { StatusBadge } from './StatusBadge'

const NAV_ITEMS = [
  { to: '/', label: 'Overview Dashboard', icon: LayoutDashboard },
  { to: '/playground', label: 'AI Playground', icon: Sparkles, badge: 'Evaluate' },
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

  const dbOk = Boolean(health?.database_connected)
  const geminiOk = Boolean(health?.gemini_configured)

  return (
    <div className="min-h-screen bg-canvas-bg text-text-body">
      {/* Mobile Drawer Backdrop */}
      {mobileOpen && (
        <div
          className="fixed inset-0 bg-slate-900/30 z-40 lg:hidden"
          onClick={() => setMobileOpen(false)}
        />
      )}

      {/* Fixed Sidebar matching Stitch Kinetic Clarity */}
      <aside
        className={`fixed left-0 top-0 h-screen w-72 bg-white z-50 flex flex-col justify-between border-r border-border-subtle transition-transform duration-200 ${
          mobileOpen ? 'translate-x-0' : '-translate-x-full lg:translate-x-0'
        }`}
      >
        <div className="flex flex-col flex-1 min-h-0">
          <div className="h-16 px-4 flex items-center justify-between border-b border-border-subtle">
            <div className="flex items-center gap-2.5">
              <div className="w-8 h-8 rounded-lg bg-sky-50 border border-sky-200 flex items-center justify-center text-primary">
                <Activity className="w-4 h-4" />
              </div>
              <div>
                <div className="flex items-center gap-1.5">
                  <span className="text-[17px] font-bold tracking-tight text-text-heading">
                    NeuroRoute
                  </span>
                  <span className="font-mono text-[9px] uppercase px-1.5 py-0.5 rounded bg-sky-50 text-sky-700 font-semibold border border-sky-200">
                    EVAL-ENGINE
                  </span>
                </div>
                <div className="font-mono text-[10px] text-text-muted">
                  Gemini + Math Ranking
                </div>
              </div>
            </div>
            <button
              type="button"
              onClick={() => setMobileOpen(false)}
              className="lg:hidden p-1 text-text-muted hover:text-text-heading"
            >
              <X className="w-5 h-5" />
            </button>
          </div>

          <nav className="flex-1 px-3 py-4 space-y-1 overflow-y-auto">
            {NAV_ITEMS.map(({ to, label, icon: Icon, badge }) => (
              <NavLink
                key={to}
                to={to}
                end={to === '/'}
                onClick={() => setMobileOpen(false)}
                className={({ isActive }) =>
                  `flex items-center justify-between px-3 py-2 rounded text-sm transition-colors ${
                    isActive
                      ? 'bg-sky-50 text-sky-700 font-semibold border-l-2 border-primary'
                      : 'text-text-muted hover:bg-slate-50 hover:text-text-heading font-medium'
                  }`
                }
              >
                <div className="flex items-center gap-2.5">
                  <Icon className="w-4 h-4 flex-shrink-0" />
                  <span>{label}</span>
                </div>
                {badge && (
                  <span className="font-mono text-[10px] uppercase px-1.5 py-0.5 rounded bg-emerald-50 text-emerald-700 border border-emerald-200">
                    {badge}
                  </span>
                )}
              </NavLink>
            ))}
          </nav>
        </div>

        {/* Bottom Honest System Status */}
        <div className="p-3 border-t border-border-subtle bg-slate-50/70 space-y-2.5">
          <div className="p-3 rounded-lg bg-white border border-border-subtle space-y-1.5">
            <div className="flex items-center justify-between font-mono text-[10px] uppercase text-text-muted">
              <span>System Status</span>
              <span
                className={`w-2 h-2 rounded-full ${
                  dbOk ? 'bg-emerald-500' : 'bg-amber-500'
                }`}
              />
            </div>
            <div className="flex items-center justify-between text-xs">
              <span className="text-text-muted">Supabase DB</span>
              <span className={`font-mono font-semibold ${dbOk ? 'text-state-verified' : 'text-state-risk'}`}>
                {dbOk ? 'Connected' : 'Degraded'}
              </span>
            </div>
            <div className="flex items-center justify-between text-xs">
              <span className="text-text-muted">Gemini API</span>
              <span className={`font-mono font-semibold ${geminiOk ? 'text-state-verified' : 'text-state-risk'}`}>
                {geminiOk ? 'Configured' : 'Demo Only'}
              </span>
            </div>
          </div>

          <div className="flex items-center justify-between px-1">
            <div className="text-[11px] text-text-muted font-mono">
              {health?.gemini_analyzer_model || 'gemini-2.5-flash'}
            </div>
            <StatusBadge tone={geminiOk ? 'verified' : 'risk'} showPip={false}>
              {geminiOk ? 'Live Ready' : 'Zero-Quota'}
            </StatusBadge>
          </div>
        </div>
      </aside>

      {/* Main Content Area */}
      <div className="lg:pl-72">
        <header className="fixed top-0 left-0 lg:left-72 right-0 h-16 bg-white/95 backdrop-blur border-b border-border-subtle z-30 px-4 lg:px-6 flex items-center justify-between gap-3">
          <div className="flex items-center gap-3 min-w-0">
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              className="lg:hidden p-1.5 rounded border border-border-subtle text-text-heading"
            >
              <Menu className="w-5 h-5" />
            </button>
            <div className="flex items-center gap-2 font-mono text-xs text-text-muted truncate">
              <span className="text-text-heading font-semibold">NeuroRoute</span>
              <span>/</span>
              <span className="truncate">
                {activeEvaluation
                  ? `Active: ${activeEvaluation.evaluation_uid} (${activeEvaluation.ranking?.recommended_model_id || 'ranked'})`
                  : 'Gemini Evaluator & Mathematical Ranker'}
              </span>
            </div>
          </div>

          <div className="flex items-center gap-2 flex-shrink-0">
            <button
              type="button"
              onClick={() => navigate('/playground')}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 bg-primary hover:bg-primary-dark text-white rounded text-xs font-semibold transition-colors"
            >
              <Play className="w-3.5 h-3.5" />
              <span>Evaluate Query</span>
            </button>
          </div>
        </header>

        <main className="pt-16 min-h-screen">
          <div className="max-w-[1440px] mx-auto p-4 lg:p-6 space-y-5">{children}</div>
        </main>
      </div>
    </div>
  )
}
