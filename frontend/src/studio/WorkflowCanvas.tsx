'use client';

import { type ChangeEvent, type DragEvent, type MouseEvent, type PointerEvent as ReactPointerEvent, useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  addEdge,
  applyEdgeChanges,
  applyNodeChanges,
  Background,
  Controls,
  MarkerType,
  MiniMap,
  ReactFlow,
  SelectionMode,
  type Connection,
  type Edge,
  type EdgeChange,
  type Node,
  type NodeChange,
  type ReactFlowInstance,
} from '@xyflow/react';
import type { ProviderInfo, RuntimeExecutionStatus, RuntimeLogEvent, RuntimeLogLevel, RuntimeMode, WorkflowDefinition, WorkflowEdge, WorkflowEdgeRouting, WorkflowNode, WorkflowValidation } from '@/types/workflow';
import { fetchProviders, fetchWorkflowTemplate, saveWorkflow, validateWorkflow } from '@/lib/api';
import { useAllBlocks } from './useAllBlocks';
import BlockPalette, { BLOCK_DRAG_MIME } from './BlockPalette';
import NodeConfigPanel from './NodeConfigPanel';
import BlockOutputPanel, { type BlockRuntimeOutput } from './BlockOutputPanel';
import SimulinkEdge from './SimulinkEdge';
import WorkflowNodeCard, { type PortActivation } from './WorkflowNodeCard';
import WorkflowValidationPanel from './WorkflowValidationPanel';
import RuntimeConsole from './RuntimeConsole';

type CanvasNodeData = {
  workflowNode: WorkflowNode;
  signalHighlighted?: boolean;
  onResizeNode?: (nodeId: string, width: number, height: number) => void;
  onPortClick?: (activation: PortActivation) => void;
  pendingHandleId?: string | null;
  runtimeStatus?: RuntimeExecutionStatus;
  onManualSwitchToggle?: (nodeId: string) => void;
} & Record<string, unknown>;
type CanvasNode = Node<CanvasNodeData, 'blockNode'>;
type CanvasEdgeData = {
  workflowEdge?: WorkflowEdge;
  edgeType: 'data' | 'control';
  branchCount?: number;
  netId?: string;
  netHighlighted?: boolean;
  busY?: number;
  branchX?: number;
  escapeX?: number;
  feedback?: boolean;
  feedbackLaneY?: number;
  isPrimaryNetEdge?: boolean;
  runtimeStatus?: RuntimeExecutionStatus;
  onNetSelect?: (edgeId: string) => void;
  onRoutingEditStart?: () => void;
  onRoutingChange?: (edgeId: string, routing: Partial<WorkflowEdgeRouting>, scope: 'edge' | 'net') => void;
} & Record<string, unknown>;
type CanvasEdge = Edge<CanvasEdgeData>;
type GraphSnapshot = { nodes: CanvasNode[]; edges: CanvasEdge[] };
type PendingWire = { sourceNodeId: string; sourceHandle: string; dataType: string; edgeType: 'data' | 'control'; start: { x: number; y: number } };
type PreviewPoint = { x: number; y: number };

const nodeTypes = { blockNode: WorkflowNodeCard };
const edgeTypes = { simulink: SimulinkEdge };
const STORAGE_KEY = 'decisioncanvas.workflow.draft';
const MAX_UNDO_STEPS = 10;
const GRID_SIZE = 20;
const DEFAULT_SIZE = { width: 290, height: 130 };
function cloneValue<T>(value: T): T {
  return JSON.parse(JSON.stringify(value)) as T;
}

function canvasNode(node: WorkflowNode): CanvasNode {
  const size = node.size ?? DEFAULT_SIZE;
  return {
    id: node.id,
    type: 'blockNode',
    position: node.position,
    style: { width: size.width, height: size.height },
    data: { workflowNode: { ...node, size } },
  };
}

function toCanvasNodes(workflow: WorkflowDefinition): CanvasNode[] {
  return workflow.nodes.map(canvasNode);
}

function marker(edgeType: 'data' | 'control') {
  return { type: MarkerType.ArrowClosed, color: edgeType === 'control' ? '#f5b84b' : '#71a7ff' };
}

function portType(workflow: WorkflowDefinition, nodeId: string, portId: string, output: boolean): string {
  const node = workflow.nodes.find((candidate) => candidate.id === nodeId);
  const port = (output ? node?.outputs : node?.inputs)?.find((candidate) => candidate.id === portId);
  return port?.data_type ?? 'Any';
}

function toCanvasEdges(workflow: WorkflowDefinition): CanvasEdge[] {
  return workflow.edges.map((edge) => ({
    id: edge.id,
    type: 'simulink',
    source: edge.source,
    target: edge.target,
    sourceHandle: `out:${edge.source_port}:${portType(workflow, edge.source, edge.source_port, true)}`,
    targetHandle: `in:${edge.target_port}:${portType(workflow, edge.target, edge.target_port, false)}`,
    label: edge.edge_type === 'control' ? undefined : edge.label ?? undefined,
    data: { workflowEdge: edge, edgeType: edge.edge_type },
    markerEnd: marker(edge.edge_type),
  }));
}

function signalNetId(edge: Pick<CanvasEdge, 'source' | 'sourceHandle'>): string {
  return `${edge.source}::${edge.sourceHandle ?? 'default'}`;
}

function nodeBounds(node: CanvasNode | undefined) {
  if (!node) return { left: 0, right: 0, top: 0, bottom: 0 };
  const size = node.data.workflowNode.size ?? DEFAULT_SIZE;
  return {
    left: node.position.x,
    right: node.position.x + size.width,
    top: node.position.y,
    bottom: node.position.y + size.height,
  };
}

function withRoutingMetadata(edges: CanvasEdge[], nodes: CanvasNode[], activeNetId: string | null): CanvasEdge[] {
  const nodeMap = new Map(nodes.map((node) => [node.id, node]));
  const groups = new Map<string, CanvasEdge[]>();
  edges.forEach((edge) => {
    const key = signalNetId(edge);
    groups.set(key, [...(groups.get(key) ?? []), edge]);
  });
  let feedbackIndex = 0;
  const metadata = new Map<string, Partial<CanvasEdgeData>>();
  const validCoordinate = (value: number | undefined) =>
    typeof value === 'number' && Number.isFinite(value) ? value : undefined;

  groups.forEach((netEdges, key) => {
    const source = nodeBounds(nodeMap.get(netEdges[0].source));
    const targets = netEdges.map((edge) => nodeBounds(nodeMap.get(edge.target)));
    const fanout = netEdges.length > 1;
    const nearestTargetX = Math.min(...targets.map((target) => target.left));
    const forward = targets.every((target) => target.left > source.right + 20);
    const autoTrunkX = forward
      ? Math.min(nearestTargetX - 32, Math.max(source.right + 54, source.right + (nearestTargetX - source.right) * 0.44))
      : source.right + 42;
    const sharedManualX = netEdges
      .map((edge) => validCoordinate(edge.data?.workflowEdge?.routing?.escape_x))
      .find((value): value is number => typeof value === 'number');

    netEdges.forEach((edge, index) => {
      const target = nodeBounds(nodeMap.get(edge.target));
      const feedback = target.left <= source.right + 20;
      const routing = edge.data?.workflowEdge?.routing ?? null;
      const defaultBranchX = Math.max(source.right + 42, source.right + (target.left - source.right) * 0.5);
      const localLoopBaseY = Math.max(source.bottom, target.bottom) + 72;
      const escapeX = feedback
        ? (validCoordinate(routing?.escape_x) ?? source.right + 34)
        : (sharedManualX ?? autoTrunkX);
      const branchX = validCoordinate(routing?.branch_x) ?? defaultBranchX;
      const feedbackLaneY = feedback
        ? (validCoordinate(routing?.feedback_lane_y) ?? localLoopBaseY + feedbackIndex++ * 28)
        : undefined;
      metadata.set(edge.id, {
        branchCount: netEdges.length,
        netId: key,
        netHighlighted: activeNetId === key,
        isPrimaryNetEdge: index === 0,
        branchX,
        escapeX,
        feedback,
        feedbackLaneY,
      });
    });
  });

  return edges.map((edge) => ({
    ...edge,
    type: 'simulink',
    data: { ...(edge.data ?? { edgeType: 'data' }), ...(metadata.get(edge.id) ?? {}) },
  }));
}
function parseHandle(handle: string | null | undefined) {
  if (!handle) return null;
  const [direction, portId, ...rest] = handle.split(':');
  return { direction, portId, dataType: rest.join(':') };
}

function compatible(source: string, target: string) {
  return source === target || source === 'Any' || target === 'Any';
}

function fromCanvasState(base: WorkflowDefinition, nodes: CanvasNode[], edges: CanvasEdge[]): WorkflowDefinition {
  const workflowNodes: WorkflowNode[] = nodes.map((node) => ({ ...node.data.workflowNode, position: node.position }));
  const workflowEdges: WorkflowEdge[] = edges.flatMap((edge) => {
    const sourceHandle = parseHandle(edge.sourceHandle);
    const targetHandle = parseHandle(edge.targetHandle);
    if (!sourceHandle || !targetHandle) return [];
    const edgeType = sourceHandle.dataType === 'Control' && targetHandle.dataType === 'Control' ? 'control' : 'data';
    return [{ id: edge.id, source: edge.source, source_port: sourceHandle.portId, target: edge.target, target_port: targetHandle.portId, edge_type: edgeType, label: edgeType === 'control' ? 'control' : null, condition: null, routing: edge.data?.workflowEdge?.routing ?? null }];
  });
  return { ...base, nodes: workflowNodes, edges: workflowEdges };
}

function isEditableTarget(target: EventTarget | null) {
  const element = target as HTMLElement | null;
  if (!element) return false;
  return element.isContentEditable || ['INPUT', 'TEXTAREA', 'SELECT'].includes(element.tagName);
}

function snap(value: number) {
  return Math.round(value / GRID_SIZE) * GRID_SIZE;
}

function clickWirePreviewPath(start: PreviewPoint, end: PreviewPoint) {
  if (end.x >= start.x + 32) {
    const trunkX = start.x + Math.max(52, (end.x - start.x) * 0.48);
    return `M ${start.x} ${start.y} H ${trunkX} V ${end.y} H ${end.x}`;
  }
  const escapeX = start.x + 58;
  const returnY = Math.max(start.y, end.y) + 56;
  return `M ${start.x} ${start.y} H ${escapeX} V ${returnY} H ${end.x - 32} V ${end.y} H ${end.x}`;
}

function wait(milliseconds: number) {
  return new Promise<void>((resolve) => window.setTimeout(resolve, milliseconds));
}

function runtimeMarker(edgeType: 'data' | 'control', status: RuntimeExecutionStatus) {
  const color = status === 'running' || status === 'live'
    ? '#ffffff'
    : status === 'completed'
      ? '#3bd18f'
      : status === 'blocked' || status === 'failed'
        ? '#ff5570'
        : edgeType === 'control' ? '#f5b84b' : '#71a7ff';
  return { type: MarkerType.ArrowClosed, color };
}

function computeOrganizedNodes(nodes: CanvasNode[], edges: CanvasEdge[]): CanvasNode[] {
  const graph = new Map<string, string[]>();
  const indegree = new Map(nodes.map((node) => [node.id, 0]));
  edges.forEach((edge) => {
    if (!graph.has(edge.source)) graph.set(edge.source, []);
    graph.get(edge.source)?.push(edge.target);
    indegree.set(edge.target, (indegree.get(edge.target) ?? 0) + 1);
  });
  const queue = nodes.filter((node) => (indegree.get(node.id) ?? 0) === 0).map((node) => node.id);
  const rank = new Map(nodes.map((node) => [node.id, 0]));
  const visited = new Set<string>();
  while (queue.length) {
    const current = queue.shift() as string;
    visited.add(current);
    (graph.get(current) ?? []).forEach((target) => {
      rank.set(target, Math.max(rank.get(target) ?? 0, (rank.get(current) ?? 0) + 1));
      indegree.set(target, (indegree.get(target) ?? 1) - 1);
      if ((indegree.get(target) ?? 0) === 0) queue.push(target);
    });
  }
  nodes.filter((node) => !visited.has(node.id)).forEach((node, index) => rank.set(node.id, Math.max(rank.get(node.id) ?? 0, index + 1)));

  const slots = new Map<string, number>();
  return nodes.map((node) => {
    const category = node.data.workflowNode.category;
    const level = rank.get(node.id) ?? 0;
    let lane = 'core';
    let baseY = 320;
    if (category === 'resource' || category === 'memory') { lane = 'resource'; baseY = 40; }
    if (category === 'data' || category === 'transform' || category === 'visualization') { lane = 'data'; baseY = 700; }
    if (category === 'storage' && node.id.toLowerCase().includes('reject')) { lane = 'reject'; baseY = 540; }
    const slotKey = `${level}:${lane}`;
    const collision = slots.get(slotKey) ?? 0;
    slots.set(slotKey, collision + 1);
    const y = baseY + collision * 200;
    const x = 50 + level * 370;
    return { ...node, position: { x: snap(x), y: snap(y) }, data: { ...node.data, workflowNode: { ...node.data.workflowNode, position: { x: snap(x), y: snap(y) } } } };
  });
}

export default function WorkflowCanvas() {
  const [workflow, setWorkflow] = useState<WorkflowDefinition | null>(null);
  const [nodes, setNodes] = useState<CanvasNode[]>([]);
  const [edges, setEdges] = useState<CanvasEdge[]>([]);
  const [providers, setProviders] = useState<ProviderInfo[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [validation, setValidation] = useState<WorkflowValidation | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string>('Loading template...');
  const [activeNetId, setActiveNetId] = useState<string | null>(null);
  const [runtimeMode, setRuntimeMode] = useState<RuntimeMode>('idle');
  const [runtimeEvents, setRuntimeEvents] = useState<RuntimeLogEvent[]>([]);
  const [nodeRuntime, setNodeRuntime] = useState<Record<string, RuntimeExecutionStatus>>({});
  const [edgeRuntime, setEdgeRuntime] = useState<Record<string, RuntimeExecutionStatus>>({});
  const [paletteWidth, setPaletteWidth] = useState(260);
  const [consoleHeight, setConsoleHeight] = useState(188);
  const [inspectorTab, setInspectorTab] = useState<'configuration' | 'output' | 'validation'>('configuration');
  const [inspectorOpen, setInspectorOpen] = useState(false);
  const [blockOutputs, setBlockOutputs] = useState<Record<string, BlockRuntimeOutput>>({});
  const [pendingWire, setPendingWire] = useState<PendingWire | null>(null);
  const [previewPoint, setPreviewPoint] = useState<PreviewPoint | null>(null);
  const allBlocks = useAllBlocks();

  const recordBlockOutput = useCallback((nodeId: string, status: RuntimeExecutionStatus, summary: string, payload: unknown) => {
    setBlockOutputs((current) => ({
      ...current,
      [nodeId]: { nodeId, status, summary, payload, capturedAt: new Date().toISOString() },
    }));
  }, []);

  const nodesRef = useRef<CanvasNode[]>([]);
  const edgesRef = useRef<CanvasEdge[]>([]);
  const historyRef = useRef<GraphSnapshot[]>([]);
  const clipboardRef = useRef<GraphSnapshot | null>(null);
  const flowInstanceRef = useRef<ReactFlowInstance<CanvasNode, CanvasEdge> | null>(null);
  const canvasSurfaceRef = useRef<HTMLDivElement | null>(null);
  const runtimeTokenRef = useRef(0);
  const suppressNextPaneClickRef = useRef(false);
  const loadFileRef = useRef<HTMLInputElement | null>(null);

  useEffect(() => { nodesRef.current = nodes; }, [nodes]);
  useEffect(() => { edgesRef.current = edges; }, [edges]);
  useEffect(() => {
    if (!inspectorOpen) return;
    const closeOnEscape = (event: KeyboardEvent) => {
      if (event.key === 'Escape') setInspectorOpen(false);
    };
    window.addEventListener('keydown', closeOnEscape);
    return () => window.removeEventListener('keydown', closeOnEscape);
  }, [inspectorOpen]);

  useEffect(() => {
    if (!pendingWire) return;
    const cancelPendingWire = (event: KeyboardEvent) => {
      if (event.key !== 'Escape') return;
      setPendingWire(null);
      setPreviewPoint(null);
      setNotice('Wire connection cancelled.');
    };
    window.addEventListener('keydown', cancelPendingWire);
    return () => window.removeEventListener('keydown', cancelPendingWire);
  }, [pendingWire]);

  const replaceGraph = useCallback((nextNodes: CanvasNode[], nextEdges: CanvasEdge[], recordHistory = true) => {
    if (recordHistory) {
      historyRef.current.push({ nodes: cloneValue(nodesRef.current), edges: cloneValue(edgesRef.current) });
      if (historyRef.current.length > MAX_UNDO_STEPS) historyRef.current.shift();
    }
    nodesRef.current = nextNodes;
    edgesRef.current = nextEdges;
    setNodes(nextNodes);
    setEdges(nextEdges);
  }, []);

  const resizeNode = useCallback((nodeId: string, width: number, height: number) => {
    const nextNodes = nodesRef.current.map((node) => {
      if (node.id !== nodeId) return node;
      const size = { width: snap(width), height: snap(height) };
      return { ...node, style: size, data: { ...node.data, workflowNode: { ...node.data.workflowNode, size } } };
    });
    replaceGraph(nextNodes, edgesRef.current);
  }, [replaceGraph]);

  const beginRoutingEdit = useCallback(() => {
    historyRef.current.push({ nodes: cloneValue(nodesRef.current), edges: cloneValue(edgesRef.current) });
    if (historyRef.current.length > MAX_UNDO_STEPS) historyRef.current.shift();
  }, []);

  const updateEdgeRouting = useCallback((edgeId: string, routingPatch: Partial<WorkflowEdgeRouting>, scope: 'edge' | 'net') => {
    setEdges((current) => {
      const anchorEdge = current.find((edge) => edge.id === edgeId);
      if (!anchorEdge) return current;
      const anchorNet = signalNetId(anchorEdge);
      const next = current.map((edge) => {
        const selectedForUpdate = scope === 'net' ? signalNetId(edge) === anchorNet : edge.id === edgeId;
        if (!selectedForUpdate) return edge;
        const source = parseHandle(edge.sourceHandle);
        const target = parseHandle(edge.targetHandle);
        const edgeType = edge.data?.edgeType ?? ((source?.dataType === 'Control' && target?.dataType === 'Control') ? 'control' : 'data');
        const previousWorkflowEdge: WorkflowEdge = edge.data?.workflowEdge ?? {
          id: edge.id,
          source: edge.source,
          source_port: source?.portId ?? 'out',
          target: edge.target,
          target_port: target?.portId ?? 'in',
          edge_type: edgeType,
          label: edgeType === 'control' ? 'control' : null,
          condition: null,
          routing: null,
        };
        const nextRouting: WorkflowEdgeRouting = { ...(previousWorkflowEdge.routing ?? {}), ...routingPatch, mode: 'manual' };
        return { ...edge, data: { ...(edge.data ?? { edgeType }), edgeType, workflowEdge: { ...previousWorkflowEdge, routing: nextRouting } } };
      });
      edgesRef.current = next;
      return next;
    });
  }, []);

  const selectSignalNet = useCallback((edgeId: string) => {
    const edge = edgesRef.current.find((candidate) => candidate.id === edgeId);
    if (!edge) return;
    const netId = signalNetId(edge);
    setActiveNetId(netId);
    setSelectedId(null);
    const count = edgesRef.current.filter((candidate) => signalNetId(candidate) === netId).length;
    setNotice(`Signal net selected: ${count} branch wire(s). Drag the wire segment itself to route it; Delete removes only the selected branch.`);
  }, []);

  const displayEdges = useMemo(() => withRoutingMetadata(edges, nodes, activeNetId).map((edge) => {
    const status = edgeRuntime[edge.id] ?? 'idle';
    const edgeType = edge.data?.edgeType ?? 'data';
    return {
      ...edge,
      markerEnd: runtimeMarker(edgeType, status),
      data: {
        ...(edge.data ?? { edgeType }),
        runtimeStatus: status,
        onNetSelect: selectSignalNet,
        onRoutingEditStart: beginRoutingEdit,
        onRoutingChange: updateEdgeRouting,
      },
    };
  }), [edges, nodes, activeNetId, edgeRuntime, beginRoutingEdit, updateEdgeRouting, selectSignalNet]);
  const highlightedNodeIds = useMemo(() => {
    const ids = new Set<string>();
    if (!activeNetId) return ids;
    edges.forEach((edge) => { if (signalNetId(edge) === activeNetId) { ids.add(edge.source); ids.add(edge.target); } });
    return ids;
  }, [activeNetId, edges]);
  const selectedNode = useMemo(() => nodes.find((node) => node.id === selectedId)?.data.workflowNode ?? null, [nodes, selectedId]);
  const selectedOutput = selectedId ? blockOutputs[selectedId] ?? null : null;

  const loadTemplate = useCallback(async (templateId?: string) => {
    setError(null);
    try {
      const [template, providerList] = await Promise.all([fetchWorkflowTemplate(templateId), fetchProviders()]);
      setWorkflow(template);
      replaceGraph(toCanvasNodes(template), toCanvasEdges(template), false);
      historyRef.current = [];
      setProviders(providerList);
      setSelectedId(null);
      setInspectorOpen(false);
      setActiveNetId(null);
      setValidation(null);
      setBlockOutputs({});
      setPendingWire(null);
      setPreviewPoint(null);
      setNotice('Template loaded. Drag blocks to add to the canvas; connect typed ports to build a workflow.');
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
      setNotice('Backend template could not be loaded.');
    }
  }, [replaceGraph]);

  useEffect(() => { loadTemplate(); }, [loadTemplate]);

  const onNodesChange = useCallback((changes: NodeChange<CanvasNode>[]) => {
    setNodes((current) => {
      const next = applyNodeChanges(changes, current);
      nodesRef.current = next;
      return next;
    });
  }, []);

  const onEdgesChange = useCallback((changes: EdgeChange<CanvasEdge>[]) => {
    if (changes.some((change) => change.type === 'remove')) {
      historyRef.current.push({ nodes: cloneValue(nodesRef.current), edges: cloneValue(edgesRef.current) });
      if (historyRef.current.length > MAX_UNDO_STEPS) historyRef.current.shift();
    }
    setEdges((current) => {
      const next = applyEdgeChanges(changes, current);
      edgesRef.current = next;
      return next;
    });
  }, []);

  const onConnect = useCallback((connection: Connection) => {
    const source = parseHandle(connection.sourceHandle);
    const target = parseHandle(connection.targetHandle);
    if (!source || !target) return;
    const control = source.dataType === 'Control' || target.dataType === 'Control';
    if (control && !(source.dataType === 'Control' && target.dataType === 'Control')) { setError('Control ports can connect only to other Control ports.'); return; }
    if (!control && !compatible(source.dataType, target.dataType)) { setError(`Incompatible data ports: ${source.dataType} → ${target.dataType}`); return; }
    const edgeType: 'data' | 'control' = control ? 'control' : 'data';
    const id = `edge_${Date.now()}`;
    const workflowEdge: WorkflowEdge = {
      id,
      source: String(connection.source),
      source_port: source.portId,
      target: String(connection.target),
      target_port: target.portId,
      edge_type: edgeType,
      label: edgeType === 'control' ? 'control' : null,
      condition: null,
      routing: null,
    };
    const nextEdge: CanvasEdge = { ...connection, id, type: 'simulink', label: undefined, data: { edgeType, workflowEdge }, markerEnd: marker(edgeType) };
    replaceGraph(nodesRef.current, addEdge(nextEdge, edgesRef.current) as CanvasEdge[]);
    setNotice('Wire connected. Click the wire to highlight its signal net; drag the blue routing grip to organize bends.');
    setError(null);
  }, [replaceGraph]);

  const handlePortClick = useCallback((activation: PortActivation) => {
    const surface = canvasSurfaceRef.current;
    if (!surface) return;
    suppressNextPaneClickRef.current = true;
    window.setTimeout(() => { suppressNextPaneClickRef.current = false; }, 240);
    const bounds = surface.getBoundingClientRect();
    const point = { x: activation.clientX - bounds.left, y: activation.clientY - bounds.top };

    if (activation.direction === 'out') {
      const edgeType: 'data' | 'control' = activation.port.data_type === 'Control' ? 'control' : 'data';
      setPendingWire({ sourceNodeId: activation.nodeId, sourceHandle: activation.handleId, dataType: activation.port.data_type, edgeType, start: point });
      setPreviewPoint(point);
      setError(null);
      setNotice('Wire mode active: move the live wire preview to a compatible input port and click once. Press Escape to cancel.');
      return;
    }

    if (!pendingWire) return;
    const targetIsControl = activation.port.data_type === 'Control';
    const sourceIsControl = pendingWire.dataType === 'Control';
    if (sourceIsControl !== targetIsControl || (!sourceIsControl && !compatible(pendingWire.dataType, activation.port.data_type))) {
      setError(`Incompatible port connection: ${pendingWire.dataType} → ${activation.port.data_type}`);
      return;
    }
    onConnect({ source: pendingWire.sourceNodeId, sourceHandle: pendingWire.sourceHandle, target: activation.nodeId, targetHandle: activation.handleId });
    setPendingWire(null);
    setPreviewPoint(null);
  }, [onConnect, pendingWire]);

  const toggleManualRouteSwitch = useCallback((nodeId: string) => {
    const selected = nodesRef.current.find((node) => node.id === nodeId)?.data.workflowNode;
    if (!selected || selected.type !== 'manual_route_switch') return;
    const currentRoute = String(selected.config.selected_route ?? 'results_only');
    const nextRoute = currentRoute === 'live_execute' ? 'results_only' : 'live_execute';
    const updated = { ...selected, config: { ...selected.config, selected_route: nextRoute } };
    const nextNodes = nodesRef.current.map((node) => node.id === nodeId
      ? { ...node, data: { ...node.data, workflowNode: updated } }
      : node);
    replaceGraph(nextNodes, edgesRef.current);
    setBlockOutputs((current) => ({
      ...current,
      [nodeId]: {
        nodeId,
        status: 'completed',
        capturedAt: new Date().toISOString(),
        summary: nextRoute === 'live_execute' ? 'Live execution route selected; safety gates remain mandatory.' : 'Result / paper-only route selected.',
        payload: { selected_route: nextRoute, live_execution_authorized: false, note: 'Route selection alone never authorizes a live order.' },
      },
    }));
    setNotice(nextRoute === 'live_execute'
      ? 'LIVE TRADE route selected. This switch never bypasses Final Authority, Safety Gate, Human Approval, or ALLOW_LIVE_ORDERS.'
      : 'RESULT / PAPER route selected. No live exchange action is routed by this switch.');
  }, [replaceGraph]);

  const displayNodes = useMemo(() => nodes.map((node) => ({ ...node, data: { ...node.data, signalHighlighted: highlightedNodeIds.has(node.id), onResizeNode: resizeNode, onPortClick: handlePortClick, onManualSwitchToggle: toggleManualRouteSwitch, pendingHandleId: pendingWire?.sourceNodeId === node.id ? pendingWire.sourceHandle : null, runtimeStatus: nodeRuntime[node.id] ?? 'idle' } })), [nodes, highlightedNodeIds, resizeNode, handlePortClick, toggleManualRouteSwitch, pendingWire, nodeRuntime]);

  function currentWorkflow(): WorkflowDefinition | null {
    return workflow ? fromCanvasState(workflow, nodesRef.current, edgesRef.current) : null;
  }

  const addBlockAt = useCallback((type: string, position: { x: number; y: number }) => {
    const block = allBlocks.find((candidate) => candidate.type === type);
    if (!block || !workflow) return;
    const id = `${type}_${Date.now()}`;
    const built = block.build(id, { x: snap(position.x), y: snap(position.y) });
    const deselected = nodesRef.current.map((node) => ({ ...node, selected: false }));
    const nextNode = canvasNode(built);
    nextNode.selected = true;
    replaceGraph([...deselected, nextNode], edgesRef.current);
    setSelectedId(id);
    setInspectorTab('configuration');
    setInspectorOpen(true);
    setNotice(`Added ${built.label}. Connect typed ports to include it in the workflow.`);
  }, [allBlocks, replaceGraph, workflow]);

  function updateNode(next: WorkflowNode) {
    const nextNodes = nodesRef.current.map((node) => node.id === next.id ? { ...node, style: next.size ?? node.style, data: { ...node.data, workflowNode: next } } : node);
    replaceGraph(nextNodes, edgesRef.current);
  }

  function deleteNode(id: string) {
    replaceGraph(nodesRef.current.filter((node) => node.id !== id), edgesRef.current.filter((edge) => edge.source !== id && edge.target !== id));
    setActiveNetId(null); setSelectedId(null); setInspectorOpen(false);
  }

  const deleteSelected = useCallback(() => {
    const selectedNodeIds = new Set(nodesRef.current.filter((node) => node.selected).map((node) => node.id));
    const selectedEdgeIds = new Set(edgesRef.current.filter((edge) => edge.selected).map((edge) => edge.id));
    if (selectedNodeIds.size === 0 && selectedEdgeIds.size === 0) return false;
    replaceGraph(
      nodesRef.current.filter((node) => !selectedNodeIds.has(node.id)),
      edgesRef.current.filter((edge) => !selectedEdgeIds.has(edge.id) && !selectedNodeIds.has(edge.source) && !selectedNodeIds.has(edge.target)),
    );
    setActiveNetId(null); setSelectedId(null); setInspectorOpen(false);
    setNotice(`Deleted ${selectedNodeIds.size} block(s) and ${selectedEdgeIds.size} selected wire(s).`);
    return true;
  }, [replaceGraph]);

  const copySelected = useCallback(() => {
    const selectedNodes = nodesRef.current.filter((node) => node.selected);
    if (selectedNodes.length === 0) return false;
    const ids = new Set(selectedNodes.map((node) => node.id));
    clipboardRef.current = { nodes: cloneValue(selectedNodes), edges: cloneValue(edgesRef.current.filter((edge) => ids.has(edge.source) && ids.has(edge.target))) };
    setNotice(`Copied ${selectedNodes.length} block(s). Press Ctrl+V to paste.`);
    return true;
  }, []);

  const pasteClipboard = useCallback(() => {
    const copied = clipboardRef.current;
    if (!copied || copied.nodes.length === 0) return false;
    const time = Date.now();
    const idMap = new Map<string, string>();
    const pastedNodes = copied.nodes.map((node, index) => {
      const id = `${node.data.workflowNode.type}_copy_${time}_${index}`;
      idMap.set(node.id, id);
      const workflowNode = cloneValue(node.data.workflowNode);
      workflowNode.id = id;
      workflowNode.position = { x: node.position.x + 40, y: node.position.y + 40 };
      return { ...cloneValue(node), id, selected: true, position: workflowNode.position, data: { workflowNode }, style: workflowNode.size ?? node.style } as CanvasNode;
    });
    const pastedEdges = copied.edges.flatMap((edge, index) => {
      const source = idMap.get(edge.source); const target = idMap.get(edge.target);
      return source && target ? [{ ...cloneValue(edge), id: `edge_copy_${time}_${index}`, source, target, selected: false } as CanvasEdge] : [];
    });
    replaceGraph([...nodesRef.current.map((node) => ({ ...node, selected: false })), ...pastedNodes], [...edgesRef.current.map((edge) => ({ ...edge, selected: false })), ...pastedEdges]);
    setSelectedId(pastedNodes.length === 1 ? pastedNodes[0].id : null);
    return true;
  }, [replaceGraph]);

  const undo = useCallback(() => {
    const previous = historyRef.current.pop();
    if (!previous) { setNotice('Undo history is empty.'); return false; }
    replaceGraph(previous.nodes, previous.edges, false);
    const selectedNodes = previous.nodes.filter((node) => node.selected);
    setSelectedId(selectedNodes.length === 1 ? selectedNodes[0].id : null);
    return true;
  }, [replaceGraph]);

  useEffect(() => {
    function handleKeyDown(event: KeyboardEvent) {
      if (isEditableTarget(event.target)) return;
      const modifier = event.ctrlKey || event.metaKey;
      const key = event.key.toLowerCase();
      if ((modifier && (key === 'delete' || key === 'backspace')) || (!modifier && key === 'delete')) { if (deleteSelected()) event.preventDefault(); }
      else if (modifier && key === 'c') { if (copySelected()) event.preventDefault(); }
      else if (modifier && key === 'v') { if (pasteClipboard()) event.preventDefault(); }
      else if (modifier && key === 'z') { if (undo()) event.preventDefault(); }
      else if (!modifier && event.key === ' ') { event.preventDefault(); flowInstanceRef.current?.fitView({ padding: 0.1, duration: 350 }); }
    }
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [copySelected, deleteSelected, pasteClipboard, undo]);

  const appendRuntime = useCallback((level: RuntimeLogLevel, source: string, message: string, payload?: Record<string, unknown> | null) => {
    const event: RuntimeLogEvent = {
      id: `runtime_${Date.now()}_${Math.random().toString(36).slice(2, 7)}`,
      timestamp: new Date().toISOString(),
      level,
      source,
      message,
      payload: payload ?? null,
    };
    setRuntimeEvents((current) => [...current.slice(-299), event]);
  }, []);

  const clearRuntimeVisuals = useCallback(() => {
    setNodeRuntime({});
    setEdgeRuntime({});
  }, []);

  const setNodeState = useCallback((nodeIds: string[], status: RuntimeExecutionStatus) => {
    setNodeRuntime((current) => {
      const next = { ...current };
      nodeIds.forEach((nodeId) => { next[nodeId] = status; });
      return next;
    });
  }, []);

  const setEdgeState = useCallback((edgeIds: string[], status: RuntimeExecutionStatus) => {
    setEdgeRuntime((current) => {
      const next = { ...current };
      edgeIds.forEach((edgeId) => { next[edgeId] = status; });
      return next;
    });
  }, []);

  const pauseRuntime = useCallback(() => {
    runtimeTokenRef.current += 1;
    setRuntimeMode('paused');
    setNodeRuntime((current) => Object.fromEntries(Object.entries(current).map(([id, state]) => [id, state === 'running' || state === 'live' ? 'paused' : state])));
    setEdgeRuntime((current) => Object.fromEntries(Object.entries(current).map(([id, state]) => [id, state === 'running' || state === 'live' ? 'paused' : state])));
    appendRuntime('warning', 'CONTROL', 'Runtime paused.');
  }, [appendRuntime]);

  const stopRuntime = useCallback(() => {
    runtimeTokenRef.current += 1;
    clearRuntimeVisuals();
    setRuntimeMode('stopped');
    appendRuntime('system', 'CONTROL', 'Runtime stopped. Visual execution state cleared.');
  }, [appendRuntime, clearRuntimeVisuals]);


  async function runValidation() {
    const draft = currentWorkflow(); if (!draft) return;
    setInspectorTab('validation');
    setInspectorOpen(true);
    try { setError(null); const result = await validateWorkflow(draft); setValidation(result); setNotice(result.valid ? 'Workflow validation passed.' : 'Workflow validation failed.'); }
    catch (e) { setError(e instanceof Error ? e.message : String(e)); }
  }

  async function persistWorkflow() {
    const draft = currentWorkflow(); if (!draft) return;
    try {
      const saved = await saveWorkflow(draft);
      setValidation(saved.validation);
      if (!saved.validation.valid) { setInspectorTab('validation'); setInspectorOpen(true); }
      setNotice(`Saved as ${saved.saved_path}`);
    }
    catch (e) { setInspectorTab('validation'); setInspectorOpen(true); setError(e instanceof Error ? e.message : String(e)); }
  }

  function saveBrowserDraft() { const draft = currentWorkflow(); if (draft) { localStorage.setItem(STORAGE_KEY, JSON.stringify(draft)); setNotice('Saved an editable draft in this browser.'); } }
  function restoreBrowserDraft() {
    const raw = localStorage.getItem(STORAGE_KEY); if (!raw) { setError('No browser draft found.'); return; }
    const draft = JSON.parse(raw) as WorkflowDefinition; setWorkflow(draft); replaceGraph(toCanvasNodes(draft), toCanvasEdges(draft), false); historyRef.current = []; setSelectedId(null); setInspectorOpen(false); setNotice('Restored browser draft.');
  }
  function loadCanvasFromFile(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0]; if (!file) return;
    const reader = new FileReader();
    reader.onload = (e) => {
      try {
        const draft = JSON.parse(e.target?.result as string) as WorkflowDefinition;
        setWorkflow(draft); replaceGraph(toCanvasNodes(draft), toCanvasEdges(draft), false);
        historyRef.current = []; setSelectedId(null); setInspectorOpen(false); setActiveNetId(null);
        setValidation(null); setBlockOutputs({}); setPendingWire(null); setPreviewPoint(null);
        setNotice(`Canvas loaded: ${draft.manifest?.id ?? file.name}`);
      } catch { setError('Could not parse workflow JSON — make sure the file is a valid exported canvas.'); }
    };
    reader.readAsText(file);
    event.target.value = '';
  }
  function exportPack() {
    const draft = currentWorkflow(); if (!draft) return;
    const blob = new Blob([JSON.stringify(draft, null, 2)], { type: 'application/json' }); const link = document.createElement('a'); link.href = URL.createObjectURL(blob); link.download = `${draft.manifest.id}.workflow.json`; link.click(); URL.revokeObjectURL(link.href);
  }
  function autoArrange() {
    const arranged = computeOrganizedNodes(nodesRef.current, edgesRef.current);
    replaceGraph(arranged, edgesRef.current);
    setNotice('Auto-organized blocks into resource, decision, and data lanes. Backward wires are routed as feedback loops.');
    window.setTimeout(() => flowInstanceRef.current?.fitView({ padding: 0.1, duration: 350 }), 40);
  }

  function autoRouteWires() {
    const rerouted = edgesRef.current.map((edge) => {
      const workflowEdge = edge.data?.workflowEdge;
      return {
        ...edge,
        data: {
          ...(edge.data ?? { edgeType: 'data' }),
          workflowEdge: workflowEdge ? { ...workflowEdge, routing: null } : undefined,
        },
      };
    });
    replaceGraph(nodesRef.current, rerouted);
    setActiveNetId(null);
    setNotice('Reset all manual wire bends to compact automatic orthogonal routes. Select a wire to refine individual segments.');
  }

  const onDragOver = useCallback((event: DragEvent<HTMLDivElement>) => { event.preventDefault(); event.dataTransfer.dropEffect = 'copy'; }, []);
  const onDrop = useCallback((event: DragEvent<HTMLDivElement>) => {
    event.preventDefault(); const type = event.dataTransfer.getData(BLOCK_DRAG_MIME) || event.dataTransfer.getData('text/plain'); if (!type || !flowInstanceRef.current) return;
    addBlockAt(type, flowInstanceRef.current.screenToFlowPosition({ x: event.clientX, y: event.clientY }, { snapToGrid: true }));
  }, [addBlockAt]);

  const startPaletteResize = useCallback((event: ReactPointerEvent<HTMLDivElement>) => {
    event.preventDefault();
    const startX = event.clientX;
    const startWidth = paletteWidth;
    const move = (moveEvent: PointerEvent) => setPaletteWidth(Math.min(470, Math.max(190, startWidth + moveEvent.clientX - startX)));
    const finish = () => { window.removeEventListener('pointermove', move); window.removeEventListener('pointerup', finish); };
    window.addEventListener('pointermove', move); window.addEventListener('pointerup', finish);
  }, [paletteWidth]);

  const startConsoleResize = useCallback((event: ReactPointerEvent<HTMLDivElement>) => {
    event.preventDefault();
    const startY = event.clientY;
    const startHeight = consoleHeight;
    const move = (moveEvent: PointerEvent) => setConsoleHeight(Math.min(430, Math.max(92, startHeight - (moveEvent.clientY - startY))));
    const finish = () => { window.removeEventListener('pointermove', move); window.removeEventListener('pointerup', finish); };
    window.addEventListener('pointermove', move); window.addEventListener('pointerup', finish);
  }, [consoleHeight]);

  const containMiddlePan = useCallback((event: MouseEvent<HTMLDivElement>) => {
    if (event.button === 1) event.preventDefault();
  }, []);

  return (
    <>
    <div className="studioGrid studioGridResizable studioGridCanvasOnly" style={{ gridTemplateColumns: `${paletteWidth}px 8px minmax(620px, 1fr)` }}>
      <div className="studioPalettePane"><BlockPalette /></div>
      <div className="workspaceSplitter vertical" role="separator" aria-label="Resize block library" onPointerDown={startPaletteResize} />
      <section className="canvasColumn">
        <div className="panel workflowToolbar">
          <div><h2>Visual Workflow Canvas</h2><p className="muted">Simulink-style buses, typed ports and explicit feedback-loop routing.</p></div>
          <div className="toolbarActions">
            <div className="controls workflowEditActions">
              <input ref={loadFileRef} type="file" accept=".json" style={{ display: 'none' }} onChange={loadCanvasFromFile} />
              <button className="btn" onClick={() => loadFileRef.current?.click()}>Load Canvas</button>
              <button className="btn" onClick={() => loadTemplate()}>Reload Template</button>
              <button className="btn" onClick={autoArrange}>Auto Organize</button>
              <button className="btn" onClick={autoRouteWires}>Auto Route Wires</button>
              <button className="btn" onClick={saveBrowserDraft}>Save Draft</button>
              <button className="btn" onClick={restoreBrowserDraft}>Restore</button>
              <button className="btn" onClick={exportPack}>Export JSON</button>
              <button className="btn" onClick={runValidation}>Validate</button>
              <button className="btn" onClick={persistWorkflow}>Save Project</button>
            </div>
            <div className="controls workflowRunActions">
              <button className="btn" onClick={pauseRuntime} disabled={runtimeMode === 'idle' || runtimeMode === 'paused'}>Pause</button>
              <button className="btn danger" onClick={stopRuntime}>Stop</button>
            </div>
          </div>
        </div>
        <div className="shortcutStrip"><span>Drag blocks only</span><span>Click port → click destination to wire</span><span>Click/drag wire segment to route</span><span>Swipe to multi-select</span><kbd>Space</kbd><span>Fit View</span><kbd>Ctrl+C</kbd><span>Copy</span><kbd>Ctrl+V</kbd><span>Paste</span><kbd>Ctrl+Del</kbd><span>Delete</span><kbd>Ctrl+Z</kbd><span>Undo · 10 max</span></div>
        <p className="studioNotice">{notice}</p>
        <div
          className={`canvasSurface ${pendingWire ? 'wireModeActive' : ''}`}
          ref={canvasSurfaceRef}
          onPointerMoveCapture={(event) => {
            if (!pendingWire) return;
            const rect = event.currentTarget.getBoundingClientRect();
            setPreviewPoint({ x: event.clientX - rect.left, y: event.clientY - rect.top });
          }}
          onMouseDownCapture={containMiddlePan}
          onAuxClick={containMiddlePan}
        >
          <ReactFlow<CanvasNode, CanvasEdge>
            nodes={displayNodes} edges={displayEdges} nodeTypes={nodeTypes} edgeTypes={edgeTypes} defaultEdgeOptions={{ type: 'simulink' }}
            onInit={(instance) => { flowInstanceRef.current = instance; }} onNodesChange={onNodesChange} onEdgesChange={onEdgesChange} onConnect={onConnect} onDrop={onDrop} onDragOver={onDragOver}
            onNodeClick={(_, node) => { setActiveNetId(null); setSelectedId(node.id); setInspectorTab('configuration'); setInspectorOpen(true); }}
            onEdgeClick={(_, edge) => selectSignalNet(edge.id)}
            onPaneClick={() => {
              if (suppressNextPaneClickRef.current) return;
              setActiveNetId(null);
              if (pendingWire) { setPendingWire(null); setPreviewPoint(null); setNotice('Wire connection cancelled.'); }
            }} onSelectionChange={({ nodes: selectedNodes }) => { setSelectedId(selectedNodes.length === 1 ? selectedNodes[0].id : null); }}
            onNodeDragStart={() => { historyRef.current.push({ nodes: cloneValue(nodesRef.current), edges: cloneValue(edgesRef.current) }); if (historyRef.current.length > MAX_UNDO_STEPS) historyRef.current.shift(); }}
            onSelectionDragStart={() => { historyRef.current.push({ nodes: cloneValue(nodesRef.current), edges: cloneValue(edgesRef.current) }); if (historyRef.current.length > MAX_UNDO_STEPS) historyRef.current.shift(); }}
            fitView fitViewOptions={{ padding: 0.1 }} minZoom={0.16} maxZoom={1.7} snapToGrid snapGrid={[GRID_SIZE, GRID_SIZE]} selectionOnDrag selectionMode={SelectionMode.Partial} panOnDrag={[1]} panOnScroll={false} preventScrolling deleteKeyCode={null} elementsSelectable edgesFocusable elevateEdgesOnSelect
          >
            <Background color="#263244" gap={GRID_SIZE} />
            <MiniMap pannable zoomable nodeColor="#244e8f" maskColor="rgba(5, 7, 12, .75)" />
            <Controls />
          </ReactFlow>
          {pendingWire && previewPoint && (
            <svg className="clickWirePreviewLayer" aria-hidden="true">
              <path className="clickWirePreview" d={clickWirePreviewPath(pendingWire.start, previewPoint)} />
              <circle className="clickWirePreviewDot" cx={pendingWire.start.x} cy={pendingWire.start.y} r={4} />
            </svg>
          )}
        </div>
        <div className="workspaceSplitter horizontal" role="separator" aria-label="Resize runtime console" onPointerDown={startConsoleResize} />
        <div className="runtimeConsoleShell" style={{ height: consoleHeight }}><RuntimeConsole mode={runtimeMode} events={runtimeEvents} onClear={() => setRuntimeEvents([])} /></div>
      </section>
    </div>
    {inspectorOpen && (
      <aside className="inspectorModal inspectorFloating" role="dialog" aria-modal="false" aria-label="Workflow inspector">
        <header className="inspectorModalHeader">
          <div>
            <span className="inspectorModalKicker">FLOATING INSPECTOR · CANVAS REMAINS ACTIVE</span>
            <strong>{inspectorTab === 'configuration' ? (selectedNode?.label ?? 'Block Configuration') : inspectorTab === 'output' ? `${selectedNode?.label ?? 'Block'} · Output` : 'Compiler / Safety Validation'}</strong>
          </div>
          <button type="button" className="inspectorClose" aria-label="Close inspector" onClick={() => setInspectorOpen(false)}>×</button>
        </header>
        <div className="inspectorTabs threeTabs" role="tablist" aria-label="Inspector views">
          <button type="button" role="tab" aria-selected={inspectorTab === 'configuration'} className={`inspectorTab ${inspectorTab === 'configuration' ? 'active' : ''}`} onClick={() => setInspectorTab('configuration')}>Configuration</button>
          <button type="button" role="tab" aria-selected={inspectorTab === 'output'} className={`inspectorTab ${inspectorTab === 'output' ? 'active' : ''}`} onClick={() => setInspectorTab('output')} disabled={!selectedNode}>
            Output
            {selectedOutput && <span className={`inspectorTabStatus ${selectedOutput.status === 'failed' || selectedOutput.status === 'blocked' ? 'danger' : 'success'}`}>{selectedOutput.status.toUpperCase()}</span>}
          </button>
          <button type="button" role="tab" aria-selected={inspectorTab === 'validation'} className={`inspectorTab ${inspectorTab === 'validation' ? 'active' : ''}`} onClick={() => setInspectorTab('validation')}>
            Validation
            {validation && <span className={`inspectorTabStatus ${validation.valid ? 'success' : 'danger'}`}>{validation.valid ? 'VALID' : `${validation.errors.length} ERR`}</span>}
          </button>
        </div>
        <div className="inspectorModalBody" role="tabpanel">
          {inspectorTab === 'configuration' && <NodeConfigPanel node={selectedNode} providers={providers} onUpdate={updateNode} onDelete={deleteNode} />}
          {inspectorTab === 'output' && <BlockOutputPanel node={selectedNode} output={selectedOutput} status={selectedId ? nodeRuntime[selectedId] ?? 'idle' : 'idle'} />}
          {inspectorTab === 'validation' && <WorkflowValidationPanel validation={validation} error={error} />}
        </div>
      </aside>
    )}
    </>
  );
}
