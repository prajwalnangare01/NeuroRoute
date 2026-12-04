import React from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { ArrowLeft, Compass, GitBranch, Home } from 'lucide-react'
import { Button } from '../components/Button'
import { StatusBadge } from '../components/StatusBadge'

const QUICK_ROUTES = [
  { to: '/', label: 'Chat' },
  { to: '/knowledge', label: 'Knowledge Base' },
  { to: '/benchmarks', label: 'Benchmarks' },
  { to: '/impact', label: 'Impact' },
  { to: '/settings', label: 'Settings' },
  { to: '/about', label: 'About' },
]

export function NotFoundPage() {
  const location = useLocation()
  const navigate = useNavigate()

  return (
    <div className="h-full overflow-y-auto px-4 py-10 sm:px-6 flex items-center justify-center">
      <div className="w-full max-w-lg rounded-2xl border border-border-default bg-white p-6 sm:p-8 shadow-sm text-center space-y-6">
        <div className="space-y-3">
          <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-xl border border-border-default bg-surface-subtle text-primary">
            <GitBranch className="h-6 w-6" />
          </div>

          <div className="flex justify-center">
            <StatusBadge tone="risk">404 • Route Not Found</StatusBadge>
          </div>

          <h1 className="text-2xl sm:text-3xl font-semibold tracking-tight text-text-heading">
            No matching route in NeuroRoute
          </h1>

          <p className="text-xs sm:text-sm text-text-muted leading-relaxed">
            The path{' '}
            <code className="rounded border border-border-default bg-surface-subtle px-1.5 py-0.5 font-mono text-xs text-text-heading break-all">
              {location.pathname}
            </code>{' '}
            could not be resolved to an active page.
          </p>
        </div>

        <div className="flex flex-col-reverse sm:flex-row items-center justify-center gap-2.5">
          <Button variant="secondary" onClick={() => navigate(-1)} className="w-full sm:w-auto">
            <ArrowLeft className="h-4 w-4" />
            Go Back
          </Button>
          <Button variant="primary" onClick={() => navigate('/')} className="w-full sm:w-auto">
            <Home className="h-4 w-4" />
            Back to Chat
          </Button>
        </div>

        <div className="pt-4 border-t border-border-default space-y-2.5">
          <div className="inline-flex items-center gap-1.5 text-[11px] font-mono uppercase tracking-wider text-text-muted">
            <Compass className="h-3.5 w-3.5 text-primary" />
            Available Routes
          </div>
          <div className="flex flex-wrap items-center justify-center gap-1.5">
            {QUICK_ROUTES.map((route) => (
              <Link
                key={route.to}
                to={route.to}
                className="rounded-md border border-border-default bg-surface-subtle px-2.5 py-1 text-xs font-medium text-text-body hover:border-primary/40 hover:bg-sky-50/70 hover:text-primary transition-colors"
              >
                {route.label}
              </Link>
            ))}
          </div>
        </div>
      </div>
    </div>
  )
}
