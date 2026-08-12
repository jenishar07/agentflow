import React, { useState, useEffect, useCallback } from 'react';
import ReactFlow, { 
  MiniMap, 
  Controls, 
  Background, 
  useNodesState, 
  useEdgesState, 
  MarkerType 
} from 'reactflow';
import { 
  Play, 
  RotateCcw, 
  AlertTriangle, 
  CheckCircle, 
  XCircle, 
  Activity, 
  Shield, 
  Cpu, 
  RefreshCw, 
  Layers, 
  Clock, 
  ThumbsUp, 
  ThumbsDown,
  Hammer
} from 'lucide-react';

const API_BASE = '/api';

// Initial steps mapping to nodes
const INITIAL_STEPS = [
  { id: 'analyze', label: '1. Analyze Request', desc: 'Classifies intent & variables' },
  { id: 'retrieve', label: '2. Retrieve Info', desc: 'Fetches customer details' },
  { id: 'generate', label: '3. Generate Resolution', desc: 'Formulates action plan' },
  { id: 'update', label: '4. External Action', desc: 'Performs database updates' },
  { id: 'complete', label: '5. Complete Workflow', desc: 'Finalizes execution' }
];

export default function App() {
  const [workflowId, setWorkflowId] = useState('');
  const [workflow, setWorkflow] = useState(null);
  const [events, setEvents] = useState([]);
  const [reliability, setReliability] = useState(null);
  const [checkpoints, setCheckpoints] = useState([]);
  const [risk, setRisk] = useState(null);
  
  // Form State
  const [customerId, setCustomerId] = useState('123');
  const [requestText, setRequestText] = useState('Can you update customer 123 status to resolved?');
  const [failureType, setFailureType] = useState('API_TIMEOUT');
  const [failureStep, setFailureStep] = useState('Step 4');
  
  // React Flow state
  const [nodes, setNodes, onNodesChange] = useNodesState([]);
  const [edges, setEdges, onEdgesChange] = useEdgesState([]);

  // Toast / Status state
  const [statusMessage, setStatusMessage] = useState('');
  const [isInjecting, setIsInjecting] = useState(false);

  // Poll intervals
  useEffect(() => {
    if (!workflowId) return;

    const fetchData = async () => {
      try {
        // Fetch Workflow State
        const wfRes = await fetch(`${API_BASE}/workflows/${workflowId}`);
        if (wfRes.ok) {
          const wfData = await wfRes.json();
          setWorkflow(wfData);
        }

        // Fetch Audit Events
        const evRes = await fetch(`${API_BASE}/workflows/${workflowId}/events`);
        if (evRes.ok) {
          const evData = await evRes.json();
          setEvents(evData);
        }

        // Fetch Reliability Report
        const relRes = await fetch(`${API_BASE}/workflows/${workflowId}/reliability`);
        if (relRes.ok) {
          const relData = await relRes.json();
          setReliability(relData);
        }

        // Fetch Checkpoints
        const cpRes = await fetch(`${API_BASE}/workflows/${workflowId}/checkpoints`);
        if (cpRes.ok) {
          const cpData = await cpRes.json();
          setCheckpoints(cpData);
        }

        // Fetch Risk Evaluation
        const riskRes = await fetch(`${API_BASE}/workflows/${workflowId}/risk`);
        if (riskRes.ok) {
          const riskData = await riskRes.json();
          setRisk(riskData);
        }
      } catch (err) {
        console.error('Error polling workflow state:', err);
      }
    };

    fetchData();
    const interval = setInterval(fetchData, 1200);
    return () => clearInterval(interval);
  }, [workflowId]);

  // Sync React Flow nodes when workflow state changes
  useEffect(() => {
    if (!workflow) {
      // Draw initial gray workflow nodes if no active run
      const initNodes = INITIAL_STEPS.map((step, idx) => ({
        id: step.id,
        position: { x: 50, y: 30 + idx * 105 },
        data: { label: step.label, desc: step.desc, status: 'pending' },
        type: 'customNode',
      }));
      setNodes(initNodes);
      
      const initEdges = INITIAL_STEPS.slice(0, -1).map((step, idx) => ({
        id: `e-${step.id}-${INITIAL_STEPS[idx+1].id}`,
        source: step.id,
        target: INITIAL_STEPS[idx+1].id,
        animated: false,
        style: { stroke: '#1e293b', strokeWidth: 2 },
      }));
      setEdges(initEdges);
      return;
    }

    const currentStep = workflow.current_step;
    const workflowStatus = workflow.status.toLowerCase();

    // Map internal node status based on workflow step and status
    const updatedNodes = INITIAL_STEPS.map((step, idx) => {
      let nodeStatus = 'pending'; // default gray

      const currentIdx = INITIAL_STEPS.findIndex(s => s.id === currentStep);
      const stepIdx = INITIAL_STEPS.findIndex(s => s.id === step.id);

      if (stepIdx < currentIdx) {
        nodeStatus = 'completed'; // green
      } else if (stepIdx === currentIdx) {
        if (workflowStatus === 'completed') {
          nodeStatus = 'completed';
        } else if (workflowStatus === 'failed') {
          nodeStatus = 'failed'; // red
        } else if (workflowStatus === 'waiting_for_approval') {
          nodeStatus = 'approval'; // yellow
        } else if (workflowStatus === 'recovering') {
          nodeStatus = 'recovering'; // purple
        } else {
          nodeStatus = 'running'; // blue
        }
      }

      return {
        id: step.id,
        position: { x: 50, y: 30 + idx * 105 },
        data: { label: step.label, desc: step.desc, status: nodeStatus },
        type: 'customNode',
      };
    });

    const updatedEdges = INITIAL_STEPS.slice(0, -1).map((step, idx) => {
      const sourceIdx = INITIAL_STEPS.findIndex(s => s.id === step.id);
      const currentIdx = INITIAL_STEPS.findIndex(s => s.id === currentStep);
      const isActive = sourceIdx < currentIdx && workflowStatus === 'running';

      return {
        id: `e-${step.id}-${INITIAL_STEPS[idx+1].id}`,
        source: step.id,
        target: INITIAL_STEPS[idx+1].id,
        animated: isActive,
        style: { 
          stroke: isActive ? '#3b82f6' : sourceIdx < currentIdx ? '#10b981' : '#1e293b', 
          strokeWidth: 2.5 
        },
      };
    });

    setNodes(updatedNodes);
    setEdges(updatedEdges);
  }, [workflow, setNodes, setEdges]);

  // Create new workflow
  const handleCreateWorkflow = async () => {
    try {
      const res = await fetch(`${API_BASE}/workflows`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          customer_id: customerId,
          request_text: requestText
        })
      });
      if (res.ok) {
        const data = await res.json();
        setWorkflowId(data.workflow_id);
        setWorkflow(data);
        setStatusMessage(`New workflow ${data.workflow_id} initialized.`);
      }
    } catch (err) {
      console.error(err);
      setStatusMessage('Error creating workflow.');
    }
  };

  // Run Workflow
  const handleRunWorkflow = async () => {
    if (!workflowId) return;
    try {
      const res = await fetch(`${API_BASE}/workflows/${workflowId}/run`, { method: 'POST' });
      if (res.ok) {
        setStatusMessage('Workflow started.');
      }
    } catch (err) {
      console.error(err);
    }
  };

  // Resume Workflow
  const handleResumeWorkflow = async () => {
    if (!workflowId) return;
    try {
      const res = await fetch(`${API_BASE}/workflows/${workflowId}/resume`, { method: 'POST' });
      if (res.ok) {
        setStatusMessage('Workflow resumed.');
      }
    } catch (err) {
      console.error(err);
    }
  };

  // Inject failure
  const handleInjectFailure = async () => {
    if (!workflowId) {
      setStatusMessage('Create a workflow first before injecting failures.');
      return;
    }
    setIsInjecting(true);
    try {
      const res = await fetch(`${API_BASE}/workflows/${workflowId}/crash-lab/inject`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          failure_type: failureType,
          step: failureStep
        })
      });
      if (res.ok) {
        setStatusMessage(`Failure injected: ${failureType} at ${failureStep}.`);
      }
    } catch (err) {
      console.error(err);
    } finally {
      setIsInjecting(false);
    }
  };

  // Resolve Human Approval (Approve/Reject)
  const handleResolveApproval = async (approvalId, action) => {
    try {
      const res = await fetch(`${API_BASE}/approvals/${approvalId}/${action}`, {
        method: 'POST'
      });
      if (res.ok) {
        setStatusMessage(`Action proposal ${action === 'approve' ? 'APPROVED' : 'REJECTED'}.`);
      }
    } catch (err) {
      console.error(err);
    }
  };

  // Render node custom representation
  const customNodeTypes = {
    customNode: ({ data }) => {
      let bgClass = 'bg-slate-900 border-slate-700 text-slate-400';
      let icon = <Clock className="w-4 h-4 text-slate-500" />;

      if (data.status === 'completed') {
        bgClass = 'bg-emerald-950/80 border-emerald-500/50 text-emerald-100 shadow-emerald-900/10';
        icon = <CheckCircle className="w-4 h-4 text-emerald-400" />;
      } else if (data.status === 'running') {
        bgClass = 'bg-blue-950/80 border-blue-500/80 text-blue-100 animate-pulse';
        icon = <Activity className="w-4 h-4 text-blue-400 animate-spin" style={{ animationDuration: '3s' }} />;
      } else if (data.status === 'approval') {
        bgClass = 'bg-amber-950/80 border-amber-500/80 text-amber-100';
        icon = <Shield className="w-4 h-4 text-amber-400 animate-bounce" />;
      } else if (data.status === 'failed') {
        bgClass = 'bg-rose-950/80 border-rose-500/80 text-rose-100';
        icon = <XCircle className="w-4 h-4 text-rose-400" />;
      } else if (data.status === 'recovering') {
        bgClass = 'bg-violet-950/80 border-violet-500/80 text-violet-100';
        icon = <RefreshCw className="w-4 h-4 text-violet-400 animate-spin" />;
      }

      return (
        <div className={`p-3 border rounded-xl glass shadow-md w-[220px] ${bgClass}`}>
          <div className="flex items-center gap-2 mb-1">
            {icon}
            <span className="font-bold text-xs tracking-wide">{data.label}</span>
          </div>
          <p className="text-[10px] opacity-75">{data.desc}</p>
        </div>
      );
    }
  };

  // Find active approval if waiting
  const pendingApproval = events.find(e => e.event_type === 'APPROVAL_REQUESTED' && workflow?.status === 'waiting_for_approval');
  const approvalId = pendingApproval?.metadata?.approval_id;

  // Render latest recovery status
  const latestFailureEvent = [...events].reverse().find(e => e.event_type === 'STEP_FAILED' || e.event_type === 'FAILURE_CLASSIFIED');
  const recoveryStartedEvent = [...events].reverse().find(e => e.event_type === 'RECOVERY_STARTED');

  return (
    <div className="min-h-full flex flex-col bg-slate-950 text-slate-100">
      {/* Header */}
      <header className="border-b border-slate-900 bg-slate-950/80 backdrop-blur-md sticky top-0 z-50 p-4">
        <div className="max-w-7xl mx-auto flex flex-col md:flex-row justify-between items-start md:items-center gap-4">
          <div>
            <div className="flex items-center gap-2">
              <span className="px-2 py-0.5 rounded text-[10px] uppercase font-bold tracking-wider bg-blue-600 text-white">MVP</span>
              <h1 className="text-2xl font-extrabold tracking-tight bg-gradient-to-r from-blue-400 to-indigo-400 bg-clip-text text-transparent">
                AgentFlow
              </h1>
            </div>
            <p className="text-xs text-slate-400 mt-1 max-w-2xl font-light">
              Autonomous Governance & Execution Reliability Runtime — <span className="font-medium text-slate-300">Break it before production does.</span>
            </p>
          </div>
          
          <div className="flex flex-wrap items-center gap-2">
            {workflowId && (
              <span className="text-xs font-mono bg-slate-900 px-3 py-1.5 rounded-lg border border-slate-800 text-slate-400">
                ACTIVE WORKFLOW: <span className="text-blue-400 font-bold">{workflowId}</span>
              </span>
            )}
            
            <button
              onClick={handleCreateWorkflow}
              className="px-4 py-1.5 text-xs font-bold bg-blue-600 hover:bg-blue-500 rounded-lg shadow-lg hover:shadow-blue-500/10 active:scale-95 transition-all flex items-center gap-1.5"
            >
              <Cpu className="w-3.5 h-3.5" /> Initialize Agent
            </button>
            
            <button
              onClick={handleRunWorkflow}
              disabled={!workflowId || workflow?.status === 'running' || workflow?.status === 'completed'}
              className="px-4 py-1.5 text-xs font-bold bg-emerald-600 hover:bg-emerald-500 disabled:opacity-50 disabled:pointer-events-none rounded-lg shadow-lg active:scale-95 transition-all flex items-center gap-1.5"
            >
              <Play className="w-3.5 h-3.5" /> Start
            </button>

            <button
              onClick={handleResumeWorkflow}
              disabled={!workflowId || (workflow?.status !== 'failed' && workflow?.status !== 'waiting_for_approval')}
              className="px-4 py-1.5 text-xs font-bold bg-violet-600 hover:bg-violet-500 disabled:opacity-50 disabled:pointer-events-none rounded-lg shadow-lg active:scale-95 transition-all flex items-center gap-1.5"
            >
              <RotateCcw className="w-3.5 h-3.5" /> Force Resume
            </button>
          </div>
        </div>
      </header>

      {/* Main Dashboard Layout */}
      <main className="flex-1 max-w-7xl w-full mx-auto p-4 grid grid-cols-1 lg:grid-cols-12 gap-4 pb-28">
        
        {/* Left panel - Workflow Visualization */}
        <section className="lg:col-span-4 border border-slate-900 rounded-2xl glass p-4 flex flex-col h-[580px] shadow-2xl relative overflow-hidden">
          <div className="flex justify-between items-center mb-3">
            <h2 className="text-sm font-bold flex items-center gap-2">
              <Layers className="w-4 h-4 text-blue-400" /> Agent Step Flow
            </h2>
            <div className="flex items-center gap-1">
              <span className={`w-2.5 h-2.5 rounded-full ${workflow?.status === 'running' ? 'bg-blue-500 animate-ping' : workflow?.status === 'completed' ? 'bg-emerald-500' : workflow?.status === 'waiting_for_approval' ? 'bg-amber-500' : workflow?.status === 'failed' ? 'bg-rose-500' : 'bg-slate-700'}`} />
              <span className="text-[10px] font-bold text-slate-400 uppercase font-mono">{workflow?.status || 'idle'}</span>
            </div>
          </div>
          
          <div className="flex-1 w-full rounded-xl border border-slate-800/50 bg-[#0B0F19] relative">
            <ReactFlow
              nodes={nodes}
              edges={edges}
              nodeTypes={customNodeTypes}
              fitView
              fitViewOptions={{ padding: 0.15 }}
              proOptions={{ hideAttribution: true }}
              nodesConnectable={false}
              nodesDraggable={false}
            >
              <Background color="#1e293b" gap={16} size={1} />
            </ReactFlow>
          </div>
        </section>

        {/* Center Panel - Execution Timeline */}
        <section className="lg:col-span-4 border border-slate-900 rounded-2xl glass p-4 flex flex-col h-[580px] shadow-2xl">
          <h2 className="text-sm font-bold mb-3 flex items-center gap-2">
            <Clock className="w-4 h-4 text-indigo-400" /> Audit Log Timeline
          </h2>
          
          <div className="flex-1 overflow-y-auto pr-1 space-y-3 font-mono text-[11px]">
            {events.length === 0 ? (
              <div className="h-full flex flex-col justify-center items-center text-slate-500 text-center p-4">
                <Clock className="w-8 h-8 opacity-20 mb-2" />
                <p>No execution events recorded yet.</p>
                <p className="text-[10px] mt-1 opacity-70">Initialize and start the agent above.</p>
              </div>
            ) : (
              events.map((evt, idx) => {
                let badgeColor = 'bg-slate-900 text-slate-400 border-slate-800';
                if (evt.event_type.includes('COMPLETED') || evt.event_type.includes('ALLOWED')) {
                  badgeColor = 'bg-emerald-950/50 text-emerald-400 border-emerald-800/30';
                } else if (evt.event_type.includes('FAILED') || evt.event_type.includes('BLOCKED')) {
                  badgeColor = 'bg-rose-950/50 text-rose-400 border-rose-800/30';
                } else if (evt.event_type.includes('RECOVERY') || evt.event_type.includes('RESTORED') || evt.event_type.includes('RESUMED')) {
                  badgeColor = 'bg-violet-950/50 text-violet-400 border-violet-800/30';
                } else if (evt.event_type.includes('APPROVAL')) {
                  badgeColor = 'bg-amber-950/50 text-amber-400 border-amber-800/30';
                }

                return (
                  <div key={evt.event_id} className="p-2.5 rounded-xl border border-slate-900 bg-slate-950/40 relative">
                    <div className="flex justify-between items-center mb-1">
                      <span className={`px-2 py-0.5 border rounded text-[9px] font-bold ${badgeColor}`}>
                        {evt.event_type}
                      </span>
                      <span className="text-[9px] text-slate-500 font-sans">
                        {evt.timestamp.split('T')[1].substring(0, 8)}
                      </span>
                    </div>
                    <p className="text-slate-300 font-sans leading-relaxed">
                      Step: <span className="text-slate-400 font-mono text-[10px]">{evt.step}</span>
                      {evt.metadata && Object.keys(evt.metadata).length > 0 && (
                        <span className="block text-[10px] text-slate-500 font-mono bg-slate-950/80 p-1.5 rounded mt-1 overflow-x-auto">
                          {JSON.stringify(evt.metadata)}
                        </span>
                      )}
                    </p>
                  </div>
                );
              })
            )}
          </div>
        </section>

        {/* Right Panel - Governance & Reliability panel */}
        <section className="lg:col-span-4 flex flex-col gap-4 h-[580px]">
          
          {/* Risk Panel & Approval */}
          <div className="border border-slate-900 rounded-2xl glass p-4 flex-1 flex flex-col justify-between shadow-2xl">
            <div>
              <h2 className="text-sm font-bold mb-3 flex items-center gap-2">
                <Shield className="w-4 h-4 text-amber-500" /> Execution Gate & Risk Panel
              </h2>
              
              {risk ? (
                <div className="space-y-4">
                  {/* Gauge */}
                  <div className="flex items-center gap-4 bg-slate-950/50 p-3 rounded-xl border border-slate-900">
                    <div className="relative flex justify-center items-center w-14 h-14 rounded-full border-4 border-slate-800" style={{ borderColor: risk.risk_score >= 0.7 ? '#ef4444' : risk.risk_score >= 0.4 ? '#f59e0b' : '#10b981' }}>
                      <span className="text-xs font-black">{risk.risk_score}</span>
                    </div>
                    <div>
                      <h3 className="text-xs font-bold text-slate-400">Risk Assessment</h3>
                      <p className="text-sm font-extrabold" style={{ color: risk.risk_score >= 0.7 ? '#f43f5e' : risk.risk_score >= 0.4 ? '#f59e0b' : '#10b981' }}>
                        {risk.decision}
                      </p>
                    </div>
                  </div>

                  {/* Reasons */}
                  <div className="space-y-1.5">
                    <h4 className="text-[10px] font-bold text-slate-500 uppercase tracking-wider">Evaluation Reasons</h4>
                    <ul className="text-xs space-y-1">
                      {risk.reasons.map((r, i) => (
                        <li key={i} className="flex items-start gap-1 text-slate-300">
                          <span className="text-amber-500">•</span> {r}
                        </li>
                      ))}
                    </ul>
                  </div>

                  {/* Human Approval Gate */}
                  {workflow?.status === 'waiting_for_approval' && approvalId && (
                    <div className="p-3 bg-amber-950/40 border border-amber-500/40 rounded-xl space-y-3 animate-pulse">
                      <div className="flex items-center gap-2">
                        <AlertTriangle className="w-4 h-4 text-amber-400" />
                        <h4 className="text-xs font-bold text-amber-100">HUMAN APPROVAL REQUIRED</h4>
                      </div>
                      <p className="text-[11px] text-amber-200 leading-snug">
                        Action proposal: <span className="font-mono text-slate-300">{workflow?.state?.action_proposal?.action}</span> using tool <span className="font-mono text-slate-300">{workflow?.state?.action_proposal?.tool}</span>.
                      </p>
                      <div className="grid grid-cols-2 gap-2">
                        <button
                          onClick={() => handleResolveApproval(approvalId, 'approve')}
                          className="py-1.5 bg-emerald-600 hover:bg-emerald-500 rounded-lg text-xs font-bold flex items-center justify-center gap-1 text-white shadow-md shadow-emerald-950/50"
                        >
                          <ThumbsUp className="w-3 h-3" /> Approve
                        </button>
                        <button
                          onClick={() => handleResolveApproval(approvalId, 'reject')}
                          className="py-1.5 bg-rose-600 hover:bg-rose-500 rounded-lg text-xs font-bold flex items-center justify-center gap-1 text-white shadow-md shadow-rose-950/50"
                        >
                          <ThumbsDown className="w-3 h-3" /> Reject
                        </button>
                      </div>
                    </div>
                  )}
                </div>
              ) : (
                <div className="h-28 flex items-center justify-center text-slate-500 text-xs text-center border border-dashed border-slate-800 rounded-xl p-3">
                  Waiting for step 3 to evaluate action proposals.
                </div>
              )}
            </div>

            {/* Checkpoints snapshot */}
            <div className="border-t border-slate-900 pt-3 mt-3">
              <h3 className="text-xs font-bold mb-2 flex items-center gap-1.5 text-slate-400">
                <Layers className="w-3.5 h-3.5 text-blue-400" /> Checkpoints created ({checkpoints.length})
              </h3>
              <div className="flex gap-1.5 overflow-x-auto pb-1">
                {checkpoints.length === 0 ? (
                  <span className="text-[10px] text-slate-500 italic">No checkpoints saved yet</span>
                ) : (
                  checkpoints.map(cp => (
                    <span 
                      key={cp.checkpoint_id} 
                      title={`Step: ${cp.step_id}`}
                      className="px-2 py-1 bg-slate-900 border border-slate-800 rounded-lg text-[9px] font-mono text-slate-300 flex-shrink-0"
                    >
                      {cp.checkpoint_id}
                    </span>
                  ))
                )}
              </div>
            </div>
          </div>

          {/* Reliability Report */}
          <div className="border border-slate-900 rounded-2xl glass p-4 h-[220px] shadow-2xl flex flex-col justify-between">
            <h2 className="text-sm font-bold flex items-center gap-2">
              <Activity className="w-4 h-4 text-emerald-400" /> Reliability Report
            </h2>
            
            {reliability ? (
              <div className="grid grid-cols-2 gap-3 flex-1 mt-3">
                <div className="bg-slate-950/50 p-2.5 rounded-xl border border-slate-900/60 flex flex-col justify-center">
                  <span className="text-[10px] text-slate-500 font-bold uppercase tracking-wider">Injected / Recovered</span>
                  <span className="text-lg font-black text-blue-400 mt-0.5">
                    {reliability.failures_injected} <span className="text-xs text-slate-600">/</span> {reliability.failures_recovered}
                  </span>
                </div>
                
                <div className="bg-slate-950/50 p-2.5 rounded-xl border border-slate-900/60 flex flex-col justify-center">
                  <span className="text-[10px] text-slate-500 font-bold uppercase tracking-wider">Success Rate</span>
                  <span className="text-lg font-black mt-0.5" style={{ color: reliability.recovery_success_rate >= 0.8 ? '#10b981' : reliability.recovery_success_rate >= 0.4 ? '#f59e0b' : '#f43f5e' }}>
                    {Math.round(reliability.recovery_success_rate * 100)}%
                  </span>
                </div>

                <div className="bg-slate-950/50 p-2.5 rounded-xl border border-slate-900/60 flex flex-col justify-center">
                  <span className="text-[10px] text-slate-500 font-bold uppercase tracking-wider">Blocked Actions</span>
                  <span className="text-lg font-black text-rose-500 mt-0.5">{reliability.blocked_unsafe_actions}</span>
                </div>

                <div className="bg-slate-950/50 p-2.5 rounded-xl border border-slate-900/60 flex flex-col justify-center">
                  <span className="text-[10px] text-slate-500 font-bold uppercase tracking-wider">Avg Recovery Time</span>
                  <span className="text-lg font-black text-slate-300 mt-0.5">{reliability.recovery_time}s</span>
                </div>
              </div>
            ) : (
              <div className="flex-1 flex items-center justify-center text-slate-600 text-xs italic">
                Report will populate after workflow start.
              </div>
            )}
          </div>
        </section>

      </main>

      {/* Bottom Panel - Crash Lab Controls */}
      <footer className="border-t border-slate-900 bg-slate-950/80 backdrop-blur-md fixed bottom-0 left-0 right-0 z-50 p-4">
        <div className="max-w-7xl mx-auto flex flex-col lg:flex-row items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <div className="p-2 bg-rose-950/30 border border-rose-500/30 rounded-xl text-rose-400 animate-pulse">
              <Hammer className="w-5 h-5" />
            </div>
            <div>
              <h2 className="text-sm font-extrabold text-rose-400 tracking-wide uppercase">Agent Crash Lab</h2>
              <p className="text-[11px] text-slate-500">Inject deterministic step-level faults into the running agent flow.</p>
            </div>
          </div>

          {/* Controls */}
          <div className="flex flex-wrap items-center gap-3 w-full lg:w-auto justify-end">
            <div className="flex flex-col">
              <label className="text-[9px] font-bold text-slate-500 uppercase mb-1">Failure Type</label>
              <select
                value={failureType}
                onChange={(e) => setFailureType(e.target.value)}
                className="bg-slate-900 border border-slate-800 rounded-lg px-3 py-1.5 text-xs focus:outline-none focus:border-rose-500 font-bold text-slate-200"
              >
                <option value="API_TIMEOUT">API TIMEOUT (RETRY)</option>
                <option value="TOOL_FAILURE">TOOL FAILURE (RETRY)</option>
                <option value="LLM_FAILURE">LLM FAILURE (RETRY)</option>
                <option value="DATABASE_FAILURE">DATABASE FAILURE (ROLLBACK)</option>
                <option value="INVALID_OUTPUT">INVALID OUTPUT (RETRY)</option>
                <option value="PERMISSION_VIOLATION">PERMISSION VIOLATION (BLOCK)</option>
              </select>
            </div>

            <div className="flex flex-col">
              <label className="text-[9px] font-bold text-slate-500 uppercase mb-1">Failure Step</label>
              <select
                value={failureStep}
                onChange={(e) => setFailureStep(e.target.value)}
                className="bg-slate-900 border border-slate-800 rounded-lg px-3 py-1.5 text-xs focus:outline-none focus:border-rose-500 font-bold text-slate-200"
              >
                <option value="Step 1">Step 1 - Analyze request</option>
                <option value="Step 2">Step 2 - Retrieve customer</option>
                <option value="Step 3">Step 3 - Generate resolution</option>
                <option value="Step 4">Step 4 - Update customer</option>
              </select>
            </div>

            <button
              onClick={handleInjectFailure}
              disabled={isInjecting || !workflowId}
              className="px-5 py-2 mt-4 bg-rose-600 hover:bg-rose-500 disabled:opacity-40 disabled:pointer-events-none rounded-lg text-xs font-black uppercase text-white shadow-lg shadow-rose-950/40 active:scale-95 transition-all flex items-center gap-1.5"
            >
              💥 Inject Failure
            </button>
          </div>

          {/* Recovery Warning display */}
          <div className="flex items-center gap-2 border border-slate-900 bg-slate-950 p-2.5 rounded-xl w-full lg:w-[350px] min-h-[50px] overflow-hidden text-[11px]">
            {latestFailureEvent ? (
              <div className="w-full">
                <div className="flex justify-between items-center font-bold text-rose-400">
                  <span className="flex items-center gap-1">💥 FAILURE DETECTED</span>
                  <span>
                    {recoveryStartedEvent?.metadata?.strategy === 'RETRY' ? `RETRYING (${recoveryStartedEvent?.metadata?.attempt || 1}/3)` : 'ROLLING BACK...'}
                  </span>
                </div>
                <div className="text-[10px] text-slate-400 mt-1 truncate">
                  Error: <span className="font-mono text-rose-200">{latestFailureEvent?.metadata?.error_msg || latestFailureEvent?.metadata?.error || 'Unknown Error'}</span>
                </div>
              </div>
            ) : workflow?.status === 'completed' ? (
              <div className="text-emerald-400 font-bold flex items-center gap-1.5">
                <CheckCircle className="w-4 h-4" /> RECOVERY SUCCESSFUL ✓ WORKFLOW COMPLETED ✓
              </div>
            ) : (
              <div className="text-slate-500 italic flex items-center gap-1.5">
                <Activity className="w-4 h-4 opacity-40 animate-pulse" /> System monitors: Standby. Ready for injection.
              </div>
            )}
          </div>
        </div>
      </footer>

      {/* Setup configuration overlay if no active workflow */}
      {!workflowId && (
        <div className="fixed inset-0 z-40 bg-slate-950/90 flex justify-center items-center p-4 backdrop-blur-sm">
          <div className="max-w-md w-full glass border border-slate-800 rounded-2xl p-6 space-y-4 shadow-2xl">
            <div>
              <h2 className="text-lg font-extrabold flex items-center gap-2 text-blue-400">
                <Cpu className="w-5 h-5 text-blue-400" /> Start Customer Support Agent
              </h2>
              <p className="text-xs text-slate-500 mt-1">Configure customer ID and request text to instantiate a workflow run.</p>
            </div>

            <div className="space-y-3">
              <div>
                <label className="text-[10px] font-bold text-slate-500 uppercase tracking-wider block mb-1">Customer ID</label>
                <input 
                  type="text" 
                  value={customerId}
                  onChange={(e) => setCustomerId(e.target.value)}
                  className="w-full bg-slate-900 border border-slate-800 rounded-lg px-3 py-2 text-xs focus:outline-none focus:border-blue-500 text-slate-200"
                />
              </div>

              <div>
                <label className="text-[10px] font-bold text-slate-500 uppercase tracking-wider block mb-1">Customer Request Text</label>
                <textarea
                  rows={3}
                  value={requestText}
                  onChange={(e) => setRequestText(e.target.value)}
                  className="w-full bg-slate-900 border border-slate-800 rounded-lg px-3 py-2 text-xs focus:outline-none focus:border-blue-500 text-slate-200 resize-none"
                />
              </div>
            </div>

            <button
              onClick={handleCreateWorkflow}
              className="w-full py-2.5 bg-blue-600 hover:bg-blue-500 font-bold rounded-lg text-xs tracking-wider uppercase text-white shadow-lg shadow-blue-900/20 active:scale-95 transition-all"
            >
              🚀 Initialize & Load Dashboard
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
