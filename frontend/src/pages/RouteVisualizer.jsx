import React, { useEffect, useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { ReactFlow, Background, Controls, MarkerType } from '@xyflow/react'
import '@xyflow/react/dist/style.css'
import { GitBranch } from 'lucide-react'
import { useEvaluation } from '../context/EvaluationContext'
import { EstimateBanner } from '../components/EstimateBanner'
import { StatusBadge } from '../components/StatusBadge'

export default function RouteVisualizer() {
  const navigate = useNavigate()
  const { activeEvaluation, loadLatestIfEmpty } = useEvaluation()
  const [selectedStep, setSelectedStep] = useState(null)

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
    const builtNodes = steps.map((st, idx) => ({
      id: st.step_key,
      position: { x: idx * 240, y: 110 },
      data: {
        label: (
          <div className="text-left space-y-1">
            <div className="font-mono text-[10px] uppercase text-text-muted">
              Step {st.step_order}
            </div>
            <div className="text-xs font-semibold text-text-heading">{st.step_label}</div>
            <div className="font-mono text-[10px] text-primary">
              {st.duration_ms != null ? `${st.duration_ms} ms` : 'instant'}
            </div>
          </div>
        ),
        step: st,
      },
      style: {
        background: selectedStep?.step_key === st.step_key ? '#F0F9FF' : '#FFFFFF',
        border:
          selectedStep?.step_key === st.step_key
            ? '2px solid #0284C7'
            : '1px solid #CBD5E1',
        borderRadius: '8px',
        padding: '10px 12px',
        width: 195,
      },
    }))

    const builtEdges = steps.slice(0, -1).map((st, idx) => ({
      id: `${st.step_key}->${steps[idx + 1].step_key}`,
      source: st.step_key,
      target: steps[idx + 1].step_key,
      animated: true,
      markerEnd: { type: MarkerType.ArrowClosed, color: '#0284C7' },
      style: { stroke: '#0284C7', strokeWidth: 2 },
    }))

    return { nodes: builtNodes, edges: builtEdges }
  }, [activeEvaluation, selectedStep])

  if (!activeEvaluation) {
    return (
      <div className="rounded-lg bg-white border border-border-subtle p-10 text-center space-y-3">
        <GitBranch className="w-7 h-7 text-primary mx-auto" />
        <h2 className="text-lg font-semibold text-text-heading">No Route Trace Available</h2>
        <p className="text-xs text-text-muted max-w-md mx-auto">
          Evaluate a query in AI Playground to inspect the 5-stage pipeline from query input to mathematical recommendation.
        </p>
        <button
          type="button"
          onClick={() => navigate('/playground')}
          className="px-4 py-2 rounded bg-primary text-white text-xs font-semibold"
        >
          Go to AI Playground
        </button>
      </div>
    )
  }

  return (
    <div className="space-y-5">
      <div>
        <div className="font-mono text-[11px] uppercase tracking-wider text-text-muted">
          5-Stage Evaluation Topology
        </div>
        <h1 className="text-2xl font-bold text-text-heading tracking-tight">
          Route &amp; Pipeline Visualizer
        </h1>
      </div>

      <EstimateBanner evaluation={activeEvaluation} />

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
        <div className="lg:col-span-8 rounded-lg bg-white border border-border-subtle overflow-hidden">
          <div className="px-4 py-2.5 border-b border-border-subtle flex items-center justify-between text-xs">
            <span className="font-semibold text-text-heading">
              Execution Trace: <span className="font-mono">{activeEvaluation.evaluation_uid}</span>
            </span>
            <span className="text-text-muted">Click any node to inspect step telemetry</span>
          </div>
          <div className="h-[380px] bg-canvas-bg">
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

        {/* Node Inspector Drawer */}
        <div className="lg:col-span-4 rounded-lg bg-white border border-border-subtle p-4 space-y-3">
          <div className="flex items-center justify-between border-b border-border-subtle pb-2.5">
            <h2 className="text-sm font-semibold text-text-heading">Node Inspector</h2>
            {selectedStep && (
              <StatusBadge tone="verified">{selectedStep.status}</StatusBadge>
            )}
          </div>
          {selectedStep ? (
            <div className="space-y-3 text-xs">
              <div>
                <div className="font-mono text-[10px] uppercase text-text-muted">Step Label</div>
                <div className="font-semibold text-text-heading mt-0.5">
                  {selectedStep.step_order}. {selectedStep.step_label}
                </div>
              </div>
              <div>
                <div className="font-mono text-[10px] uppercase text-text-muted">Duration</div>
                <div className="font-mono mt-0.5">
                  {selectedStep.duration_ms != null ? `${selectedStep.duration_ms} ms` : 'Instant / Not measured'}
                </div>
              </div>
              <div>
                <div className="font-mono text-[10px] uppercase text-text-muted mb-1">
                  Structured Step Details
                </div>
                <pre className="p-2.5 rounded bg-canvas-bg border border-border-subtle font-mono text-[11px] overflow-x-auto text-text-body">
                  {JSON.stringify(selectedStep.details, null, 2)}
                </pre>
              </div>
            </div>
          ) : (
            <p className="text-xs text-text-muted">Select a node on the canvas to inspect its details.</p>
          )}
        </div>
      </div>
    </div>
  )
}
