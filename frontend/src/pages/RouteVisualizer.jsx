import React, { useEffect, useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { ReactFlow, Background, Controls, MarkerType } from '@xyflow/react'
import '@xyflow/react/dist/style.css'
import { Copy, Check, GitBranch } from 'lucide-react'
import { useEvaluation } from '../context/EvaluationContext'
import { useToast } from '../context/ToastContext'
import { Button } from '../components/Button'
import { EstimateBanner } from '../components/EstimateBanner'
import { StatusBadge } from '../components/StatusBadge'

export default function RouteVisualizer() {
  const navigate = useNavigate()
  const { activeEvaluation, loadLatestIfEmpty } = useEvaluation()
  const toast = useToast()
  const [selectedStep, setSelectedStep] = useState(null)
  const [copied, setCopied] = useState(false)

  useEffect(() => {
    loadLatestIfEmpty()
  }, [loadLatestIfEmpty])

  useEffect(() => {
    if (activeEvaluation?.route_steps?.length > 0) {
      setSelectedStep(activeEvaluation.route_steps[activeEvaluation.route_steps.length - 1])
    }
  }, [activeEvaluation])

  const { nodes, edges } = useMemo(() => {
    const steps = activeEvaluation?.route_steps || []
    const builtNodes = steps.map((st, idx) => {
      const isSelected = selectedStep?.step_key === st.step_key
      return {
        id: st.step_key,
        position: { x: idx * 245, y: 120 },
        data: {
          label: (
            <div className="text-left space-y-1.5">
              <div className="flex items-center justify-between">
                <span className="font-mono text-[10px] font-bold px-1.5 py-0.5 rounded bg-sky-50 text-primary border border-sky-200">
                  0{st.step_order}
                </span>
                <span className="font-mono text-[10px] text-state-verified font-semibold">
                  {st.duration_ms != null ? `${st.duration_ms} ms` : 'instant'}
                </span>
              </div>
              <div className="text-xs font-semibold text-text-heading leading-snug">
                {st.step_label}
              </div>
              <div className="font-mono text-[10px] text-text-muted truncate">{st.step_key}</div>
            </div>
          ),
          step: st,
        },
        style: {
          background: isSelected ? '#F0F9FF' : '#FFFFFF',
          border: isSelected ? '2px solid #006194' : '1px solid #CBD5E1',
          borderRadius: '8px',
          padding: '10px 12px',
          width: 205,
          boxShadow: '0 1px 3px rgba(15,23,42,0.06)',
        },
      }
    })

    const builtEdges = steps.slice(0, -1).map((st, idx) => ({
      id: `${st.step_key}->${steps[idx + 1].step_key}`,
      source: st.step_key,
      target: steps[idx + 1].step_key,
      animated: true,
      markerEnd: { type: MarkerType.ArrowClosed, color: '#006194' },
      style: { stroke: '#006194', strokeWidth: 2 },
    }))

    return { nodes: builtNodes, edges: builtEdges }
  }, [activeEvaluation, selectedStep])

  const handleCopyJson = async () => {
    if (!selectedStep) return
    try {
      await navigator.clipboard.writeText(JSON.stringify(selectedStep.details, null, 2))
      setCopied(true)
      toast.success('Copied to Clipboard', `Telemetry JSON for ${selectedStep.step_label} copied.`)
      setTimeout(() => setCopied(false), 1500)
    } catch {
      toast.error('Copy Failed', 'Could not write telemetry JSON to clipboard.')
    }
  }

  if (!activeEvaluation) {
    return (
      <div className="rounded-lg bg-white border border-border-subtle p-10 text-center space-y-3 shadow-sm">
        <GitBranch className="w-7 h-7 text-primary mx-auto" />
        <h2 className="text-lg font-semibold text-text-heading">Loading Route Trace...</h2>
        <Button variant="primary" size="md" onClick={() => navigate('/playground')}>
          Go to AI Playground
        </Button>
      </div>
    )
  }

  return (
    <div className="space-y-5">
      {/* Trace Stream Header matching Stitch */}
      <div className="rounded-lg bg-white border border-border-subtle p-4 shadow-sm flex flex-col lg:flex-row lg:items-center justify-between gap-3">
        <div>
          <div className="flex items-center gap-2 font-mono text-[10px] uppercase text-text-muted">
            <span className="w-2 h-2 rounded-full bg-emerald-500" />
            <span>Trace Stream</span>
            <span>·</span>
            <span className="text-primary font-semibold">{activeEvaluation.evaluation_uid}</span>
          </div>
          <h1 className="text-xl font-bold text-text-heading mt-0.5">
            5-Stage Evaluation &amp; Recommendation Pipeline
          </h1>
        </div>
        <div className="flex flex-wrap items-center gap-2 font-mono text-[11px]">
          <StatusBadge tone={activeEvaluation.is_sample_data ? 'risk' : 'active'}>
            {activeEvaluation.is_sample_data ? 'Sample Preview' : 'Live Gemini'}
          </StatusBadge>
          <span className="px-2.5 py-1 rounded bg-surface-subtle border border-border-subtle text-text-heading">
            Winner: <strong>{activeEvaluation.ranking?.recommended_model_id}</strong>
          </span>
          <span className="px-2.5 py-1 rounded bg-emerald-50 border border-emerald-200 text-emerald-800">
            External Executions: 0
          </span>
        </div>
      </div>

      <EstimateBanner evaluation={activeEvaluation} />

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
        <div className="lg:col-span-8 rounded-lg bg-white border border-border-subtle shadow-sm overflow-hidden">
          <div className="px-4 py-2.5 border-b border-border-subtle flex items-center justify-between text-xs bg-canvas-bg">
            <span className="font-semibold text-text-heading">
              User Query → Gemini Analysis → Mathematical Engine → Model Ranking → Recommendation
            </span>
            <span className="font-mono text-[11px] text-text-muted">Click node to inspect</span>
          </div>
          <div className="h-[390px] bg-canvas-bg">
            <ReactFlow
              nodes={nodes}
              edges={edges}
              onNodeClick={(_, node) => setSelectedStep(node.data.step)}
              fitView
              nodesDraggable={false}
              nodesConnectable={false}
            >
              <Background color="#CBD5E1" gap={20} />
              <Controls showInteractive={false} />
            </ReactFlow>
          </div>
        </div>

        {/* Stitch-style Node Inspector Drawer */}
        <div className="lg:col-span-4 rounded-lg bg-white border border-border-subtle p-4 shadow-sm space-y-3.5">
          <div className="flex items-center justify-between border-b border-border-subtle pb-2.5">
            <div className="flex items-center gap-2">
              <h2 className="text-sm font-bold text-text-heading">Node Inspector</h2>
              {selectedStep && (
                <span className="font-mono text-[10px] px-1.5 py-0.5 rounded bg-sky-50 text-primary border border-sky-200 font-bold">
                  NODE_0{selectedStep.step_order}
                </span>
              )}
            </div>
            {selectedStep && <StatusBadge tone="verified">{selectedStep.status}</StatusBadge>}
          </div>

          {selectedStep ? (
            <div className="space-y-3 text-xs">
              <div>
                <div className="text-sm font-bold text-text-heading">
                  {selectedStep.step_label}
                </div>
                <div className="font-mono text-[11px] text-text-muted mt-0.5">
                  Duration:{' '}
                  {selectedStep.duration_ms != null ? `${selectedStep.duration_ms} ms` : 'Instant / Not measured'}
                </div>
              </div>

              <div>
                <div className="flex items-center justify-between mb-1">
                  <span className="font-mono text-[10px] uppercase text-text-muted">
                    Step Telemetry Payload
                  </span>
                  <Button
                    variant={copied ? 'success' : 'accent'}
                    size="xs"
                    onClick={handleCopyJson}
                  >
                    {copied ? <Check className="w-3 h-3" /> : <Copy className="w-3 h-3" />}
                    <span>{copied ? 'Copied' : 'Copy JSON'}</span>
                  </Button>
                </div>
                <pre className="p-3 rounded bg-canvas-bg border border-border-subtle font-mono text-[11px] overflow-x-auto text-text-body leading-relaxed">
                  {JSON.stringify(selectedStep.details, null, 2)}
                </pre>
              </div>
            </div>
          ) : (
            <p className="text-xs text-text-muted">Click any pipeline node to inspect its details.</p>
          )}
        </div>
      </div>
    </div>
  )
}
