import React, { useEffect, useRef, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import {
  AlertCircle,
  ArrowUp,
  CheckCircle2,
  Cpu,
  FileText,
  GitBranch,
  Image as ImageIcon,
  Loader2,
  Music,
  Paperclip,
  Sparkles,
  ThumbsDown,
  ThumbsUp,
  X,
  Zap,
} from 'lucide-react'
import { extractApiError, neurorouteApi } from '../api/client'
import { ComposerMenu } from '../components/ComposerMenu'
import { MarkdownContent } from '../components/MarkdownContent'
import { RouteDrawer } from '../components/RouteDrawer'
import { StatusBadge } from '../components/StatusBadge'
import { useToast } from '../context/ToastContext'

const STARTER_PROMPTS = [
  {
    title: 'Simple Query (Small Model)',
    prompt: 'What is the capital of Japan and what time zone is it in?',
    tag: 'Fast Path',
  },
  {
    title: 'Knowledge Base RAG',
    prompt: 'According to the Apex Cloud SLA policy documentation, what is the uptime target, P1 escalation SLA, and refund window?',
    tag: 'BM25 RAG',
  },
  {
    title: 'Math & Code Verification',
    prompt: 'Calculate 15% of 240 and validate this JSON: ```json\n{"service": "neuroroute", "tiers": ["small", "medium", "large"]}\n```',
    tag: 'Tools + Model',
  },
  {
    title: 'High-Risk Architecture',
    prompt: 'Design and verify a fault-tolerant production security architecture for multi-tenant RAG inference with rate limiting and audit trails.',
    tag: 'Multi-Model Verify',
  },
]

const PLUS_STARTER_PROMPTS = [
  {
    title: 'CSS Edit + Full 404 Page',
    prompt: 'Change an h1 heading color to red in CSS AND build a complete responsive React 404 NotFound page component with a Back to Home button.',
    tag: 'Small + Large Parallel',
  },
  {
    title: 'SLA Lookup + Math + Controls',
    prompt: 'Look up the Apex Cloud SLA uptime target, calculate 15% of 240, and recommend 3 rate-limiting safeguards for multi-tenant APIs.',
    tag: 'RAG + Tools + Large',
  },
  {
    title: 'JSON Check + Python Helper',
    prompt: 'Validate this JSON: ```json\n{"service": "neuroroute", "parallel": true}\n``` AND write an async Python retry decorator with exponential backoff.',
    tag: 'Validator + Code Model',
  },
  {
    title: 'Summary + Dockerfile',
    prompt: 'Summarize the difference between adaptive routing and static routing in 2 sentences AND write a production multi-stage Dockerfile for FastAPI.',
    tag: 'Easy + Medium Parallel',
  },
]

function AttachmentChip({ file, onRemove }) {
  const isImg = file.type?.startsWith('image/') || /\.(png|jpe?g|webp|gif)$/i.test(file.name)
  const isAudio = file.type?.startsWith('audio/') || /\.(mp3|wav|ogg|m4a)$/i.test(file.name)
  const Icon = isImg ? ImageIcon : isAudio ? Music : FileText

  return (
    <div className="inline-flex items-center gap-1.5 rounded-lg border border-border-default bg-surface-subtle px-2.5 py-1 text-xs text-text-heading">
      <Icon className="h-3.5 w-3.5 text-primary flex-shrink-0" />
      <span className="max-w-[180px] truncate">{file.name}</span>
      {onRemove && (
        <button
          type="button"
          onClick={onRemove}
          className="rounded p-0.5 text-text-muted hover:text-state-breach"
          aria-label={`Remove ${file.name}`}
        >
          <X className="h-3 w-3" />
        </button>
      )}
    </div>
  )
}

function TypewriterMarkdown({ content = '', animate = false, initialCount = 0, onProgress, onComplete }) {
  const [visibleLen, setVisibleLen] = useState(() => (animate ? Math.min(initialCount, content.length) : content.length))
  const onProgressRef = useRef(onProgress)
  const onCompleteRef = useRef(onComplete)
  onProgressRef.current = onProgress
  onCompleteRef.current = onComplete

  useEffect(() => {
    if (!animate) {
      setVisibleLen(content.length)
      return
    }
    if (visibleLen >= content.length) {
      if (content.length > 0 && onCompleteRef.current) onCompleteRef.current()
      return
    }
    const timer = setTimeout(() => {
      const remaining = content.length - visibleLen
      const step = Math.max(2, Math.min(8, Math.ceil(remaining / 18)))
      const next = Math.min(content.length, visibleLen + step)
      setVisibleLen(next)
      if (onProgressRef.current) onProgressRef.current(next)
      if (next >= content.length && onCompleteRef.current) onCompleteRef.current()
    }, 16)
    return () => clearTimeout(timer)
  }, [animate, content, visibleLen])

  const renderedText = animate ? content.slice(0, visibleLen) : content
  const isStillTyping = animate && visibleLen < content.length

  return (
    <div className="relative">
      <MarkdownContent content={renderedText} />
      {isStillTyping && (
        <span className="inline-block ml-0.5 h-4 w-1.5 align-middle bg-primary animate-pulse rounded-sm" />
      )}
    </div>
  )
}

export function ChatPage({ onSessionUpdated, health }) {
  const { sessionUid } = useParams()
  const navigate = useNavigate()
  const toast = useToast()

  const [messages, setMessages] = useState([])
  const [loadingThread, setLoadingThread] = useState(false)
  const [sending, setSending] = useState(false)
  const [liveStages, setLiveStages] = useState([])
  const [streamingText, setStreamingText] = useState('')
  const [typingState, setTypingState] = useState(null) // { id, startAt }
  const [query, setQuery] = useState('')
  const [routingMode, setRoutingMode] = useState('standard') // 'standard' | 'plus'
  const [priority, setPriority] = useState('')
  const [selectedModel, setSelectedModel] = useState('')
  const [availableModels, setAvailableModels] = useState([])
  const [files, setFiles] = useState([])
  const [configError, setConfigError] = useState('')
  const [selectedTraceMsg, setSelectedTraceMsg] = useState(null)

  const fileInputRef = useRef(null)
  const inputRef = useRef(null)
  const bottomRef = useRef(null)
  const skipNextFetchRef = useRef(null)
  const revealedDuringStreamRef = useRef(0)

  useEffect(() => {
    let active = true
    neurorouteApi
      .getSettings()
      .then((res) => {
        if (!active) return
        setAvailableModels((res?.models || []).filter((m) => m.is_enabled))
      })
      .catch(() => {
        // Health banner handles offline / unconfigured state
      })
    return () => {
      active = false
    }
  }, [health])

  useEffect(() => {
    let active = true
    if (!sessionUid) {
      setMessages([])
      setConfigError('')
      return
    }
    if (skipNextFetchRef.current === sessionUid) {
      skipNextFetchRef.current = null
      return
    }
    setLoadingThread(true)
    neurorouteApi
      .getSession(sessionUid)
      .then((res) => {
        if (!active) return
        setMessages(res.session?.messages || [])
      })
      .catch((err) => {
        if (!active) return
        toast.error('Could not load conversation', extractApiError(err))
        navigate('/')
      })
      .finally(() => {
        if (active) setLoadingThread(false)
      })
    return () => {
      active = false
    }
  }, [sessionUid, navigate, toast])

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages, sending])

  const handleFileChange = (e) => {
    const picked = Array.from(e.target.files || [])
    if (!picked.length) return
    setFiles((prev) => [...prev, ...picked].slice(0, 5))
    e.target.value = ''
  }

  const handleSend = async (overridePrompt = null) => {
    const textToSend = (overridePrompt !== null ? overridePrompt : query).trim()
    if (!textToSend && files.length === 0) return
    if (sending) return

    setConfigError('')
    setSending(true)
    setLiveStages([])
    setStreamingText('')
    setTypingState(null)
    revealedDuringStreamRef.current = 0

    const optimisticAttachments = files.map((f) => ({ filename: f.name, content_type: f.type }))
    const tempUser = {
      id: `temp-${Date.now()}`,
      role: 'user',
      content: textToSend || `Analyze attached file: ${files[0]?.name}`,
      attachments: optimisticAttachments,
    }
    setMessages((prev) => [...prev, tempUser])
    if (overridePrompt === null) setQuery('')
    const attachedFiles = [...files]
    setFiles([])

    try {
      let finalPayload = null
      let streamError = null

      await neurorouteApi.streamMessage({
        query: textToSend,
        sessionUid: sessionUid || undefined,
        priority: selectedModel ? undefined : priority || undefined,
        modelId: selectedModel || undefined,
        mode: routingMode,
        files: attachedFiles,
        onEvent: (evt) => {
          if (evt.type === 'stage') {
            setLiveStages((prev) => {
              const filtered = prev.filter((item) => item.stage !== evt.stage)
              return [...filtered, evt]
            })
          } else if (evt.type === 'token') {
            setStreamingText((prev) => prev + evt.delta)
          } else if (evt.type === 'token_reset') {
            setStreamingText('')
            revealedDuringStreamRef.current = 0
          } else if (evt.type === 'complete') {
            finalPayload = evt
          } else if (evt.type === 'error') {
            streamError = evt
          }
        },
      })

      if (streamError) {
        const err = new Error(streamError.detail || 'Streaming inference failed.')
        err.code = streamError.error_code
        throw err
      }

      if (finalPayload) {
        setTypingState({
          id: finalPayload.assistant_message.id,
          startAt: revealedDuringStreamRef.current,
        })
        setMessages((prev) => [
          ...prev.filter((m) => m.id !== tempUser.id),
          finalPayload.user_message,
          finalPayload.assistant_message,
        ])
        if (onSessionUpdated) onSessionUpdated(finalPayload.session)
        if (!sessionUid && finalPayload.session?.session_uid) {
          skipNextFetchRef.current = finalPayload.session.session_uid
          navigate(`/chat/${finalPayload.session.session_uid}`, { replace: true })
        }
      }
    } catch (err) {
      setMessages((prev) => prev.filter((m) => m.id !== tempUser.id))
      if (overridePrompt === null) setQuery(textToSend)
      setFiles(attachedFiles)

      if (err?.code === 'provider_not_configured') {
        setConfigError(err.message)
      } else {
        toast.error('Inference request failed', extractApiError(err))
      }
    } finally {
      setSending(false)
      setLiveStages([])
      setStreamingText('')
    }
  }

  const handleFeedback = async (msg, rating) => {
    try {
      const res = await neurorouteApi.submitFeedback(msg.id, rating)
      setMessages((prev) => prev.map((m) => (m.id === msg.id ? res.message : m)))
      const offsetLabel =
        res.adaptive_offset !== null && res.adaptive_offset !== undefined
          ? `Model adaptive offset: ${res.adaptive_offset >= 0 ? '+' : ''}${res.adaptive_offset}`
          : 'Feedback saved'
      toast.success(rating === 1 ? 'Marked helpful' : 'Marked needs improvement', offsetLabel)
    } catch (err) {
      toast.error('Could not save feedback', extractApiError(err))
    }
  }

  const handleSelectStarterPrompt = (promptText) => {
    setQuery(promptText)
    requestAnimationFrame(() => {
      const el = inputRef.current
      if (el) {
        el.focus()
        const len = promptText.length
        el.setSelectionRange(len, len)
      }
    })
  }

  const handleKeyDown = (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      handleSend()
    }
  }

  const providers = health?.connected_providers || {}
  const noKeysConfigured = health && !Object.values(providers).some(Boolean)

  const selectedModelObj = availableModels.find((m) => m.model_id === selectedModel)
  const modelOptions = [
    {
      value: '',
      label: 'Auto',
      badge: 'Adaptive',
      description: 'Selects optimal tier, RAG & tools automatically',
    },
    ...availableModels.map((m) => ({
      value: m.model_id,
      label: m.display_name,
      badge: m.tier,
      description: `${m.provider}${m.api_configured ? '' : ' • API key missing'}`,
    })),
  ]

  const priorityOptions = [
    { value: '', label: 'Auto (Default)', description: 'Uses default routing weights' },
    { value: 'balanced', label: 'Balanced', description: 'Quality, speed & cost in balance' },
    { value: 'quality', label: 'Quality', description: 'Prioritizes highest reasoning capability' },
    { value: 'speed', label: 'Speed', description: 'Lowest latency & TTFT first' },
    { value: 'cost', label: 'Cost', description: 'Minimizes USD cost per query' },
  ]
  const activePriorityLabel =
    priorityOptions.find((p) => p.value === priority)?.label.replace(' (Default)', '') || 'Auto'

  return (
    <div className="relative flex h-full flex-col bg-canvas">
      {/* Centered Top Mode Switcher (NeuroRoute vs NeuroRoute Plus Beta) */}
      <div className="z-10 flex flex-col items-center justify-center border-b border-border-default/80 bg-canvas/95 backdrop-blur-sm px-3 py-2">
        <div
          role="tablist"
          aria-label="NeuroRoute inference mode"
          className="inline-flex items-center rounded-xl border border-border-default bg-surface-subtle p-1 shadow-sm"
        >
          <button
            type="button"
            role="tab"
            aria-selected={routingMode === 'standard'}
            onClick={() => setRoutingMode('standard')}
            className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition-all ${
              routingMode === 'standard'
                ? 'bg-white text-text-heading shadow-sm border border-border-default/80'
                : 'text-text-muted hover:text-text-heading border border-transparent'
            }`}
          >
            <Zap className={`h-3.5 w-3.5 ${routingMode === 'standard' ? 'text-primary' : 'text-text-muted'}`} />
            <span>NeuroRoute</span>
          </button>

          <button
            type="button"
            role="tab"
            aria-selected={routingMode === 'plus'}
            onClick={() => setRoutingMode('plus')}
            className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition-all ${
              routingMode === 'plus'
                ? 'bg-white text-text-heading shadow-sm border border-sky-200 ring-1 ring-primary/15'
                : 'text-text-muted hover:text-text-heading border border-transparent'
            }`}
          >
            <Sparkles className={`h-3.5 w-3.5 ${routingMode === 'plus' ? 'text-primary' : 'text-text-muted'}`} />
            <span>NeuroRoute Plus</span>
            <span className="rounded bg-sky-100 px-1.5 py-0.5 font-mono text-[9px] font-semibold uppercase tracking-wider text-primary border border-sky-200">
              Beta
            </span>
          </button>
        </div>

        {routingMode === 'plus' && (
          <div className="mt-1.5 flex flex-wrap items-center justify-center gap-1.5 text-[10px] font-mono text-text-muted">
            <span className="text-primary font-medium">Smart Task Splitting</span>
            <span>•</span>
            <span>Cuts cost & wait time by matching easy and hard parts to the right models</span>
          </div>
        )}
      </div>

      {/* Main Scrollable Chat Stream */}
      <div className="flex-1 overflow-y-auto px-3 py-4 sm:px-4 sm:py-6">
        <div className="mx-auto max-w-3xl space-y-4 sm:space-y-6">
          {(noKeysConfigured || configError) && (
            <div className="rounded-xl border border-amber-200 bg-amber-50/90 p-4 text-xs text-amber-950 shadow-sm">
              <div className="flex items-start gap-3">
                <AlertCircle className="h-4 w-4 text-state-risk flex-shrink-0 mt-0.5" />
                <div className="space-y-1.5 flex-1">
                  <div className="font-semibold">
                    {configError ? 'API Key Needed to Run Live Inference' : 'No AI Provider Keys Detected Yet'}
                  </div>
                  <p className="leading-relaxed text-amber-900">
                    {configError ||
                      'Add at least one free-tier API key (GEMINI_API_KEY and/or GROQ_API_KEY) in backend/.env and restart the backend server to execute live chat queries.'}
                  </p>
                  <div className="flex flex-wrap items-center gap-3 pt-1">
                    <Link to="/settings" className="font-medium text-primary hover:underline">
                      Check Provider Readiness →
                    </Link>
                    <Link to="/benchmarks" className="font-medium text-primary hover:underline">
                      Run Offline Architecture Benchmark →
                    </Link>
                  </div>
                </div>
              </div>
            </div>
          )}

          {loadingThread ? (
            <div className="flex items-center justify-center py-20 text-xs text-text-muted gap-2">
              <Loader2 className="h-4 w-4 animate-spin text-primary" />
              Loading conversation history...
            </div>
          ) : messages.length === 0 ? (
            /* Clean ChatGPT-style Empty State */
            <div className="pt-4 sm:pt-14 text-center space-y-6 sm:space-y-8">
              <div className="space-y-2.5 sm:space-y-3">
                <div className="mx-auto flex h-12 w-12 sm:h-14 sm:w-14 items-center justify-center rounded-2xl border border-border-default bg-white shadow-sm">
                  <img src="/logo.png" alt="NeuroRoute" className="h-8 w-8 sm:h-9 sm:w-9 object-contain" />
                </div>
                <h1 className="text-xl sm:text-2xl font-semibold tracking-tight text-text-heading px-2">
                  {routingMode === 'plus'
                    ? 'Smarter teamwork for big tasks — faster answers at lower cost.'
                    : 'Ask anything. NeuroRoute handles the rest.'}
                </h1>
                <p className="mx-auto max-w-xl text-xs sm:text-sm text-text-muted leading-relaxed px-2">
                  {routingMode === 'plus'
                    ? 'Instead of paying one huge, expensive AI to do everything, NeuroRoute Plus breaks big requests into smaller jobs — a fast, low-cost model handles the easy parts while a stronger model solves the hard parts at the same time, saving both money and wait time.'
                    : 'Every prompt, PDF, image, or code snippet automatically triggers complexity estimation, BM25 RAG retrieval, deterministic tools, mathematical model selection, confidence gating, and automatic escalation in the background.'}
                </p>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-left">
                {(routingMode === 'plus' ? PLUS_STARTER_PROMPTS : STARTER_PROMPTS).map((item) => (
                  <button
                    key={item.title}
                    type="button"
                    onClick={() => handleSelectStarterPrompt(item.prompt)}
                    className="group rounded-xl border border-border-default bg-white p-3.5 hover:border-primary/40 hover:shadow-sm transition-all"
                  >
                    <div className="flex items-center justify-between gap-2 mb-1.5">
                      <span className="text-xs font-semibold text-text-heading group-hover:text-primary">
                        {item.title}
                      </span>
                      <span className="font-mono text-[10px] rounded bg-surface-subtle px-1.5 py-0.5 text-text-muted border border-border-default">
                        {item.tag}
                      </span>
                    </div>
                    <p className="text-xs text-text-muted line-clamp-2 leading-relaxed">{item.prompt}</p>
                  </button>
                ))}
              </div>
            </div>
          ) : (
            /* Message History */
            messages.map((msg) =>
              msg.role === 'user' ? (
                <div key={msg.id} className="flex justify-end">
                  <div className="max-w-[92%] sm:max-w-[85%] rounded-2xl rounded-tr-sm bg-primary px-3.5 py-2.5 sm:px-4 sm:py-3 text-sm text-white shadow-sm space-y-2 break-words">
                    {msg.attachments?.length > 0 && (
                      <div className="flex flex-wrap gap-1.5">
                        {msg.attachments.map((att, idx) => (
                          <span
                            key={`${att.filename}-${idx}`}
                            className="inline-flex items-center gap-1 rounded-md bg-white/15 px-2 py-0.5 text-[11px] font-mono max-w-full"
                          >
                            <FileText className="h-3 w-3 flex-shrink-0" />
                            <span className="truncate">{att.filename}</span>
                          </span>
                        ))}
                      </div>
                    )}
                    <div className="whitespace-pre-wrap leading-relaxed">{msg.content}</div>
                  </div>
                </div>
              ) : (
                <div key={msg.id} className="space-y-2.5 min-w-0">
                  <div className="min-w-0 overflow-hidden rounded-2xl rounded-tl-sm border border-border-default bg-white px-3.5 py-3 sm:px-5 sm:py-4 shadow-sm">
                    <TypewriterMarkdown
                      content={msg.content}
                      animate={typingState?.id === msg.id}
                      initialCount={typingState?.id === msg.id ? typingState.startAt : msg.content.length}
                      onComplete={() => setTypingState((cur) => (cur?.id === msg.id ? null : cur))}
                    />

                    {/* Mandatory Attribution Footer directly below generated answer */}
                    <div className="mt-4 pt-3 border-t border-border-default flex flex-col sm:flex-row sm:flex-wrap sm:items-center justify-between gap-2.5 text-[11px]">
                      <div className="flex flex-wrap items-center gap-2 text-text-muted">
                        <span className="inline-flex items-center gap-1.5 font-medium text-text-heading">
                          <Cpu className="h-3.5 w-3.5 text-primary" />
                          Answered by <span className="text-primary">{msg.model_used || 'Unknown'}</span>
                          <span className="font-mono text-[10px] text-text-muted">
                            ({msg.provider_used} • {msg.tier_used})
                          </span>
                        </span>
                        <span>•</span>
                        {msg.route_trace?.ttft_ms ? (
                          <span className="font-mono tabular-nums" title="Time to First Token / Total latency">
                            TTFT {msg.route_trace.ttft_ms}ms · {msg.latency_ms}ms total
                          </span>
                        ) : (
                          <span className="font-mono tabular-nums">{msg.latency_ms} ms</span>
                        )}
                        <span>•</span>
                        <span className="font-mono tabular-nums">${Number(msg.cost_usd || 0).toFixed(6)}</span>
                        <span>•</span>
                        <span className="font-mono tabular-nums">
                          Conf {((msg.confidence_score || 0) * 100).toFixed(0)}%
                        </span>
                        {msg.route_trace?.cache_hit && (
                          <StatusBadge tone="verified" showPip={false}>
                            Cache Hit ({msg.route_trace.cache_match_type === 'semantic'
                              ? `Semantic ${Math.round((msg.route_trace.cache_similarity || 0) * 100)}%`
                              : 'Exact'} • $0.00)
                          </StatusBadge>
                        )}
                        {msg.route_trace?.plan?.manual_model_override && (
                          <StatusBadge tone="active" showPip={false}>
                            Manual Model
                          </StatusBadge>
                        )}
                        {msg.escalated && (
                          <StatusBadge tone="risk" showPip={false}>
                            Escalated from {msg.escalated_from_model}
                          </StatusBadge>
                        )}
                        {msg.route_trace?.mode === 'plus' && msg.route_trace?.branches?.length > 1 && (
                          <StatusBadge tone="active" showPip={false}>
                            {msg.route_trace.branches.length} Branches Parallel
                            {msg.route_trace.parallel_time_saved_ms > 0
                              ? ` (-${msg.route_trace.parallel_time_saved_ms}ms)`
                              : ''}
                          </StatusBadge>
                        )}
                        {!msg.route_trace?.cache_hit && !msg.escalated && msg.early_stopped && (
                          <StatusBadge tone="verified" showPip={false}>
                            Early Stopped
                          </StatusBadge>
                        )}
                      </div>

                      <div className="flex items-center justify-end gap-1.5">
                        <button
                          type="button"
                          onClick={() => handleFeedback(msg, 1)}
                          title="Helpful answer (boosts model routing score)"
                          aria-label="Helpful answer"
                          className={`rounded-md border p-1.5 transition-colors ${
                            msg.user_feedback === 1
                              ? 'border-emerald-300 bg-emerald-50 text-emerald-700'
                              : 'border-border-default bg-surface-subtle text-text-muted hover:text-emerald-700'
                          }`}
                        >
                          <ThumbsUp className="h-3.5 w-3.5" />
                        </button>
                        <button
                          type="button"
                          onClick={() => handleFeedback(msg, -1)}
                          title="Needs improvement (penalizes model routing score)"
                          aria-label="Needs improvement"
                          className={`rounded-md border p-1.5 transition-colors ${
                            msg.user_feedback === -1
                              ? 'border-rose-300 bg-rose-50 text-rose-700'
                              : 'border-border-default bg-surface-subtle text-text-muted hover:text-rose-700'
                          }`}
                        >
                          <ThumbsDown className="h-3.5 w-3.5" />
                        </button>

                        {msg.route_trace && (
                          <button
                            type="button"
                            onClick={() => setSelectedTraceMsg(msg)}
                            className="inline-flex items-center gap-1 rounded-md border border-border-default bg-surface-subtle px-2.5 py-1.5 font-medium text-text-heading hover:border-primary/40 hover:text-primary transition-colors"
                          >
                            <GitBranch className="h-3 w-3" />
                            Inspect Route
                          </button>
                        )}
                      </div>
                    </div>
                  </div>
                </div>
              )
            )
          )}

          {sending && (
            <div className="rounded-2xl rounded-tl-sm border border-border-default bg-white px-5 py-4 shadow-sm space-y-3">
              <div className="flex flex-wrap items-center gap-1.5">
                {liveStages.length === 0 ? (
                  <span className="inline-flex items-center gap-2 text-xs text-text-muted">
                    <Loader2 className="h-3.5 w-3.5 animate-spin text-primary" />
                    Starting adaptive inference pipeline...
                  </span>
                ) : (
                  liveStages.map((s) => (
                    <span
                      key={s.stage}
                      className={`inline-flex items-center gap-1 rounded-md border px-2 py-0.5 font-mono text-[10px] ${
                        s.status === 'done'
                          ? 'border-emerald-200 bg-emerald-50 text-emerald-800'
                          : 'border-sky-200 bg-sky-50 text-primary'
                      }`}
                    >
                      {s.status === 'done' ? (
                        <CheckCircle2 className="h-3 w-3 text-emerald-600" />
                      ) : (
                        <Loader2 className="h-3 w-3 animate-spin" />
                      )}
                      {s.label}
                    </span>
                  ))
                )}
              </div>
              {streamingText && (
                <TypewriterMarkdown
                  content={streamingText}
                  animate={true}
                  initialCount={0}
                  onProgress={(len) => {
                    revealedDuringStreamRef.current = len
                  }}
                />
              )}
            </div>
          )}

          <div ref={bottomRef} />
        </div>
      </div>

      {/* Sticky ChatGPT-style Input Composer */}
      <div className="border-t border-border-default bg-canvas px-2.5 py-2.5 pb-[max(0.625rem,env(safe-area-inset-bottom))] sm:px-4 sm:py-3.5">
        <div className="mx-auto max-w-3xl">
          <div className="rounded-2xl border border-border-default bg-white p-2 sm:p-2.5 shadow-sm focus-within:border-primary/50 focus-within:ring-2 focus-within:ring-primary/15 transition-all">
            {files.length > 0 && (
              <div className="flex flex-wrap gap-1.5 px-1.5 pb-2">
                {files.map((file, idx) => (
                  <AttachmentChip
                    key={`${file.name}-${idx}`}
                    file={file}
                    onRemove={() => setFiles((prev) => prev.filter((_, i) => i !== idx))}
                  />
                ))}
              </div>
            )}

            <textarea
              ref={inputRef}
              rows={2}
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              onKeyDown={handleKeyDown}
              placeholder="Ask NeuroRoute"
              className="w-full resize-none bg-transparent px-2 py-1 text-base sm:text-sm text-text-heading placeholder:text-text-muted focus:outline-none"
            />

            <div className="mt-1.5 flex items-center justify-between gap-2 px-1">
              <div className="flex flex-1 min-w-0 flex-wrap items-center gap-1">
                <input
                  ref={fileInputRef}
                  type="file"
                  multiple
                  accept=".pdf,.txt,.md,.csv,.json,.py,.js,.ts,.png,.jpg,.jpeg,.webp,.mp3,.wav,.ogg"
                  onChange={handleFileChange}
                  className="hidden"
                />
                <button
                  type="button"
                  onClick={() => fileInputRef.current?.click()}
                  aria-label="Attach files"
                  title="Attach PDF, document, code, image, or audio"
                  className="inline-flex h-7 w-7 items-center justify-center rounded-full text-text-muted hover:bg-slate-100 hover:text-text-heading transition-colors flex-shrink-0 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary/35"
                >
                  <Paperclip className="h-3.5 w-3.5" />
                </button>

                <ComposerMenu
                  value={selectedModel}
                  onChange={setSelectedModel}
                  options={modelOptions}
                  icon={Cpu}
                  triggerLabel={selectedModelObj ? selectedModelObj.display_name : 'Auto'}
                  menuTitle="Choose Model"
                  ariaLabel="Select model"
                  align="left"
                />

                <ComposerMenu
                  value={priority}
                  onChange={setPriority}
                  options={priorityOptions}
                  icon={Sparkles}
                  triggerLabel={priority ? activePriorityLabel : 'Priority'}
                  menuTitle="Routing Priority"
                  ariaLabel="Routing priority"
                  disabled={Boolean(selectedModel)}
                  title={
                    selectedModel
                      ? 'Priority scoring applies when Model is set to Auto'
                      : 'Select routing priority policy'
                  }
                  align="right"
                />
              </div>

              <button
                type="button"
                disabled={sending || (!query.trim() && files.length === 0)}
                onClick={() => handleSend()}
                aria-label="Send message"
                className="inline-flex h-9 w-9 flex-shrink-0 items-center justify-center rounded-full bg-primary text-white shadow-sm hover:bg-primary-hover disabled:opacity-35 disabled:pointer-events-none transition-all active:scale-95"
              >
                {sending ? <Loader2 className="h-4 w-4 animate-spin" /> : <ArrowUp className="h-4 w-4" />}
              </button>
            </div>
          </div>
          <div className="mt-1.5 hidden sm:block text-center font-mono text-[10px] text-text-muted">
            NeuroRoute dynamically selects models, RAG, tools, and verification per query.
          </div>
        </div>
      </div>

      {/* Expandable Route Inspector Drawer */}
      <RouteDrawer message={selectedTraceMsg} onClose={() => setSelectedTraceMsg(null)} />
    </div>
  )
}
