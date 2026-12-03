import React, { useMemo } from 'react'
import { ReactFlow, Background, Controls } from '@xyflow/react'
import '@xyflow/react/dist/style.css'
import { AlertTriangle, CheckCircle2, Cpu, GitBranch, Layers, ShieldCheck, Sparkles, X } from 'lucide-react'
import { StatusBadge } from './StatusBadge'

const STATUS_NODE_STYLES = {
  executed: {
    background: '#ECFDF5',
    border: '1.5px solid #059669',
    color: '#065F46',
  },
  escalated: {
    background: '#FFFBEB',
    border: '1.5px solid #D97706',
    color: '#92400E',
  },
  pruned: {
    background: '#F1F5F9',
    border: '1px dashed #94A3B8',
    color: '#64748B',
  },
  failed: {
    background: '#FFF1F2',
    border: '1.5px solid #E11D48',
    color: '#9F1239',
  },
  planned: {
    background: '#F0F9FF',
    border: '1.5px solid #0284C7',
    color: '#075985',
  },
}

const NODE_POSITIONS = {
  input: { x: 20, y: 120 },
  estimator: { x: 210, y: 120 },
  rag: { x: 420, y: 20 },
  tools: { x: 420, y: 220 },
  primary_model: { x: 640, y: 120 },
  confidence: { x: 850, y: 120 },
  verifier: { x: 1060, y: 20 },
  output: { x: 1260, y: 120 },
}

export function RouteDrawer({ message, onClose }) {
  const trace = message?.route_trace
  const nodes = useMemo(() => {
    if (!trace?.graph_nodes) return []
    return trace.graph_nodes.map((node, index) => {
      const style = STATUS_NODE_STYLES[node.status] || STATUS_NODE_STYLES.planned
      const pos = NODE_POSITIONS[node.id] || { x: index * 200, y: 120 }
      return {
        id: node.id,
        position: pos,
        data: {
          label: (
            <div className="text-left leading-tight">
              <div className="font-semibold text-[11px]">{node.label}</div>
              <div className="text-[10px] opacity-80 mt-0.5 truncate max-w-[145px]">{node.detail}</div>
              {(node.latency_ms > 0 || node.cost_usd > 0) && (
                <div className="font-mono text-[9px] mt-1 opacity-75">
                  {node.latency_ms > 0 ? `${node.latency_ms}ms` : ''}{' '}
                  {node.cost_usd > 0 ? `$${node.cost_usd.toFixed(6)}` : ''}
                </div>
              )}
            </div>
          ),
        },
        style: {
          ...style,
          borderRadius: '10px',
          padding: '8px 10px',
          width: 170,
          boxShadow: '0 1px 3px rgba(15,23,42,0.06)',
        },
      }
    })
  }, [trace])

  const edges = useMemo(() => {
    if (!trace?.graph_edges) return []
    return trace.graph_edges.map((edge) => ({
      id: edge.id,
      source: edge.source,
      target: edge.target,
      label: edge.label || undefined,
      animated: Boolean(edge.active),
      style: {
        stroke: edge.active ? '#006194' : '#CBD5E1',
        strokeWidth: edge.active ? 2 : 1.25,
        strokeDasharray: edge.active ? undefined : '4 4',
      },
      labelStyle: { fontSize: 10, fill: '#475569', fontFamily: 'monospace' },
    }))
  }, [trace])

  if (!message || !trace) return null

  const { complexity, plan, initial_confidence, final_confidence, steps = [], rag_chunks_used = [] } = trace

  return (
    <div
      className="fixed inset-0 z-50 flex justify-end bg-slate-900/35 backdrop-blur-[1px]"
      onClick={onClose}
    >
      <div
        className="h-[100dvh] w-full max-w-3xl bg-white shadow-2xl border-l border-border-default flex flex-col"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Drawer Header */}
        <div className="flex items-start sm:items-center justify-between gap-3 px-4 py-3 sm:px-6 sm:py-4 border-b border-border-default bg-surface-subtle">
          <div className="min-w-0">
            <div className="flex items-center gap-2">
              <GitBranch className="h-4 w-4 text-primary flex-shrink-0" />
              <h2 className="text-sm sm:text-base font-semibold text-text-heading truncate">
                Adaptive Inference Route &amp; Telemetry
              </h2>
            </div>
            <p className="text-[11px] sm:text-xs text-text-muted mt-0.5 break-words">
              Answered by <span className="font-medium text-text-heading">{trace.final_model_name}</span> ({trace.final_provider}) •{' '}
              {trace.total_latency_ms} ms • ${Number(trace.total_cost_usd || 0).toFixed(6)}
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="flex-shrink-0 rounded-lg p-1.5 text-text-muted hover:bg-white hover:text-text-heading border border-transparent hover:border-border-default transition-all"
            aria-label="Close inspector"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        {/* Scrollable Body */}
        <div className="flex-1 overflow-y-auto p-4 sm:p-6 space-y-5 sm:space-y-6">
          {/* Dynamic DAG Graph */}
          <section>
            <div className="flex flex-wrap items-center justify-between gap-2 mb-2">
              <h3 className="text-xs font-mono uppercase tracking-wider text-text-muted flex items-center gap-1.5">
                <Layers className="h-3.5 w-3.5 text-primary" />
                Dynamic Execution Graph (DAG)
              </h3>
              <div className="flex items-center gap-2 text-[10px] font-mono">
                <span className="text-emerald-700">● Executed</span>
                <span className="text-amber-700">● Escalated</span>
                <span className="text-slate-500">○ Pruned</span>
              </div>
            </div>
            <div className="h-52 sm:h-64 w-full rounded-xl border border-border-default bg-canvas overflow-hidden">
              <ReactFlow nodes={nodes} edges={edges} fitView proOptions={{ hideAttribution: true }}>
                <Background gap={16} size={1} color="#E2E8F0" />
                <Controls showInteractive={false} />
              </ReactFlow>
            </div>
          </section>

          {/* 7 Dynamic Decisions */}
          <section>
            <h3 className="text-xs font-mono uppercase tracking-wider text-text-muted mb-2.5 flex items-center gap-1.5">
              <Cpu className="h-3.5 w-3.5 text-primary" />
              7 Dynamic Architecture Decisions
            </h3>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
              <div className="rounded-lg border border-border-default bg-surface-subtle p-3">
                <div className="text-text-muted font-mono text-[10px] uppercase">1. Complexity & Primary Model</div>
                <div className="mt-1 font-semibold text-text-heading">
                  {plan.selected_model_name} ({plan.selected_tier})
                </div>
                <div className="text-text-muted mt-0.5">
                  Difficulty: {complexity.difficulty} ({complexity.score}) • {complexity.query_category}
                </div>
              </div>
              <div className="rounded-lg border border-border-default bg-surface-subtle p-3">
                <div className="text-text-muted font-mono text-[10px] uppercase">2. Retrieval (RAG)</div>
                <div className="mt-1 font-semibold text-text-heading">
                  {plan.use_rag ? `Enabled (${rag_chunks_used.length} chunks used)` : 'Pruned (not required)'}
                </div>
                <div className="text-text-muted mt-0.5">BM25 Knowledge Base + Uploaded Docs</div>
              </div>
              <div className="rounded-lg border border-border-default bg-surface-subtle p-3">
                <div className="text-text-muted font-mono text-[10px] uppercase">3. Multimodal Processing</div>
                <div className="mt-1 font-semibold text-text-heading">
                  {plan.use_vision || plan.use_audio
                    ? `${plan.use_vision ? 'Vision ' : ''}${plan.use_audio ? 'Audio' : ''}`
                    : 'Text-only fast path'}
                </div>
              </div>
              <div className="rounded-lg border border-border-default bg-surface-subtle p-3">
                <div className="text-text-muted font-mono text-[10px] uppercase">4. External Deterministic Tools</div>
                <div className="mt-1 font-semibold text-text-heading">
                  {plan.tools_to_invoke?.length ? plan.tools_to_invoke.join(', ') : 'None needed'}
                </div>
              </div>
              <div className="rounded-lg border border-border-default bg-surface-subtle p-3">
                <div className="text-text-muted font-mono text-[10px] uppercase">5. Confidence & Escalation</div>
                <div className="mt-1 flex items-center gap-2 font-semibold text-text-heading">
                  <span>Initial {(initial_confidence.score * 100).toFixed(0)}%</span>
                  <span>→ Final {(final_confidence.score * 100).toFixed(0)}%</span>
                  {trace.escalated && <StatusBadge tone="risk">Escalated</StatusBadge>}
                </div>
                <div className="text-text-muted mt-0.5">
                  {trace.escalated
                    ? `Escalated from ${trace.escalated_from_model} to ${trace.final_model_name}`
                    : final_confidence.reasons?.[0]}
                </div>
              </div>
              <div className="rounded-lg border border-border-default bg-surface-subtle p-3">
                <div className="text-text-muted font-mono text-[10px] uppercase">6 & 7. Budget & Stopping Rule</div>
                <div className="mt-1 font-semibold text-text-heading">
                  Max {plan.allocated_max_tokens} tokens • ${plan.allocated_budget_usd} cap
                </div>
                <div className="text-text-muted mt-0.5">
                  {trace.early_stopped ? 'Early stopped cleanly after confidence check' : plan.stopping_rule}
                </div>
              </div>
            </div>
          </section>

          {/* Execution Step Timeline */}
          <section>
            <h3 className="text-xs font-mono uppercase tracking-wider text-text-muted mb-2.5 flex items-center gap-1.5">
              <ShieldCheck className="h-3.5 w-3.5 text-primary" />
              Component Execution Timeline
            </h3>
            <div className="space-y-2">
              {steps.map((step, i) => (
                <div
                  key={`${step.step_name}-${i}`}
                  className="flex items-start justify-between gap-3 rounded-lg border border-border-default bg-white px-3.5 py-2.5 text-xs"
                >
                  <div className="flex items-start gap-2.5 min-w-0">
                    {step.status === 'escalated' ? (
                      <AlertTriangle className="h-4 w-4 text-state-risk mt-0.5 flex-shrink-0" />
                    ) : step.status === 'ok' ? (
                      <CheckCircle2 className="h-4 w-4 text-state-verified mt-0.5 flex-shrink-0" />
                    ) : (
                      <Sparkles className="h-4 w-4 text-text-muted mt-0.5 flex-shrink-0" />
                    )}
                    <div className="min-w-0">
                      <div className="font-medium text-text-heading">{step.step_name}</div>
                      <div className="text-text-muted text-[11px] break-words">{step.detail}</div>
                    </div>
                  </div>
                  <div className="text-right font-mono text-[11px] text-text-muted flex-shrink-0 tabular-nums">
                    <div>{step.latency_ms} ms</div>
                    {(step.tokens_in > 0 || step.tokens_out > 0) && (
                      <div>
                        {step.tokens_in + step.tokens_out} tok • ${Number(step.cost_usd || 0).toFixed(6)}
                      </div>
                    )}
                  </div>
                </div>
              ))}
            </div>
          </section>

          {/* Mathematical Model Scoring Breakdown */}
          {plan.scored_candidates?.length > 0 && (
            <section>
              <h3 className="text-xs font-mono uppercase tracking-wider text-text-muted mb-2.5">
                Mathematical Scoring Breakdown ({plan.ranking_priority})
              </h3>
              <div className="overflow-x-auto rounded-lg border border-border-default">
                <table className="w-full min-w-[540px] text-left text-xs">
                  <thead className="bg-surface-subtle text-[10px] font-mono uppercase text-text-muted border-b border-border-default">
                    <tr>
                      <th className="px-3 py-2">Model</th>
                      <th className="px-3 py-2">Tier</th>
                      <th className="px-3 py-2">Cap Norm</th>
                      <th className="px-3 py-2">Latency Norm</th>
                      <th className="px-3 py-2">Cost Norm</th>
                      <th className="px-3 py-2">Score</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border-default">
                    {plan.scored_candidates.map((cand) => (
                      <tr
                        key={cand.model_id}
                        className={cand.model_id === plan.selected_model_id ? 'bg-sky-50/70 font-medium' : 'bg-white'}
                      >
                        <td className="px-3 py-2 text-text-heading">
                          {cand.display_name}
                          <div className="text-[10px] font-mono text-text-muted">{cand.provider}</div>
                        </td>
                        <td className="px-3 py-2 font-mono">{cand.tier}</td>
                        {cand.eligible ? (
                          <>
                            <td className="px-3 py-2 font-mono tabular-nums">{cand.capability_norm?.toFixed(2)}</td>
                            <td className="px-3 py-2 font-mono tabular-nums">{cand.latency_norm?.toFixed(2)}</td>
                            <td className="px-3 py-2 font-mono tabular-nums">{cand.cost_norm?.toFixed(2)}</td>
                            <td className="px-3 py-2 font-mono tabular-nums text-primary font-semibold">
                              {cand.composite_score?.toFixed(3)}
                            </td>
                          </>
                        ) : (
                          <td colSpan={4} className="px-3 py-2 text-text-muted italic">
                            Excluded: {cand.ineligible_reason}
                          </td>
                        )}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          )}
        </div>
      </div>
    </div>
  )
}
