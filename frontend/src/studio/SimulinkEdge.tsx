import { BaseEdge, EdgeLabelRenderer, useReactFlow, type EdgeProps } from '@xyflow/react';
import type { PointerEvent as ReactPointerEvent } from 'react';
import type { RuntimeExecutionStatus, WorkflowEdgeRouting } from '@/types/workflow';

type RouteScope = 'edge' | 'net';
type SimulinkEdgeData = {
  edgeType?: 'data' | 'control';
  branchCount?: number;
  netHighlighted?: boolean;
  isPrimaryNetEdge?: boolean;
  branchX?: number;
  escapeX?: number;
  feedback?: boolean;
  feedbackLaneY?: number;
  runtimeStatus?: RuntimeExecutionStatus;
  onNetSelect?: (edgeId: string) => void;
  onRoutingEditStart?: () => void;
  onRoutingChange?: (edgeId: string, routing: Partial<WorkflowEdgeRouting>, scope: RouteScope) => void;
};

type EditableSegmentProps = {
  path: string;
  orientation: 'vertical' | 'horizontal';
  active: boolean;
  title: string;
  onSelect?: () => void;
  onStart?: () => void;
  onMove: (position: { x: number; y: number }) => void;
};

/**
 * Simulink-style segment editing: the wire segment itself is the drag target.
 * A wide transparent hit stroke sits above the visible edge, so the user no longer
 * has to capture a tiny routing pill. A segment moves only in its valid direction.
 */
function EditableSegment({ path, orientation, active, title, onSelect, onStart, onMove }: EditableSegmentProps) {
  const { screenToFlowPosition } = useReactFlow();

  function beginDrag(event: ReactPointerEvent<SVGPathElement>) {
    event.preventDefault();
    event.stopPropagation();
    onSelect?.();

    const startX = event.clientX;
    const startY = event.clientY;
    const documentRef = event.currentTarget.ownerDocument;
    const body = documentRef.body;
    let hasMoved = false;

    const handleMove = (moveEvent: PointerEvent) => {
      const distance = Math.hypot(moveEvent.clientX - startX, moveEvent.clientY - startY);
      if (!hasMoved && distance < 3) return;
      if (!hasMoved) {
        hasMoved = true;
        onStart?.();
        body.classList.add('wireRoutingDragActive');
      }
      moveEvent.preventDefault();
      moveEvent.stopPropagation();
      const position = screenToFlowPosition(
        { x: moveEvent.clientX, y: moveEvent.clientY },
        { snapToGrid: true },
      );
      onMove(position);
    };

    const handleFinish = (finishEvent: PointerEvent) => {
      if (hasMoved) {
        finishEvent.preventDefault();
        finishEvent.stopPropagation();
      }
      body.classList.remove('wireRoutingDragActive');
      documentRef.removeEventListener('pointermove', handleMove, true);
      documentRef.removeEventListener('pointerup', handleFinish, true);
      documentRef.removeEventListener('pointercancel', handleFinish, true);
    };

    documentRef.addEventListener('pointermove', handleMove, true);
    documentRef.addEventListener('pointerup', handleFinish, true);
    documentRef.addEventListener('pointercancel', handleFinish, true);
  }

  return (
    <g className={`editableWireSegment ${orientation} ${active ? 'signal-selected' : ''}`}>
      <path
        d={path}
        className={`wireSegmentHitTarget nodrag nopan nowheel ${orientation}`}
        aria-label={title}
        onPointerDown={beginDrag}
      />
      <path d={path} className="wireSegmentHoverGuide" />
    </g>
  );
}

/**
 * Orthogonal, manually-editable signal wire.
 * A fan-out net shares one source trunk; backward links use a local feedback lane.
 * Internal segments are moved directly by dragging the wire itself.
 */
export default function SimulinkEdge({ id, sourceX, sourceY, targetX, targetY, markerEnd, selected, data, label }: EdgeProps) {
  const edgeData = (data ?? {}) as SimulinkEdgeData;
  const isControl = edgeData.edgeType === 'control';
  const runtimeStatus = edgeData.runtimeStatus ?? 'idle';
  const signalSelected = selected || Boolean(edgeData.netHighlighted);
  const isRunning = runtimeStatus === 'running' || runtimeStatus === 'live';
  const highlighted = signalSelected || runtimeStatus !== 'idle';
  const branchCount = edgeData.branchCount ?? 1;
  const baseStroke = isControl ? '#f5b84b' : '#71a7ff';
  const stroke = isRunning
    ? '#ffffff'
    : runtimeStatus === 'completed'
      ? '#3bd18f'
      : runtimeStatus === 'blocked' || runtimeStatus === 'failed'
        ? '#ff5570'
        : baseStroke;

  const escapeX = edgeData.escapeX ?? sourceX + 46;
  const branchX = edgeData.branchX ?? Math.max(sourceX + 48, targetX - 40);
  const feedbackLaneY = edgeData.feedbackLaneY ?? Math.max(sourceY, targetY) + 90;
  const isFeedback = Boolean(edgeData.feedback);
  const fanOut = branchCount > 1 && !isFeedback;

  const edgePath = isFeedback
    ? `M ${sourceX} ${sourceY} H ${escapeX} V ${feedbackLaneY} H ${branchX} V ${targetY} H ${targetX}`
    : fanOut
      ? `M ${sourceX} ${sourceY} H ${escapeX} V ${targetY} H ${targetX}`
      : `M ${sourceX} ${sourceY} H ${branchX} V ${targetY} H ${targetX}`;

  const labelX = isFeedback ? branchX : fanOut ? escapeX : branchX;
  const labelY = isFeedback ? feedbackLaneY - 10 : targetY - 11;
  const edgeClassName = [
    'simulinkWire',
    isControl ? 'control' : 'data',
    `wire-${runtimeStatus}`,
    signalSelected ? 'signal-selected' : '',
  ].filter(Boolean).join(' ');

  const onStart = edgeData.onRoutingEditStart;
  const onRoute = edgeData.onRoutingChange;
  const onSelect = () => edgeData.onNetSelect?.(id);

  return (
    <>
      <BaseEdge
        id={id}
        className={edgeClassName}
        path={edgePath}
        markerEnd={markerEnd}
        interactionWidth={22}
        style={{
          stroke,
          strokeWidth: isRunning ? 4 : highlighted ? 3.25 : 2,
          strokeDasharray: isRunning ? '12 8' : isControl ? '7 5' : undefined,
          opacity: highlighted ? 1 : 0.78,
          filter: isRunning ? 'drop-shadow(0 0 7px rgba(255,255,255,.95))' : highlighted ? `drop-shadow(0 0 5px ${stroke})` : undefined,
        }}
      />

      {fanOut && (
        <circle className={`simulinkJunction ${highlighted ? 'highlighted' : ''} ${isRunning ? 'running' : ''}`} cx={escapeX} cy={targetY} r={highlighted ? 4.5 : 3.5} fill={stroke} />
      )}

      {label && (highlighted || isRunning) && (
        <EdgeLabelRenderer>
          <span className={`simulinkEdgeLabel ${isControl ? 'control' : 'data'} nopan nodrag`} style={{ transform: `translate(-50%, -50%) translate(${labelX}px, ${labelY}px)` }}>{String(label)}</span>
        </EdgeLabelRenderer>
      )}

      {onRoute && !isFeedback && fanOut && (
        <EditableSegment
          path={`M ${escapeX} ${sourceY} V ${targetY}`}
          orientation="vertical"
          active={signalSelected}
          title="Drag signal trunk left or right"
          onSelect={onSelect}
          onStart={onStart}
          onMove={(position) => onRoute(id, { escape_x: position.x }, 'net')}
        />
      )}

      {onRoute && !isFeedback && !fanOut && sourceY !== targetY && (
        <EditableSegment
          path={`M ${branchX} ${sourceY} V ${targetY}`}
          orientation="vertical"
          active={signalSelected}
          title="Drag vertical wire segment left or right"
          onSelect={onSelect}
          onStart={onStart}
          onMove={(position) => onRoute(id, { branch_x: position.x }, 'edge')}
        />
      )}

      {onRoute && isFeedback && (
        <>
          <EditableSegment
            path={`M ${escapeX} ${sourceY} V ${feedbackLaneY}`}
            orientation="vertical"
            active={signalSelected}
            title="Drag feedback exit segment left or right"
            onSelect={onSelect}
            onStart={onStart}
            onMove={(position) => onRoute(id, { escape_x: position.x }, 'edge')}
          />
          <EditableSegment
            path={`M ${escapeX} ${feedbackLaneY} H ${branchX}`}
            orientation="horizontal"
            active={signalSelected}
            title="Drag feedback return lane up or down"
            onSelect={onSelect}
            onStart={onStart}
            onMove={(position) => onRoute(id, { feedback_lane_y: position.y }, 'edge')}
          />
          <EditableSegment
            path={`M ${branchX} ${feedbackLaneY} V ${targetY}`}
            orientation="vertical"
            active={signalSelected}
            title="Drag feedback target approach left or right"
            onSelect={onSelect}
            onStart={onStart}
            onMove={(position) => onRoute(id, { branch_x: position.x }, 'edge')}
          />
        </>
      )}
    </>
  );
}
