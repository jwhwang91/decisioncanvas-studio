import type { PointerEvent as ReactPointerEvent } from 'react';
import { Handle, NodeResizer, Position, type NodeProps } from '@xyflow/react';
import type { RuntimeExecutionStatus, WorkflowNode, WorkflowPort } from '@/types/workflow';

export type PortActivation = {
  nodeId: string;
  direction: 'in' | 'out';
  port: WorkflowPort;
  handleId: string;
  clientX: number;
  clientY: number;
};

type NodeData = {
  workflowNode: WorkflowNode;
  signalHighlighted?: boolean;
  onResizeNode?: (nodeId: string, width: number, height: number) => void;
  onPortClick?: (activation: PortActivation) => void;
  pendingHandleId?: string | null;
  runtimeStatus?: RuntimeExecutionStatus;
  onManualSwitchToggle?: (nodeId: string) => void;
};

const categoryTitles: Record<string, string> = {
  input: 'INPUT', data: 'DATA', transform: 'TRANSFORM', memory: 'MEMORY', agent: 'AGENT',
  validation: 'GATE', control: 'ROUTER', visualization: 'VIEW', storage: 'STORE', human: 'HUMAN', action: 'ACTION', resource: 'RESOURCE',
};

function handleId(direction: 'in' | 'out', portId: string, type: string) {
  return `${direction}:${portId}:${type}`;
}

function PortBadge({ nodeId, port, direction, onPortClick, pendingHandleId }: {
  nodeId: string;
  port: WorkflowPort;
  direction: 'input' | 'output';
  onPortClick?: (activation: PortActivation) => void;
  pendingHandleId?: string | null;
}) {
  const wireDirection = direction === 'input' ? 'in' : 'out';
  const id = handleId(wireDirection, port.id, port.data_type);
  const handleClass = port.data_type === 'Control' ? 'controlHandle' : 'dataHandle';
  const pending = pendingHandleId === id;

  const activate = (event: ReactPointerEvent<HTMLButtonElement>) => {
    event.preventDefault();
    event.stopPropagation();
    const bounds = event.currentTarget.getBoundingClientRect();
    onPortClick?.({
      nodeId,
      direction: wireDirection,
      port,
      handleId: id,
      clientX: bounds.left + bounds.width / 2,
      clientY: bounds.top + bounds.height / 2,
    });
  };

  return (
    <div className={`portCell ${direction} nodrag nopan`} title={`${port.label} · ${port.data_type}`}>
      {direction === 'input' ? (
        <>
          <Handle type="target" position={Position.Left} id={id} isConnectable={false} className={`${handleClass} passivePortHandle`} style={{ top: '50%', transform: 'translate(-50%, -50%)' }} />
          <button
            type="button"
            aria-label={`Connect input port ${port.label}`}
            className={`portActivator input nodrag nopan ${handleClass} ${pending ? 'pendingConnectionHandle' : ''}`}
            onPointerDown={activate}
          />
          <span>{port.label}</span><em>{port.data_type}</em>
        </>
      ) : (
        <>
          <span>{port.label}</span><em>{port.data_type}</em>
          <Handle type="source" position={Position.Right} id={id} isConnectable={false} className={`${handleClass} passivePortHandle`} style={{ top: '50%', transform: 'translate(50%, -50%)' }} />
          <button
            type="button"
            aria-label={`Connect output port ${port.label}`}
            className={`portActivator output nodrag nopan ${handleClass} ${pending ? 'pendingConnectionHandle' : ''}`}
            onPointerDown={activate}
          />
        </>
      )}
    </div>
  );
}

function ManualRouteSwitchFace({ node, onToggle }: { node: WorkflowNode; onToggle?: (nodeId: string) => void }) {
  const liveSelected = String(node.config.selected_route ?? 'results_only') === 'live_execute';
  const toggle = (event: ReactPointerEvent<HTMLButtonElement>) => {
    event.preventDefault();
    event.stopPropagation();
    onToggle?.(node.id);
  };

  return (
    <div className={`manualRouteSwitchFace ${liveSelected ? 'live' : 'safe'}`}>
      <div className={`manualSwitchDestination safe ${!liveSelected ? 'active' : ''}`}>RESULT / PAPER</div>
      <button
        type="button"
        className="manualSwitchLever nodrag nopan"
        aria-label={liveSelected ? 'Switch to result only path' : 'Switch to live execution path'}
        title="Select runtime route. Live execution remains protected by safety and approval gates."
        onPointerDown={toggle}
      >
        <span className="manualSwitchPivot" />
        <span className="manualSwitchArm" />
        <span className="manualSwitchContact safe" />
        <span className="manualSwitchContact live" />
      </button>
      <div className={`manualSwitchDestination live ${liveSelected ? 'active' : ''}`}>LIVE TRADE</div>
      <div className="manualSwitchFootnote">{liveSelected ? 'LIVE PATH SELECTED · STILL GATED' : 'SAFE ROUTE SELECTED'}</div>
    </div>
  );
}

export default function WorkflowNodeCard({ id, data, selected }: NodeProps) {
  const nodeData = data as unknown as NodeData;
  const node = nodeData.workflowNode;
  const runtimeStatus = nodeData.runtimeStatus ?? 'idle';
  const rowCount = Math.max(node.inputs.length, node.outputs.length);
  const rows = Array.from({ length: rowCount }, (_, index) => ({ input: node.inputs[index] ?? null, output: node.outputs[index] ?? null }));
  return (
    <div className={`flowNode category-${node.category} ${selected ? 'selected' : ''} ${nodeData.signalHighlighted ? 'netHighlighted' : ''} runtime-${runtimeStatus}`}>
      <NodeResizer isVisible={selected} minWidth={220} minHeight={82} maxWidth={780} maxHeight={680} lineClassName="workflowNodeResizeLine" handleClassName="workflowNodeResizeHandle" onResizeEnd={(_event, params) => nodeData.onResizeNode?.(id, params.width, params.height)} />
      <div className="flowNodeHeader">
        <span className="nodeCategory">{categoryTitles[node.category] ?? node.category.toUpperCase()}</span>
        <div className="nodeHeaderTitle"><strong title={node.label}>{node.label}</strong>{runtimeStatus !== 'idle' && <span className={`nodeRuntimeBadge ${runtimeStatus}`}>{runtimeStatus.toUpperCase()}</span>}</div>
      </div>
      {node.type === 'manual_route_switch' && <ManualRouteSwitchFace node={node} onToggle={nodeData.onManualSwitchToggle} />}
      {rows.length > 0 && (
        <div className="portGrid">
          {rows.map((row, index) => (
            <div className="portGridRow" key={`${node.id}_row_${index}`}>
              <div className="portLane left">{row.input ? <PortBadge nodeId={node.id} port={row.input} direction="input" onPortClick={nodeData.onPortClick} pendingHandleId={nodeData.pendingHandleId} /> : <div className="portSpacer" />}</div>
              <div className="portLane right">{row.output ? <PortBadge nodeId={node.id} port={row.output} direction="output" onPortClick={nodeData.onPortClick} pendingHandleId={nodeData.pendingHandleId} /> : <div className="portSpacer" />}</div>
            </div>
          ))}
        </div>
      )}
      {node.type === 'agent' && <div className="nodeMeta">{String(node.config.role ?? 'AGENT')} · {String(node.config.provider ?? 'provider')}</div>}
      {node.type === 'visualization' && <div className="nodeMeta">{String(node.config.widget ?? 'widget')}</div>}
      {node.type === 'credential_manager' && <div className="nodeMeta">LOCAL SECRET ALIASES · NO PORTS</div>}
      {node.type === 'knowledge_base' && <div className="nodeMeta">{String(node.config.collection_id ?? 'shared_knowledge')}</div>}
      {(node.type === 'ccxt_source' || node.type === 'data_source') && <div className="nodeMeta">{String(node.config.connector ?? 'data source')}</div>}
      {node.type === 'manual_route_switch' && <div className="nodeMeta">PHYSICAL ROUTE SELECTOR · DEFAULT SAFE</div>}
      {(node.type === 'paper_order_executor' || node.type === 'live_exchange_executor' || node.type === 'emergency_exit_executor') && <div className="nodeMeta">{String(node.config.mode ?? 'paper').toUpperCase()} · CONTROLLED ACTION</div>}
    </div>
  );
}
