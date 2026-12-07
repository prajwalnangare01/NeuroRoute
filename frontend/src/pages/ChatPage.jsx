import React, { useEffect, useRef, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import {
  AlertCircle,
  ArrowUp,
  CheckCircle2,
  ChevronDown,
  Cpu,
  ExternalLink,
  FileText,
  GitBranch,
  Image as ImageIcon,
  Loader2,
  Music,
  Paperclip,
  ShieldAlert,
  Sparkles,
  X,
  Zap,
} from 'lucide-react'
import { extractApiError, neurorouteApi, resolveAttachmentUrl } from '../api/client'
import {
  AttachmentViewerModal,
  isAudioAttachment,
  isImageAttachment,
} from '../components/AttachmentViewerModal'
import { Button } from '../components/Button'
import { ComposerMenu } from '../components/ComposerMenu'
import { MarkdownContent } from '../components/MarkdownContent'
import { RouteDrawer } from '../components/RouteDrawer'
import { StatusBadge } from '../components/StatusBadge'
import { useToast } from '../context/ToastContext'
import { fetchSessionDeduped, getCachedSession, setCachedSession } from '../utils/sessionCache'
import { fetchSettingsCached, getCachedSettings } from '../utils/settingsCache'

const STARTER_PROMPTS = [
  {
    title: 'Simple Factual Question',
    prompt: 'What is the capital of Japan and what time zone is it in?',
    tag: 'Easy • Small Model',
  },
  {
    title: 'Policy Document Lookup',
    prompt: 'According to the Apex Cloud SLA policy documentation, what is the uptime target, P1 escalation SLA, and refund window?',
    tag: 'Moderate • RAG + Medium',
  },
  {
    title: 'Math & JSON Validation',
    prompt: 'Calculate 15% of 240 and validate this JSON: ```json\n{"service": "neuroroute", "tiers": ["small", "medium", "large"]}\n```',
    tag: 'Moderate • Tools + Model',
  },
  {
    title: 'High-Risk Security Design',
    prompt: 'Design and verify a fault-tolerant production security architecture for multi-tenant RAG inference with rate limiting and audit trails.',
    tag: 'High-Risk • Large + Verify',
  },
]

const PLUS_STARTER_PROMPTS = [
  {
    title: 'CSS Edit + Full 404 Page',
    prompt: 'Change an h1 heading color to red in CSS AND build a complete responsive React 404 NotFound page component with a Back to Home button.',
    tag: 'Easy + Large Parallel',
  },
  {
    title: 'SLA Lookup + Math + Controls',
    prompt: 'Look up the Apex Cloud SLA uptime target, calculate 15% of 240, and recommend 3 rate-limiting safeguards for multi-tenant APIs.',
    tag: 'RAG + Tools + Large',
  },
  {
    title: 'JSON Check + Python Helper',
    prompt: 'Validate this JSON: ```json\n{"service": "neuroroute", "parallel": true}\n``` AND write an async Python retry decorator with exponential backoff.',
    tag: 'Validator + Medium Code',
  },
  {
    title: 'Summary + Dockerfile',
    prompt: 'Summarize the difference between adaptive routing and static routing in 2 sentences AND write a production multi-stage Dockerfile for FastAPI.',
    tag: 'Easy + Medium Parallel',
  },
]

function AttachmentChip({ file, onPreview, onRemove }) {
  const isImg = file.type?.startsWith('image/') || /\.(png|jpe?g|webp|gif)$/i.test(file.name)
  const isAudio = file.type?.startsWith('audio/') || /\.(mp3|wav|ogg|m4a)$/i.test(file.name)
  const Icon = isImg ? ImageIcon : isAudio ? Music : FileText

  return (
    <div className="inline-flex items-center gap-1.5 rounded-lg border border-border-default bg-surface-subtle px-2.5 py-1 text-xs text-text-heading">
      <button
        type="button"
        onClick={onPreview}
        className="inline-flex items-center gap-1.5 min-w-0 hover:text-primary transition-colors text-left"
        title={`Preview ${file.name}`}
      >
        <Icon className="h-3.5 w-3.5 text-primary flex-shrink-0" />
        <span className="max-w-[180px] truncate">{file.name}</span>
      </button>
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
  const [showExamples, setShowExamples] = useState(() => {
    try {
      return window.localStorage.getItem('neuroroute_show_examples') === 'true'
    } catch {
      return false
    }
  })

  const toggleExamples = () => {
    setShowExamples((prev) => {
      const next = !prev
      try {
        window.localStorage.setItem('neuroroute_show_examples', String(next))
      } catch {
        // ignore storage errors
      }
      return next
    })
  }
  const [liveStages, setLiveStages] = useState([])
  const [streamingText, setStreamingText] = useState('')
  const [typingState, setTypingState] = useState(null) // { id, startAt }
  const [query, setQuery] = useState('')
  const [routingMode, setRoutingMode] = useState('standard') // 'standard' | 'plus'
  const [priority, setPriority] = useState('')
  const [selectedModel, setSelectedModel] = useState('')
  const [availableModels, setAvailableModels] = useState(
    () => (getCachedSettings()?.models || []).filter((m) => m.is_enabled)
  )
  const [executionControls, setExecutionControls] = useState(
    () => getCachedSettings()?.execution_controls || null
  )
  const [pendingApprovalsByChat, setPendingApprovalsByChat] = useState({})
  const [sendingSessionKey, setSendingSessionKey] = useState(null)
  const [files, setFiles] = useState([])
  const [configError, setConfigError] = useState('')
  const [selectedTraceMsg, setSelectedTraceMsg] = useState(null)
  const [viewingAttachment, setViewingAttachment] = useState(null)

  const currentSessionKey = sessionUid || '__new__'
  const pendingApproval = pendingApprovalsByChat[currentSessionKey] || null
  const isSendingInCurrentChat = sending && sendingSessionKey === currentSessionKey

  const fileInputRef = useRef(null)
  const inputRef = useRef(null)
  const bottomRef = useRef(null)
  const skipNextFetchRef = useRef(null)
  const revealedDuringStreamRef = useRef(0)
  const objectUrlsRef = useRef([])
  const activeSessionKeyRef = useRef(currentSessionKey)
  const pendingApprovalsRef = useRef(pendingApprovalsByChat)
  activeSessionKeyRef.current = currentSessionKey
  pendingApprovalsRef.current = pendingApprovalsByChat

  const createTrackedObjectUrl = (file) => {
    const url = URL.createObjectURL(file)
    objectUrlsRef.current.push(url)
    return url
  }

  useEffect(() => {
    return () => {
      for (const url of objectUrlsRef.current) {
        URL.revokeObjectURL(url)
      }
      objectUrlsRef.current = []
    }
  }, [])

  useEffect(() => {
    let active = true
    let retryTimer = null
    let attempts = 0

    const loadModels = () => {
      fetchSettingsCached()
        .then((res) => {
          if (!active) return
          const enabled = (res?.models || []).filter((m) => m.is_enabled)
          setAvailableModels(enabled)
          if (res?.execution_controls) setExecutionControls(res.execution_controls)
        })
        .catch(() => {
          if (!active) return
          attempts += 1
          if (attempts < 8) {
            retryTimer = window.setTimeout(loadModels, 3000)
          }
        })
    }

    loadModels()
    return () => {
      active = false
      if (retryTimer) window.clearTimeout(retryTimer)
    }
  }, [health])

  useEffect(() => {
    let active = true
    const targetKey = sessionUid || '__new__'
    const savedPending = pendingApprovalsRef.current[targetKey]
    if (!sessionUid) {
      setMessages(savedPending?.tempUser ? [savedPending.tempUser] : [])
      setConfigError('')
      setLoadingThread(false)
      setSelectedTraceMsg(null)
      setTypingState(null)
      return
    }
    if (skipNextFetchRef.current === sessionUid) {
      skipNextFetchRef.current = null
      return
    }

    setSelectedTraceMsg(null)
    setTypingState(null)

    const withPendingUser = (baseMsgs) => {
      const latestPending = pendingApprovalsRef.current[targetKey]
      if (latestPending?.tempUser && !baseMsgs.some((m) => m.id === latestPending.tempUser.id)) {
        return [...baseMsgs, latestPending.tempUser]
      }
      return baseMsgs
    }

    const cached = getCachedSession(sessionUid)
    if (cached) {
      setMessages(withPendingUser(cached.messages))
      setLoadingThread(false)
      fetchSessionDeduped(sessionUid)
        .then((res) => {
          if (!active || !res?.session) return
          const freshMessages = res.session.messages || []
          const freshUpdatedAt = res.session.updated_at || null
          if (
            freshUpdatedAt !== cached.updatedAt ||
            freshMessages.length !== cached.messages.length
          ) {
            setMessages(withPendingUser(freshMessages))
          }
        })
        .catch(() => {
          // Keep cached messages visible if background revalidation fails transiently
        })
      return () => {
        active = false
      }
    }

    setMessages(savedPending?.tempUser ? [savedPending.tempUser] : [])
    setLoadingThread(true)
    fetchSessionDeduped(sessionUid)
      .then((res) => {
        if (!active) return
        setMessages(withPendingUser(res?.session?.messages || []))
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
  }, [messages, isSendingInCurrentChat])

  const handleFileChange = (e) => {
    const picked = Array.from(e.target.files || [])
    if (!picked.length) return
    setFiles((prev) => [...prev, ...picked].slice(0, 5))
    e.target.value = ''
  }

  const handleSend = async (overridePrompt = null, options = {}) => {
    const {
      approved = false,
      downgradeCheap = false,
      existingTempId = null,
      filesOverride = null,
    } = options
    const sourceFiles = filesOverride !== null ? filesOverride : files
    const textToSend = (overridePrompt !== null ? overridePrompt : query).trim()
    if (!textToSend && sourceFiles.length === 0) return
    if (sending) return

    const requestSessionKey = sessionUid || '__new__'
    setConfigError('')
    setPendingApprovalsByChat((prev) => {
      if (!(requestSessionKey in prev)) return prev
      const next = { ...prev }
      delete next[requestSessionKey]
      return next
    })
    setSending(true)
    setSendingSessionKey(requestSessionKey)
    setLiveStages([])
    setStreamingText('')
    setTypingState(null)
    revealedDuringStreamRef.current = 0

    const optimisticAttachments = sourceFiles.map((f) => ({
      filename: f.name,
      content_type: f.type,
      modality: f.type?.startsWith('image/')
        ? 'image'
        : f.type?.startsWith('audio/')
          ? 'audio'
          : 'document',
      size_bytes: f.size,
      previewUrl: createTrackedObjectUrl(f),
    }))
    const tempId = existingTempId || `temp-${Date.now()}`
    const tempUser = {
      id: tempId,
      role: 'user',
      content: textToSend || `Analyze attached file: ${sourceFiles[0]?.name}`,
      attachments: optimisticAttachments,
    }
    if (!existingTempId) {
      setMessages((prev) => [...prev, tempUser])
    }
    if (overridePrompt === null) setQuery('')
    const attachedFiles = [...sourceFiles]
    if (filesOverride === null) setFiles([])

    try {
      let finalPayload = null
      let approvalRequest = null
      let streamError = null

      await neurorouteApi.streamMessage({
        query: textToSend,
        sessionUid: sessionUid || undefined,
        priority: selectedModel ? undefined : priority || undefined,
        modelId: selectedModel || undefined,
        mode: routingMode,
        approved,
        downgradeCheap,
        files: attachedFiles,
        onEvent: (evt) => {
          const sameView = activeSessionKeyRef.current === requestSessionKey
          if (evt.type === 'stage' && sameView) {
            setLiveStages((prev) => {
              const filtered = prev.filter((item) => item.stage !== evt.stage)
              return [...filtered, evt]
            })
          } else if (evt.type === 'token' && sameView) {
            setStreamingText((prev) => prev + evt.delta)
          } else if (evt.type === 'token_reset' && sameView) {
            setStreamingText('')
            revealedDuringStreamRef.current = 0
          } else if (evt.type === 'approval_required') {
            approvalRequest = evt.approval
          } else if (evt.type === 'complete') {
            finalPayload = evt
          } else if (evt.type === 'error') {
            streamError = evt
          }
        },
      })

      if (approvalRequest) {
        setPendingApprovalsByChat((prev) => ({
          ...prev,
          [requestSessionKey]: {
            ...approvalRequest,
            query: textToSend,
            files: attachedFiles,
            tempUserId: tempId,
            tempUser,
            sessionKey: requestSessionKey,
          },
        }))
        return
      }

      if (streamError) {
        const err = new Error(streamError.detail || 'Streaming inference failed.')
        err.code = streamError.error_code
        throw err
      }

      if (finalPayload) {
        const savedUid = finalPayload.session?.session_uid || sessionUid
        if (onSessionUpdated) onSessionUpdated(finalPayload.session)
        if (activeSessionKeyRef.current === requestSessionKey) {
          setTypingState({
            id: finalPayload.assistant_message.id,
            startAt: revealedDuringStreamRef.current,
          })
          setMessages((prev) => {
            const next = [
              ...prev.filter((m) => m.id !== tempId),
              finalPayload.user_message,
              finalPayload.assistant_message,
            ]
            if (savedUid) {
              setCachedSession(savedUid, next, finalPayload.session?.updated_at || null)
            }
            return next
          })
          if (!sessionUid && finalPayload.session?.session_uid) {
            skipNextFetchRef.current = finalPayload.session.session_uid
            navigate(`/chat/${finalPayload.session.session_uid}`, { replace: true })
          }
        }
      }
    } catch (err) {
      if (activeSessionKeyRef.current === requestSessionKey) {
        setMessages((prev) => prev.filter((m) => m.id !== tempId))
        if (overridePrompt === null) setQuery(textToSend)
        setFiles(attachedFiles)

        if (err?.code === 'provider_not_configured') {
          setConfigError(err.message)
        } else {
          toast.error('Inference request failed', extractApiError(err))
        }
      }
    } finally {
      setSending(false)
      setSendingSessionKey(null)
      setLiveStages([])
      setStreamingText('')
    }
  }

  const handleCancelApproval = () => {
    if (!pendingApproval) return
    const keyToClear = pendingApproval.sessionKey || currentSessionKey
    setMessages((prev) => prev.filter((m) => m.id !== pendingApproval.tempUserId))
    if (!query) setQuery(pendingApproval.query || '')
    if (pendingApproval.files?.length && files.length === 0) setFiles(pendingApproval.files)
    setPendingApprovalsByChat((prev) => {
      const next = { ...prev }
      delete next[keyToClear]
      return next
    })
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
          className="inline-flex max-w-full items-center rounded-xl border border-border-default bg-surface-subtle p-1 shadow-sm"
        >
          <button
            type="button"
            role="tab"
            aria-selected={routingMode === 'standard'}
            onClick={() => setRoutingMode('standard')}
            className={`inline-flex items-center gap-1.5 rounded-lg px-2.5 sm:px-3 py-1.5 text-xs font-medium transition-all ${
              routingMode === 'standard'
                ? 'bg-white text-text-heading shadow-sm border border-border-default/80'
                : 'text-text-muted hover:text-text-heading border border-transparent'
            }`}
          >
            <Zap className={`h-3.5 w-3.5 flex-shrink-0 ${routingMode === 'standard' ? 'text-primary' : 'text-text-muted'}`} />
            <span>NeuroRoute</span>
          </button>

          <button
            type="button"
            role="tab"
            aria-selected={routingMode === 'plus'}
            onClick={() => setRoutingMode('plus')}
            className={`inline-flex items-center gap-1.5 rounded-lg px-2.5 sm:px-3 py-1.5 text-xs font-medium transition-all ${
              routingMode === 'plus'
                ? 'bg-white text-text-heading shadow-sm border border-sky-200 ring-1 ring-primary/15'
                : 'text-text-muted hover:text-text-heading border border-transparent'
            }`}
          >
            <Sparkles className={`h-3.5 w-3.5 flex-shrink-0 ${routingMode === 'plus' ? 'text-primary' : 'text-text-muted'}`} />
            <span className="truncate">NeuroRoute Plus</span>
            <span className="rounded bg-sky-100 px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-primary border border-sky-200 flex-shrink-0">
              Beta
            </span>
          </button>
        </div>

        {routingMode === 'plus' && (
          <div className="mt-1.5 flex flex-wrap items-center justify-center gap-x-1.5 gap-y-0.5 px-2 text-center text-[11px] text-text-muted">
            <span className="text-primary font-semibold">Smart Task Splitting</span>
            <span className="hidden sm:inline">•</span>
            <span>Cuts cost &amp; wait time by matching easy and hard parts to the right models</span>
          </div>
        )}

        {executionControls && (
          <Link
            to="/settings"
            className="mt-1.5 inline-flex max-w-full flex-wrap items-center justify-center gap-x-2 gap-y-0.5 rounded-full border border-border-default bg-white/80 px-3 py-0.5 text-center text-[11px] font-medium text-text-muted hover:border-primary/40 hover:text-primary transition-colors tabular-nums"
          >
            <span>
              {Math.abs(Number(executionControls.max_budget_per_query_usd || 0.02) - 0.02) < 1e-6
                ? 'Budget: Auto ($0.020)'
                : `Budget ≤ $${Number(executionControls.max_budget_per_query_usd).toFixed(4)}`}
            </span>
            <span>•</span>
            <span className={executionControls.approval_mode === 'ask_expensive' ? 'text-state-risk font-medium' : ''}>
              {executionControls.approval_mode === 'ask_expensive' ? 'Permission: Ask If Over Budget' : 'Permission: Auto'}
            </span>
          </Link>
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
                      Check Settings →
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
            /* Minimal ChatGPT-style Empty State with description + expandable example cards */
            <div className={`${showExamples ? 'pt-4 sm:pt-12 space-y-6 sm:space-y-7' : 'pt-12 sm:pt-20 space-y-5'} text-center transition-all`}>
              <div className="space-y-3">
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
                    : 'Send any question, PDF, photo, or code — NeuroRoute automatically picks the fastest, lowest-cost AI that can answer it well, checks your uploaded files, and only upgrades to a stronger model when needed.'}
                </p>
                <div className="pt-1">
                  <button
                    type="button"
                    onClick={toggleExamples}
                    aria-expanded={showExamples}
                    className="inline-flex items-center gap-1.5 rounded-full border border-border-default bg-white px-3.5 py-1.5 text-xs font-medium text-text-muted shadow-sm hover:border-primary/40 hover:text-primary active:scale-[0.98] transition-all"
                  >
                    <Sparkles className="h-3.5 w-3.5 text-primary" />
                    <span>{showExamples ? 'Hide examples' : 'Show examples'}</span>
                    <ChevronDown
                      className={`h-3.5 w-3.5 transition-transform duration-200 ${showExamples ? 'rotate-180' : ''}`}
                    />
                  </button>
                </div>
              </div>

              {showExamples && (
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-left animate-toast-in">
                  {(routingMode === 'plus' ? PLUS_STARTER_PROMPTS : STARTER_PROMPTS).map((item) => (
                    <button
                      key={item.title}
                      type="button"
                      onClick={() => handleSelectStarterPrompt(item.prompt)}
                      className="group rounded-xl border border-border-default bg-white p-3.5 hover:border-primary/40 hover:shadow-sm hover:-translate-y-0.5 active:scale-[0.99] transition-all"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2 mb-1.5">
                        <span className="text-xs font-semibold text-text-heading group-hover:text-primary">
                          {item.title}
                        </span>
                        <span className="flex-shrink-0 text-[11px] font-medium rounded bg-surface-subtle px-2 py-0.5 text-text-muted border border-border-default">
                          {item.tag}
                        </span>
                      </div>
                      <p className="text-xs text-text-muted line-clamp-2 leading-relaxed">{item.prompt}</p>
                    </button>
                  ))}
                </div>
              )}
            </div>
          ) : (
            /* Message History */
            messages.map((msg) =>
              msg.role === 'user' ? (
                <div key={msg.id} className="flex justify-end">
                  <div className="max-w-[92%] sm:max-w-[85%] rounded-2xl rounded-tr-sm bg-primary px-3.5 py-2.5 sm:px-4 sm:py-3 text-sm text-white shadow-sm space-y-2 break-words">
                    {msg.attachments?.length > 0 && (
                      <div className="flex flex-wrap gap-2">
                        {msg.attachments.map((att, idx) => {
                          const attUrl = resolveAttachmentUrl(att)
                          const isImg = isImageAttachment(att)
                          const isAudio = isAudioAttachment(att)
                          const Icon = isImg ? ImageIcon : isAudio ? Music : FileText

                          if (isImg && attUrl) {
                            return (
                              <button
                                key={`${att.attachment_uid || att.filename}-${idx}`}
                                type="button"
                                onClick={() => setViewingAttachment(att)}
                                className="group relative overflow-hidden rounded-xl border border-white/25 bg-white/10 text-left focus:outline-none focus-visible:ring-2 focus-visible:ring-white/60"
                                title={`Open ${att.filename}`}
                              >
                                <img
                                  src={attUrl}
                                  alt={att.filename}
                                  className="max-h-48 max-w-[240px] object-cover transition-transform duration-200 group-hover:scale-[1.02]"
                                />
                                <span className="absolute inset-x-0 bottom-0 flex items-center justify-between gap-1.5 bg-slate-900/60 px-2 py-1 text-[11px] font-medium text-white opacity-95">
                                  <span className="truncate">{att.filename}</span>
                                  <ExternalLink className="h-3 w-3 flex-shrink-0" />
                                </span>
                              </button>
                            )
                          }

                          if (attUrl) {
                            return (
                              <button
                                key={`${att.attachment_uid || att.filename}-${idx}`}
                                type="button"
                                onClick={() => setViewingAttachment(att)}
                                className="inline-flex items-center gap-1.5 rounded-lg bg-white/15 hover:bg-white/25 px-2.5 py-1 text-xs font-medium text-white transition-colors max-w-full cursor-pointer focus:outline-none focus-visible:ring-2 focus-visible:ring-white/60"
                                title={`Open ${att.filename}`}
                              >
                                <Icon className="h-3.5 w-3.5 flex-shrink-0" />
                                <span className="truncate">{att.filename}</span>
                                <ExternalLink className="h-3 w-3 flex-shrink-0 opacity-80" />
                              </button>
                            )
                          }

                          return (
                            <span
                              key={`${att.filename}-${idx}`}
                              title="Original file unavailable for older messages"
                              className="inline-flex items-center gap-1.5 rounded-lg bg-white/15 px-2.5 py-1 text-xs font-medium text-white/90 max-w-full"
                            >
                              <Icon className="h-3.5 w-3.5 flex-shrink-0" />
                              <span className="truncate">{att.filename}</span>
                            </span>
                          )
                        })}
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
                          <span className="text-[11px] text-text-muted">
                            ({msg.provider_used} • {msg.tier_used})
                          </span>
                        </span>
                        <span>•</span>
                        {msg.route_trace?.ttft_ms ? (
                          <span className="tabular-nums font-medium" title="Time to First Token / Total latency">
                            TTFT {msg.route_trace.ttft_ms}ms · {msg.latency_ms}ms total
                          </span>
                        ) : (
                          <span className="tabular-nums font-medium">{msg.latency_ms} ms</span>
                        )}
                        <span>•</span>
                        <span className="tabular-nums font-medium">${Number(msg.cost_usd || 0).toFixed(6)}</span>
                        <span>•</span>
                        <span className="tabular-nums font-medium">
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
                        {msg.route_trace?.plan?.budget_constrained && (
                          <StatusBadge tone="risk" showPip={false}>
                            Budget Capped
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

          {isSendingInCurrentChat && (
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
                      className={`inline-flex items-center gap-1 rounded-md border px-2 py-0.5 text-[11px] font-medium ${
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
          {pendingApproval && !isSendingInCurrentChat && (
            <div
              role="region"
              aria-label="Execution permission required"
              className="mb-2.5 overflow-hidden rounded-xl border border-slate-300/90 bg-white shadow-md animate-toast-in"
            >
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border-default bg-surface-subtle/80 px-3.5 py-2">
                <div className="flex items-center gap-2 min-w-0">
                  <ShieldAlert className="h-3.5 w-3.5 text-amber-600 flex-shrink-0" />
                  <span className="text-xs font-semibold text-text-heading truncate">
                    {pendingApproval.headline || `Use ${pendingApproval.planned_model_name}?`}
                  </span>
                </div>
                <span className="text-[11px] font-medium text-text-muted flex-shrink-0 tabular-nums">
                  Budget $
                  {(() => {
                    const cap = Number(pendingApproval.budget_cap_usd || 0.02)
                    return cap < 0.01 ? cap.toFixed(4) : cap.toFixed(3)
                  })()}
                </span>
              </div>

              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2.5 px-3.5 py-2.5">
                <p className="text-xs font-medium text-text-body">
                  {pendingApproval.explanation || pendingApproval.summary}
                </p>

                <div className="flex flex-col sm:flex-row sm:flex-wrap items-stretch sm:items-center justify-end gap-1.5 flex-shrink-0 w-full sm:w-auto">
                  <Button size="sm" variant="ghost" onClick={handleCancelApproval} className="w-full sm:w-auto">
                    Cancel
                  </Button>
                  {pendingApproval.can_downgrade && (
                    <Button
                      size="sm"
                      variant="secondary"
                      className="w-full sm:w-auto"
                      title={`Run quick low-cost ${pendingApproval.downgrade_model_name || 'Small'} model within budget`}
                      onClick={() =>
                        handleSend(pendingApproval.query, {
                          approved: true,
                          downgradeCheap: true,
                          filesOverride: pendingApproval.files,
                          existingTempId: pendingApproval.tempUserId,
                        })
                      }
                    >
                      Stay in Budget ({pendingApproval.downgrade_model_name || 'Fast'})
                    </Button>
                  )}
                  <Button
                    size="sm"
                    variant="primary"
                    className="w-full sm:w-auto"
                    onClick={() =>
                      handleSend(pendingApproval.query, {
                        approved: true,
                        filesOverride: pendingApproval.files,
                        existingTempId: pendingApproval.tempUserId,
                      })
                    }
                  >
                    Run Higher Model (~${Number(pendingApproval.estimated_cost_usd || 0).toFixed(4)})
                  </Button>
                </div>
              </div>
            </div>
          )}

          <div className="rounded-2xl border border-border-default bg-white p-2 sm:p-2.5 shadow-sm focus-within:border-primary/50 focus-within:ring-2 focus-within:ring-primary/15 transition-all">
            {files.length > 0 && (
              <div className="flex flex-wrap gap-1.5 px-1.5 pb-2">
                {files.map((file, idx) => (
                  <AttachmentChip
                    key={`${file.name}-${idx}`}
                    file={file}
                    onPreview={() =>
                      setViewingAttachment({
                        filename: file.name,
                        content_type: file.type,
                        size_bytes: file.size,
                        previewUrl: createTrackedObjectUrl(file),
                      })
                    }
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
                  onOpen={() => {
                    if (availableModels.length === 0) {
                      fetchSettingsCached()
                        .then((res) => {
                          setAvailableModels((res?.models || []).filter((m) => m.is_enabled))
                          if (res?.execution_controls) setExecutionControls(res.execution_controls)
                        })
                        .catch(() => {})
                    }
                  }}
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
          <div className="mt-1.5 hidden sm:block text-center text-[11px] text-text-muted">
            NeuroRoute dynamically selects models, RAG, tools, and verification per query.
          </div>
        </div>
      </div>

      {/* Expandable Route Inspector Drawer */}
      <RouteDrawer message={selectedTraceMsg} onClose={() => setSelectedTraceMsg(null)} />

      {/* Attachment Viewer Modal (Images, PDFs, Documents, Audio) */}
      <AttachmentViewerModal
        attachment={viewingAttachment}
        onClose={() => setViewingAttachment(null)}
      />
    </div>
  )
}
