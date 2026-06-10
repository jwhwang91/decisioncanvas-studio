export type PortDirection = 'input' | 'output';
export type EdgeType = 'data' | 'control';

export type WorkflowPort = {
  id: string;
  label: string;
  data_type: string;
  direction: PortDirection;
  required?: boolean;
};

export type WorkflowNode = {
  id: string;
  type: string;
  label: string;
  category: string;
  position: { x: number; y: number };
  size?: { width: number; height: number };
  inputs: WorkflowPort[];
  outputs: WorkflowPort[];
  config: Record<string, unknown>;
};

export type WorkflowEdgeRouting = {
  mode?: 'auto' | 'manual';
  escape_x?: number;
  bus_y?: number;
  branch_x?: number;
  feedback_lane_y?: number;
};

export type WorkflowEdge = {
  id: string;
  source: string;
  source_port: string;
  target: string;
  target_port: string;
  edge_type: EdgeType;
  label?: string | null;
  condition?: Record<string, unknown> | null;
  routing?: WorkflowEdgeRouting | null;
};

export type WorkflowDefinition = {
  manifest: {
    product: string;
    id: string;
    name: string;
    version: string;
    domain: string;
    description: string;
    entrypoint: string;
    execution_mode: 'manual' | 'paper' | 'live';
    template: boolean;
    provider_roles: Record<string, string>;
    safety_notes: string[];
  };
  nodes: WorkflowNode[];
  edges: WorkflowEdge[];
  dashboard: Record<string, unknown>;
  resources: Record<string, unknown>;
};

export type ValidationIssue = {
  severity: 'error' | 'warning' | 'info';
  code: string;
  message: string;
  node_id?: string | null;
  edge_id?: string | null;
};

export type WorkflowValidation = {
  workflow_id: string;
  valid: boolean;
  errors: ValidationIssue[];
  warnings: ValidationIssue[];
  compiled_order: string[];
  validated_at: string;
};

export type ProviderInfo = {
  id: string;
  label: string;
  status: string;
  models: string[];
  capabilities: {
    structured_output: boolean;
    local_runtime: boolean;
    knowledge_retrieval: boolean;
  };
};

export type CredentialSummary = {
  alias: string;
  provider: string;
  configured: boolean;
  configured_fields: string[];
};

export type ScriptFileInfo = {
  collection_id: string;
  filename: string;
  size_bytes: number;
  uploaded_at: string;
};

export type KnowledgeFileInfo = {
  collection_id: string;
  filename: string;
  size_bytes: number;
  uploaded_at: string;
};

export type RuntimeExecutionStatus =
  | 'idle'
  | 'waiting'
  | 'running'
  | 'completed'
  | 'blocked'
  | 'failed'
  | 'paused'
  | 'live';

export type RuntimeMode = 'idle' | 'running' | 'monitoring' | 'paused' | 'stopped' | 'blocked' | 'completed';

export type RuntimeLogLevel = 'system' | 'info' | 'success' | 'warning' | 'error';

export type RuntimeLogEvent = {
  id: string;
  timestamp: string;
  level: RuntimeLogLevel;
  source: string;
  message: string;
  payload?: Record<string, unknown> | null;
};

export type ScriptExecutionResult = {
  status: 'success' | 'blocked' | 'failed';
  output: Record<string, unknown> | null;
  stdout: string;
  stderr: string;
  message: string;
};

export type UsagePricingRow = {
  provider: string;
  model_match: string;
  input_per_million_usd: number | null;
  output_per_million_usd: number | null;
  cached_input_per_million_usd?: number | null;
};

export type ArtifactFileInfo = {
  collection_id: string;
  filename: string;
  artifact_type: 'text' | 'json' | 'pdf' | 'docx' | 'markdown' | 'csv' | 'binary';
  size_bytes: number;
  uploaded_at: string;
};

export type PackageTemplateInfo = {
  id: string;
  name: string;
  description: string;
  domain: string;
};

export type WorkflowPackageInfo = {
  id: string;
  name: string;
  version: string;
  description: string;
  kind: 'core' | 'domain';
  enabled: boolean;
  built_in: boolean;
  block_types: string[];
  templates: PackageTemplateInfo[];
  required_credentials: string[];
  capabilities: string[];
};

export type AvailablePackageInfo = {
  id: string;
  name: string;
  version: string;
  description: string;
  kind: 'core' | 'domain';
  enabled: boolean;
  built_in: boolean;
  block_types: string[];
  templates: PackageTemplateInfo[];
  required_credentials: string[];
  capabilities: string[];
};

export type PackageActionResult = {
  package_id: string;
  status: 'installed' | 'uninstalled';
  path?: string | null;
  message?: string | null;
};
