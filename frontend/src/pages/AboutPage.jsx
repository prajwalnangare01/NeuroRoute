import React from 'react'
import { useNavigate } from 'react-router-dom'
import {
  ArrowRight,
  BarChart3,
  BookOpen,
  Check,
  Coins,
  Compass,
  FileText,
  Image as ImageIcon,
  Music,
  ShieldAlert,
  Sparkles,
  Zap,
} from 'lucide-react'
import { Button } from '../components/Button'

const HOW_IT_WORKS = [
  {
    num: '01',
    title: 'Checks saved replies',
    desc: 'Repeat questions return immediately at $0 without calling a model.',
  },
  {
    num: '02',
    title: 'Sizes up the task',
    desc: 'Detects if you need files, real math, code checks, or deep thinking.',
  },
  {
    num: '03',
    title: 'Picks the right AI',
    desc: 'Easy tasks use fast low-cost models; harder tasks use stronger AI.',
  },
  {
    num: '04',
    title: 'Checks before replying',
    desc: 'Confident replies stop early; uncertain important answers get verified.',
  },
]

const FEATURES = [
  {
    id: 'plus',
    label: 'NeuroRoute Plus',
    icon: Sparkles,
    headline: 'Splits big prompts so easy and hard parts run together',
    desc: 'Instead of paying one huge AI to handle everything slowly, Plus splits multi-part requests so a fast model solves easy parts while a stronger model handles complex parts at the exact same time.',
    route: '/',
    cta: 'Try Plus in Chat',
  },
  {
    id: 'files',
    label: 'Files & Real Tools',
    icon: BookOpen,
    headline: 'Answers backed by your own files and calculators',
    desc: 'Upload PDFs, notes, code, images, or audio directly in chat. NeuroRoute inspects your attachments and uses real math and syntax checkers instead of guessing.',
    route: '/',
    cta: 'Try Files in Chat',
  },
  {
    id: 'budget',
    label: 'Budget-Aware Execution',
    icon: Coins,
    headline: 'Set a spending cap for every question',
    desc: 'Choose a maximum budget per prompt in Settings (from Ultra-Low $0.0005 up to Auto $0.020 or Custom). NeuroRoute automatically picks models and token limits that stay inside your budget.',
    route: '/settings',
    cta: 'Set Query Budget',
  },
  {
    id: 'approval',
    label: 'Human Approval Mode',
    icon: ShieldAlert,
    headline: 'Ask permission only when a query exceeds your budget',
    desc: 'If your per-query budget covers the suggested model, it runs automatically. Turn on Ask If Over Budget to get a quick Stay in Budget or Run Higher Model prompt over the Chat box only when a task costs more than your cap.',
    route: '/settings',
    cta: 'Configure Permission Mode',
  },
  {
    id: 'impact',
    label: 'Live Savings Tracker',
    icon: BarChart3,
    headline: 'Track every dollar and second saved across your chats',
    desc: 'See how often fast models or cached replies handled your questions, alongside transparent estimated money and time saved compared to always using a large model.',
    route: '/impact',
    cta: 'View Usage Impact',
  },
]

function FeaturePreview({ tabId }) {
  if (tabId === 'plus') {
    return (
      <div className="space-y-3">
        <div className="text-xs font-semibold uppercase tracking-wide text-text-muted">
          Example: Compound Prompt Split
        </div>
        <div className="rounded-lg border border-border-default bg-surface-subtle px-3.5 py-2.5 text-xs text-text-heading">
          &ldquo;Fix my heading color in CSS AND build a responsive 404 page.&rdquo;
        </div>
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
          <div className="rounded-lg border border-emerald-200 bg-emerald-50/70 p-3 space-y-1">
            <div className="text-[11px] font-semibold text-emerald-800">Part 1: CSS tweak</div>
            <div className="text-xs font-medium text-emerald-950 whitespace-nowrap">Fast AI • 0.3s</div>
          </div>
          <div className="rounded-lg border border-sky-200 bg-sky-50/70 p-3 space-y-1">
            <div className="text-[11px] font-semibold text-primary">Part 2: React 404 page</div>
            <div className="text-xs font-medium text-slate-900 whitespace-nowrap">Strong AI • Parallel</div>
          </div>
        </div>
        <div className="text-center text-xs font-medium text-text-muted pt-1">
          Both finish together → stitched into one clean reply
        </div>
      </div>
    )
  }

  if (tabId === 'files') {
    return (
      <div className="space-y-3">
        <div className="text-xs font-semibold uppercase tracking-wide text-text-muted">
          What NeuroRoute Can Ground On
        </div>
        <div className="flex flex-wrap gap-2">
          {[
            { icon: FileText, label: 'PDF & Markdown' },
            { icon: ImageIcon, label: 'Images' },
            { icon: Music, label: 'Audio Clips' },
            { icon: Check, label: 'Exact Math' },
            { icon: Check, label: 'Python / JSON Check' },
            { icon: Check, label: 'Wikipedia Facts' },
          ].map((item) => {
            const Icon = item.icon
            return (
              <span
                key={item.label}
                className="inline-flex items-center gap-1.5 rounded-lg border border-border-default bg-surface-subtle px-3 py-2 text-xs font-medium text-text-heading"
              >
                <Icon className="h-3.5 w-3.5 text-primary" />
                {item.label}
              </span>
            )
          })}
        </div>
        <div className="rounded-lg border border-emerald-200 bg-emerald-50/60 px-3.5 py-2.5 text-xs text-emerald-900">
          Simple chat skips file search completely so you never wait needlessly.
        </div>
      </div>
    )
  }

  if (tabId === 'budget') {
    return (
      <div className="space-y-3">
        <div className="text-xs font-semibold uppercase tracking-wide text-text-muted">
          Example: Economy Cap ($0.0020 / Query)
        </div>
        <div className="space-y-2 text-xs">
          <div className="flex flex-wrap items-center justify-between gap-1.5 rounded-lg border border-border-default bg-surface-subtle px-3.5 py-2 text-text-muted">
            <span>Heavy Large AI</span>
            <span className="text-xs font-medium text-state-breach">Over budget · skipped</span>
          </div>
          <div className="flex flex-wrap items-center justify-between gap-1.5 rounded-lg border border-emerald-200 bg-emerald-50/70 px-3.5 py-2 text-emerald-950 font-medium">
            <span>Fast Small / Medium AI</span>
            <span className="text-xs text-emerald-700 font-semibold">Fits cap · selected</span>
          </div>
        </div>
        <div className="text-[11px] text-text-muted">
          Output token limits also tighten automatically if needed.
        </div>
      </div>
    )
  }

  if (tabId === 'approval') {
    return (
      <div className="space-y-3">
        <div className="text-xs font-semibold uppercase tracking-wide text-text-muted">
          Docked Permission Bar Preview (Over Chat Box)
        </div>
        <div className="overflow-hidden rounded-xl border border-slate-300 bg-white shadow-sm">
          <div className="flex flex-wrap items-center justify-between gap-1.5 border-b border-border-default bg-surface-subtle/80 px-3.5 py-2 text-xs">
            <span className="inline-flex items-center gap-1.5 font-semibold text-text-heading">
              <ShieldAlert className="h-3.5 w-3.5 flex-shrink-0 text-amber-600" />
              <span>Needs higher model ($0.0009) • Above your $0.0005 budget</span>
            </span>
            <span className="text-[11px] font-medium text-text-muted">Budget $0.0005</span>
          </div>
          <div className="px-3.5 py-2.5 flex flex-col sm:flex-row sm:items-center justify-between gap-2">
            <span className="text-[11px] text-text-body">
              Your $0.0005 budget can&apos;t cover GPT-OSS 120B ($0.0009). Run it anyway?
            </span>
            <div className="flex flex-wrap items-center gap-1.5 text-[11px] font-medium">
              <span className="rounded px-2 py-1 text-text-muted">Cancel</span>
              <span className="rounded border border-border-default bg-surface-subtle px-2 py-1 text-text-heading">
                Stay in Budget
              </span>
              <span className="rounded bg-primary px-2.5 py-1 text-white">Run Higher Model (~$0.0009)</span>
            </div>
          </div>
        </div>
      </div>
    )
  }

  return (
    <div className="space-y-3">
      <div className="text-xs font-semibold uppercase tracking-wide text-text-muted">
        Side-by-Side Test Results (6 Prompts)
      </div>
      <div className="space-y-2.5">
        <div className="space-y-1">
          <div className="flex justify-between text-xs font-medium text-text-heading">
            <span>Average Speed Gain</span>
            <span className="text-state-verified font-semibold tabular-nums">84% faster</span>
          </div>
          <div className="h-2.5 w-full rounded-full bg-slate-100 overflow-hidden">
            <div className="h-full w-[84%] rounded-full bg-state-verified" />
          </div>
        </div>
        <div className="space-y-1">
          <div className="flex justify-between text-xs font-medium text-text-heading">
            <span>Total AI Cost Reduction</span>
            <span className="text-state-verified font-semibold tabular-nums">77% cheaper</span>
          </div>
          <div className="h-2.5 w-full rounded-full bg-slate-100 overflow-hidden">
            <div className="h-full w-[77%] rounded-full bg-primary" />
          </div>
        </div>
      </div>
    </div>
  )
}

export function AboutPage() {
  const navigate = useNavigate()

  return (
    <div className="h-full overflow-y-auto px-4 py-6 sm:px-8 sm:py-12">
      <div className="mx-auto max-w-4xl space-y-10 sm:space-y-16">
        {/* 1. Open Editorial Hero + Bold Metrics */}
        <section className="space-y-5 sm:space-y-6">
          <div className="inline-flex items-center gap-1.5 rounded-full border border-sky-200 bg-sky-50 px-3 py-1 text-xs font-medium text-primary">
            <Compass className="h-3.5 w-3.5" />
            About NeuroRoute
          </div>

          <div className="space-y-3">
            <h1 className="text-2xl sm:text-4xl font-semibold tracking-tight text-text-heading leading-tight max-w-2xl">
              The smart AI router that picks the right model for every question.
            </h1>
            <p className="text-sm sm:text-base text-text-muted leading-relaxed max-w-2xl">
              Instead of forcing every prompt through one slow, expensive AI model, NeuroRoute matches each question to the fastest, best-value path and double-checks tricky answers automatically.
            </p>
          </div>

          <div className="flex flex-col sm:flex-row sm:flex-wrap items-stretch sm:items-center gap-2.5 sm:gap-3">
            <Button variant="primary" onClick={() => navigate('/')} className="w-full sm:w-auto">
              <Zap className="h-4 w-4" />
              Start Chatting
            </Button>
            <Button variant="secondary" onClick={() => navigate('/impact')} className="w-full sm:w-auto">
              View Usage Impact
            </Button>
          </div>

          {/* Open typographic stats bar */}
          <div className="grid grid-cols-3 gap-2.5 sm:gap-4 pt-5 sm:pt-6 border-t border-border-default">
            <div>
              <div className="text-xl sm:text-3xl font-semibold text-state-verified tabular-nums">84%</div>
              <div className="text-[11px] sm:text-xs text-text-muted mt-0.5 leading-snug">Faster in live benchmark</div>
            </div>
            <div>
              <div className="text-xl sm:text-3xl font-semibold text-primary tabular-nums">77%</div>
              <div className="text-[11px] sm:text-xs text-text-muted mt-0.5 leading-snug">Lower total AI cost</div>
            </div>
            <div>
              <div className="text-xl sm:text-3xl font-semibold text-text-heading tabular-nums">$0</div>
              <div className="text-[11px] sm:text-xs text-text-muted mt-0.5 leading-snug">Cost on repeat answers</div>
            </div>
          </div>
        </section>

        {/* 2. Distinct Soft-Tinted Section: How It Works */}
        <section className="rounded-2xl bg-sky-50/70 border border-sky-100 p-5 sm:p-8 space-y-5 sm:space-y-6">
          <div className="space-y-1">
            <div className="text-xs font-semibold uppercase tracking-wide text-primary">
              How It Works
            </div>
            <h2 className="text-xl font-semibold text-text-heading">Four quiet steps behind every answer</h2>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-6">
            {HOW_IT_WORKS.map((item) => (
              <div key={item.num} className="space-y-1.5">
                <div className="text-lg font-bold text-primary/80 tabular-nums">{item.num}</div>
                <h3 className="text-sm font-semibold text-text-heading">{item.title}</h3>
                <p className="text-xs text-text-muted leading-relaxed">{item.desc}</p>
              </div>
            ))}
          </div>
        </section>

        {/* 3. Clear, Bold Key Features Section with Prominent Feature Titles */}
        <section id="features" className="border-t-2 border-slate-200 pt-10 space-y-8">
          <div className="space-y-2">
            <h2 className="text-2xl sm:text-3xl font-bold tracking-tight text-text-heading">
              Key Features
            </h2>
            <p className="text-sm sm:text-base text-text-muted max-w-2xl">
              Everything NeuroRoute gives you out of the box — built for speed, lower bills, and transparent control.
            </p>
          </div>

          <div className="space-y-6">
            {FEATURES.map((feat, idx) => {
              const Icon = feat.icon
              return (
                <div
                  key={feat.id}
                  className="grid grid-cols-1 lg:grid-cols-12 gap-5 sm:gap-6 rounded-2xl border border-border-default bg-white p-4 sm:p-7 shadow-sm items-center"
                >
                  <div className="lg:col-span-6 space-y-3">
                    <div className="flex items-center gap-3">
                      <div className="flex h-9 w-9 flex-shrink-0 items-center justify-center rounded-xl bg-primary/10 text-primary border border-sky-200">
                        <Icon className="h-4 w-4" />
                      </div>
                      <h3 className="text-base sm:text-xl font-bold tracking-tight text-text-heading">
                        {idx + 1}. {feat.label}
                      </h3>
                    </div>

                    <div className="text-sm font-semibold text-primary">
                      {feat.headline}
                    </div>

                    <p className="text-sm text-text-muted leading-relaxed">{feat.desc}</p>

                    <div className="pt-1">
                      <button
                        type="button"
                        onClick={() => navigate(feat.route)}
                        className="inline-flex items-center gap-1.5 text-xs font-semibold text-primary hover:underline"
                      >
                        {feat.cta}
                        <ArrowRight className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  </div>

                  <div className="lg:col-span-6 border-t border-border-default pt-4 lg:border-t-0 lg:pt-0 lg:border-l lg:pl-6">
                    <FeaturePreview tabId={feat.id} />
                  </div>
                </div>
              )
            })}
          </div>
        </section>

        {/* 4. Dark Contrast Closing Strip */}
        <section className="rounded-2xl bg-slate-900 text-white p-5 sm:p-8 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div className="space-y-1">
            <h2 className="text-base sm:text-lg font-semibold">Faster answers, lower AI costs — automatically.</h2>
            <p className="text-xs sm:text-sm text-slate-300">
              Intelligent multi-model routing, parallel execution, and transparent cost telemetry in one workspace.
            </p>
          </div>
          <Button variant="primary" onClick={() => navigate('/')} className="w-full sm:w-auto flex-shrink-0">
            <Zap className="h-4 w-4" />
            Open Chat Workspace
          </Button>
        </section>
      </div>
    </div>
  )
}
