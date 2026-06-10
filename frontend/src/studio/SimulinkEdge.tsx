import { BaseEdge, EdgeLabelRenderer, getSmoothStepPath, type EdgeProps } from '@xyflow/react';
import type { RuntimeExecutionStatus } from '@/types/workflow';

type SimulinkEdgeData = {
  edgeType?: 'data' | 'control';
  branchCount?: number;
  netHighlighted?: boolean;
  isPrimaryNetEdge?: boolean;
  runtimeStatus?: RuntimeExecutionStatus;
  onNetSelect?: (edgeId: string) => void;
};

export default function SimulinkEdge({ id, sourceX, sourceY, sourcePosition, targetX, targetY, targetPosition, markerEnd, selected, data, label }: EdgeProps) {
  const edgeData = (data ?? {}) as SimulinkEdgeData;
  const isControl = edgeData.edgeType === 'control';
  const runtimeStatus = edgeData.runtimeStatus ?? 'idle';
  const signalSelected = selected || Boolean(edgeData.netHighlighted);
  const isRunning = runtimeStatus === 'running' || runtimeStatus === 'live';
  const highlighted = signalSelected || runtimeStatus !== 'idle';

  const baseStroke = isControl ? '#f5b84b' : '#71a7ff';
  const stroke = isRunning
    ? '#ffffff'
    : runtimeStatus === 'completed'
      ? '#3bd18f'
      : runtimeStatus === 'blocked' || runtimeStatus === 'failed'
        ? '#ff5570'
        : baseStroke;

  const [edgePath, labelX, labelY] = getSmoothStepPath({
    sourceX, sourceY, sourcePosition,
    targetX, targetY, targetPosition,
    borderRadius: 12,
  });

  const edgeClassName = [
    'simulinkWire',
    isControl ? 'control' : 'data',
    `wire-${runtimeStatus}`,
    signalSelected ? 'signal-selected' : '',
  ].filter(Boolean).join(' ');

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
          filter: isRunning
            ? 'drop-shadow(0 0 7px rgba(255,255,255,.95))'
            : highlighted
              ? `drop-shadow(0 0 5px ${stroke})`
              : undefined,
        }}
      />

      {label && (highlighted || isRunning) && (
        <EdgeLabelRenderer>
          <span
            className={`simulinkEdgeLabel ${isControl ? 'control' : 'data'} nopan nodrag`}
            style={{ transform: `translate(-50%, -50%) translate(${labelX}px, ${labelY}px)` }}
          >
            {String(label)}
          </span>
        </EdgeLabelRenderer>
      )}
    </>
  );
}
