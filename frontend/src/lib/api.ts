import type { ProviderInfo, WorkflowDefinition, WorkflowValidation, ArtifactFileInfo, CredentialSummary, KnowledgeFileInfo, ScriptExecutionResult, ScriptFileInfo, WorkflowPackageInfo } from '@/types/workflow';

const API_BASE = process.env.NEXT_PUBLIC_API_BASE_URL ?? 'http://localhost:8000';

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: {
      'Content-Type': 'application/json',
      ...(init?.headers ?? {}),
    },
  });
  if (!res.ok) {
    const body = await res.text();
    throw new Error(`${res.status} ${res.statusText}: ${body}`);
  }
  return res.json() as Promise<T>;
}

export function fetchWorkflowTemplate(templateId = 'hello_agent_pipeline'): Promise<WorkflowDefinition> {
  return request<WorkflowDefinition>(`/api/workflows/templates/${templateId}`);
}

export function validateWorkflow(workflow: WorkflowDefinition): Promise<WorkflowValidation> {
  return request<WorkflowValidation>('/api/workflows/validate', {
    method: 'POST',
    body: JSON.stringify(workflow),
  });
}

export function saveWorkflow(workflow: WorkflowDefinition): Promise<{ workflow_id: string; saved_path: string; validation: WorkflowValidation }> {
  return request('/api/workflows/save', {
    method: 'POST',
    body: JSON.stringify(workflow),
  });
}

export type RuntimeStreamEventKind =
  | 'run_started'
  | 'node_running'
  | 'node_completed'
  | 'node_skipped'
  | 'node_blocked'
  | 'node_waiting'
  | 'edge_active'
  | 'agent_usage'
  | 'log'
  | 'run_completed'
  | 'run_failed';

export type RuntimeStreamEvent = {
  id: string;
  ts: string;
  kind: RuntimeStreamEventKind;
  node_id?: string | null;
  edge_id?: string | null;
  edge_type?: 'data' | 'control' | null;
  status?: string | null;
  level: 'system' | 'info' | 'success' | 'warning' | 'error';
  source: string;
  message: string;
  payload?: Record<string, unknown> | null;
};

export type WorkflowRunPayload = {
  workflow: WorkflowDefinition;
  runtime_inputs?: Record<string, unknown>;
  human_decisions?: Record<string, string>;
  auto_approve_paper?: boolean;
  step_delay_ms?: number;
  /** Opt-in: simulate N closed-candle events to drive the in-position monitor → postmortem → history loop. 0 keeps the token guard. */
  simulate_candles?: number;
  /** Opt-in: after the decision pass, keep streaming live market data every N seconds until Stop. 0 = one-shot. Pure data refresh, no LLM. */
  live_market_seconds?: number;
  /** Per-run override of agent execution: 'api' = real (billed) LLM calls, 'mock' = deterministic mocks. Omit to use server default. */
  agent_mode?: 'mock' | 'api';
};

/** Execute a workflow and stream RuntimeEvents (newline-delimited JSON) to onEvent. */
export async function runWorkflow(
  payload: WorkflowRunPayload,
  onEvent: (event: RuntimeStreamEvent) => void,
  signal?: AbortSignal,
): Promise<void> {
  const res = await fetch(`${API_BASE}/api/workflows/run`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
    signal,
  });
  if (!res.ok || !res.body) {
    const body = await res.text().catch(() => '');
    throw new Error(`${res.status} ${res.statusText}: ${body}`);
  }
  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = '';
  const emit = (line: string) => {
    const trimmed = line.trim();
    if (trimmed) onEvent(JSON.parse(trimmed) as RuntimeStreamEvent);
  };
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    let newline: number;
    while ((newline = buffer.indexOf('\n')) >= 0) {
      emit(buffer.slice(0, newline));
      buffer = buffer.slice(newline + 1);
    }
  }
  emit(buffer);
}

export function fetchProviders(): Promise<ProviderInfo[]> {
  return request<ProviderInfo[]>('/api/providers');
}

export type HealthResponse = {
  status: string;
  product?: string;
  demo_mode: boolean;
  agent_mode: 'mock' | 'api';
  api_configured: { openai: boolean; gemini: boolean; anthropic?: boolean; ollama?: boolean };
};

export function fetchHealth(): Promise<HealthResponse> {
  return request<HealthResponse>('/health');
}

export function fetchCredentials(): Promise<CredentialSummary[]> {
  return request<CredentialSummary[]>('/api/credentials');
}

export function saveCredential(payload: { alias: string; provider: string; values: Record<string, string> }): Promise<CredentialSummary> {
  return request<CredentialSummary>('/api/credentials', { method: 'POST', body: JSON.stringify(payload) });
}

export function fetchKnowledgeFiles(collectionId: string): Promise<KnowledgeFileInfo[]> {
  return request<KnowledgeFileInfo[]>(`/api/knowledge/${collectionId}`);
}

export async function uploadKnowledgeFile(collectionId: string, file: File): Promise<KnowledgeFileInfo> {
  const bytes = new Uint8Array(await file.arrayBuffer());
  let binary = '';
  bytes.forEach((value) => { binary += String.fromCharCode(value); });
  return request<KnowledgeFileInfo>('/api/knowledge/upload', {
    method: 'POST',
    body: JSON.stringify({ collection_id: collectionId, filename: file.name, content_base64: btoa(binary) }),
  });
}

export function fetchScriptFiles(collectionId: string): Promise<ScriptFileInfo[]> {
  return request<ScriptFileInfo[]>(`/api/scripts/${collectionId}`);
}

export async function uploadScriptFile(collectionId: string, file: File): Promise<ScriptFileInfo> {
  const bytes = new Uint8Array(await file.arrayBuffer());
  let binary = '';
  bytes.forEach((value) => { binary += String.fromCharCode(value); });
  return request<ScriptFileInfo>('/api/scripts/upload', {
    method: 'POST',
    body: JSON.stringify({ collection_id: collectionId, filename: file.name, content_base64: btoa(binary) }),
  });
}

export function executeLocalScript(payload: { collection_id: string; filename: string; payload: Record<string, unknown>; trusted_local_execution: boolean }): Promise<ScriptExecutionResult> {
  return request<ScriptExecutionResult>('/api/scripts/execute', { method: 'POST', body: JSON.stringify(payload) });
}

export function fetchPackages(): Promise<WorkflowPackageInfo[]> {
  return request<WorkflowPackageInfo[]>('/api/packages');
}

export function fetchInputArtifacts(collectionId: string): Promise<ArtifactFileInfo[]> {
  return request<ArtifactFileInfo[]>(`/api/artifacts/${collectionId}`);
}

export async function uploadInputArtifact(collectionId: string, file: File): Promise<ArtifactFileInfo> {
  const bytes = new Uint8Array(await file.arrayBuffer());
  let binary = '';
  bytes.forEach((value) => { binary += String.fromCharCode(value); });
  const suffix = file.name.toLowerCase().split('.').pop() ?? '';
  const artifactType = suffix === 'md' ? 'markdown' : ['text', 'json', 'pdf', 'docx', 'csv'].includes(suffix) ? suffix : suffix === 'txt' ? 'text' : 'binary';
  return request<ArtifactFileInfo>('/api/artifacts/upload', {
    method: 'POST',
    body: JSON.stringify({ collection_id: collectionId, filename: file.name, artifact_type: artifactType, content_base64: btoa(binary) }),
  });
}

export function fetchPackageBlocks(): Promise<Record<string, unknown>[]> {
  return request<Record<string, unknown>[]>('/api/blocks');
}

export function fetchAvailablePackages(): Promise<WorkflowPackageInfo[]> {
  return request<WorkflowPackageInfo[]>('/api/packages/available');
}

export function installPackage(packageId: string): Promise<{ package_id: string; status: string }> {
  return request('/api/packages/' + packageId + '/install', { method: 'POST' });
}

export function uninstallPackage(packageId: string): Promise<{ package_id: string; status: string }> {
  return request('/api/packages/' + packageId, { method: 'DELETE' });
}
