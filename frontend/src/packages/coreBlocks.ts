import type { BlockTemplate } from './blockTypes';
import { baseSize, port } from './blockTypes';

const packageId = 'core_blocks';
const packageLabel = 'Core Blocks';

export const coreBlocks: BlockTemplate[] = [
  {
    type: 'human_input', category: 'input', label: 'Human Input', packageId, packageLabel,
    tags: ['text', 'json', 'pdf', 'docx', 'markdown', 'csv', 'file', 'manual'],
    description: 'Accept text, JSON or document artifacts and publish a typed payload downstream.',
    build: (id, position) => ({ id, type: 'human_input', category: 'input', label: 'Human Input', position, size: baseSize(320, 148), inputs: [], outputs: [port('artifact', 'Input Artifact', 'RawArtifact', 'output'), port('next', 'Submitted', 'Control', 'output')], config: { package_id: packageId, input_mode: 'text', accepted_types: ['.txt', '.md'], artifact_collection_id: `input_${id}`, output_payload_type: 'RawArtifact', runtime_input_enabled: true, sample_payload: '' } }),
  },
  {
    type: 'document_parser', category: 'transform', label: 'Document Parser', packageId, packageLabel,
    tags: ['pdf', 'docx', 'markdown', 'text', 'extract', 'document'],
    description: 'Extract text from uploaded artifacts before feeding document content to an agent.',
    build: (id, position) => ({ id, type: 'document_parser', category: 'transform', label: 'Document Parser', position, size: baseSize(325, 154), inputs: [port('artifact', 'Raw Artifact', 'RawArtifact', 'input', true), port('run', 'Parse', 'Control', 'input')], outputs: [port('text', 'Document Text', 'DocumentText', 'output'), port('parsed', 'Parsed', 'Control', 'output'), port('failed', 'Failed', 'Control', 'output')], config: { package_id: packageId, parser: 'auto_by_extension', supported_types: ['.txt', '.md', '.pdf', '.docx', '.csv'], extraction_runtime: 'extension_point' } }),
  },
  {
    type: 'schema_validator', category: 'validation', label: 'Schema Validator', packageId, packageLabel,
    tags: ['json', 'parse', 'schema', 'validation'],
    description: 'Parses structured input and enforces its contract before it enters an agent stage.',
    build: (id, position) => ({ id, type: 'schema_validator', category: 'validation', label: 'Schema Validator', position, size: baseSize(310, 160), inputs: [port('payload', 'Structured Payload', 'Any', 'input', true), port('start', 'Validate', 'Control', 'input', true)], outputs: [port('validated', 'Validated Data', 'Any', 'output'), port('valid', 'Valid', 'Control', 'output'), port('invalid', 'Invalid', 'Control', 'output')], config: { package_id: packageId, validation_kind: 'json_schema', schema: '', strict: true } }),
  },
  {
    type: 'python_validator', category: 'validation', label: 'Python Validator', packageId, packageLabel,
    tags: ['python', 'script', 'custom', 'validation'],
    description: 'Upload a deterministic local validation resource; external side effects are not permitted.',
    build: (id, position) => ({ id, type: 'python_validator', category: 'validation', label: 'Python Validator', position, size: baseSize(320, 166), inputs: [port('payload', 'Payload', 'Any', 'input', true), port('start', 'Validate', 'Control', 'input')], outputs: [port('validated', 'Validated Data', 'Any', 'output'), port('valid', 'Valid', 'Control', 'output'), port('invalid', 'Invalid', 'Control', 'output')], config: { package_id: packageId, validation_kind: 'python_script', collection_id: `validator_${id}`, script: '', execution_mode: 'stored_only', external_side_effects: false } }),
  },
  {
    type: 'data_source', category: 'data', label: 'Generic Data Source', packageId, packageLabel,
    tags: ['rest', 'websocket', 'csv', 'database', 'python', 'source'],
    description: 'Configurable read-oriented connector with expandable typed inputs and stream outputs.',
    build: (id, position) => ({ id, type: 'data_source', category: 'data', label: 'Generic Data Source', position, size: baseSize(330, 154), inputs: [port('query', 'Query / Selector', 'Any', 'input'), port('trigger', 'Refresh', 'Control', 'input')], outputs: [port('data', 'Data Snapshot', 'Any', 'output')], config: { package_id: packageId, connector: 'rest_api', connector_name: 'custom_source', credential_ref: '', streams: ['data'], mode: 'read_only' } }),
  },
  {
    type: 'transform', category: 'transform', label: 'Transform / Packet Builder', packageId, packageLabel,
    tags: ['transform', 'packet', 'feature', 'mapper'],
    description: 'Deterministic processing: normalize, calculate, merge inputs, or build agent packets.',
    build: (id, position) => ({ id, type: 'transform', category: 'transform', label: 'Transform / Packet Builder', position, size: baseSize(320, 160), inputs: [port('data', 'Primary Data', 'Any', 'input', true), port('context', 'Context', 'Any', 'input')], outputs: [port('output', 'Packet', 'Any', 'output')], config: { package_id: packageId, processor: 'custom_transform', deterministic: true } }),
  },
  {
    type: 'python_transform', category: 'transform', label: 'Custom Python Block', packageId, packageLabel,
    tags: ['python', 'script', 'custom', 'transform', 'processor'],
    description: 'Run typed process(payload) transformations in trusted local mode without action authority.',
    build: (id, position) => ({ id, type: 'python_transform', category: 'transform', label: 'Custom Python Block', position, size: baseSize(350, 200), inputs: [port('payload', 'Input Payload', 'Any', 'input', true), port('context', 'Optional Context', 'Any', 'input')], outputs: [port('result', 'Processed Output', 'Any', 'output'), port('error', 'Error', 'Control', 'output')], config: { package_id: packageId, processor: 'python_script', collection_id: `transform_${id}`, script: '', trusted_local_execution: false, external_side_effects: false, execution_authority: false, test_payload: '{\n  "value": 1\n}' } }),
  },
  {
    type: 'knowledge_base', category: 'memory', label: 'Knowledge Base', packageId, packageLabel,
    tags: ['knowledge', 'files', 'rag', 'shared'],
    description: 'Upload shared static instructions and reference files and route retrieved context to agents.',
    build: (id, position) => ({ id, type: 'knowledge_base', category: 'memory', label: 'Shared Knowledge Base', position, size: baseSize(315, 120), inputs: [], outputs: [port('context', 'Knowledge Context', 'KnowledgeContext', 'output')], config: { package_id: packageId, collection_id: 'shared_knowledge', retrieval_mode: 'local_library', retrieve_relevant_chunks_only: true } }),
  },
  {
    type: 'agent', category: 'agent', label: 'Agent', packageId, packageLabel,
    tags: ['agent', 'gpt', 'gemini', 'claude', 'llm'],
    description: 'Configure role, provider, credentials, prompt, knowledge and structured response schema.',
    build: (id, position) => ({ id, type: 'agent', category: 'agent', label: 'Agent Block', position, size: baseSize(340, 228), inputs: [port('payload', 'Payload', 'Any', 'input'), port('knowledge', 'Knowledge', 'KnowledgeContext', 'input'), port('memory', 'Memory', 'RuntimeMemoryExtract', 'input'), port('start', 'Run', 'Control', 'input')], outputs: [port('response', 'Response', 'Any', 'output'), port('usage', 'Token Usage', 'AgentUsageEvent', 'output'), port('done', 'Done', 'Control', 'output')], config: { package_id: packageId, role: 'PROPOSAL_AGENT', provider: 'openai', credential_ref: 'OPENAI_DEFAULT', model: 'configured_in_env', prompt: '', schema: '' } }),
  },
  {
    type: 'safety_gate', category: 'validation', label: 'Application Safety Gate', packageId, packageLabel,
    tags: ['gate', 'policy', 'safety', 'execution'],
    description: 'Deterministic safety policies that can block an external action even when an agent passes it.',
    build: (id, position) => ({ id, type: 'safety_gate', category: 'validation', label: 'Application Safety Gate', position, size: baseSize(320, 142), inputs: [port('decision', 'Decision', 'GateDecision', 'input', true), port('start', 'Check', 'Control', 'input', true)], outputs: [port('allowed', 'Allowed', 'Control', 'output'), port('blocked', 'Blocked', 'Control', 'output')], config: { package_id: packageId, policy: '', cannot_be_bypassed_by_agent: true, allow_live_orders: false } }),
  },
  {
    type: 'manual_route_switch', category: 'control', label: 'Manual Route Switch', packageId, packageLabel,
    tags: ['switch', 'manual', 'execution', 'route', 'physical', 'safety'],
    description: 'A physical-style two-position switch that selects one explicit control path without bypassing downstream safety gates.',
    build: (id, position) => ({ id, type: 'manual_route_switch', category: 'control', label: 'Manual Route Switch', position, size: baseSize(285, 190), inputs: [port('arm', 'Approved Control', 'Control', 'input', true)], outputs: [port('results_only', 'Result / Paper Only', 'Control', 'output'), port('live_execute', 'Execute Live', 'Control', 'output')], config: { package_id: packageId, switch_kind: 'manual_two_position', selected_route: 'results_only', safe_default: 'results_only', require_explicit_live_toggle: true, live_route_requires_safety_gate: true, labels: { results_only: 'RESULT / PAPER', live_execute: 'LIVE TRADE' } } }),
  },
  {
    type: 'router', category: 'control', label: 'Conditional Router', packageId, packageLabel,
    tags: ['switch', 'branch', 'decision'],
    description: 'Route data/control execution using explicit conditions.',
    build: (id, position) => ({ id, type: 'router', category: 'control', label: 'Conditional Router', position, size: baseSize(320, 158), inputs: [port('decision', 'Decision', 'Any', 'input'), port('start', 'Route', 'Control', 'input')], outputs: [port('path_a', 'Path A', 'Control', 'output'), port('path_b', 'Path B', 'Control', 'output')], config: { package_id: packageId, routes: {} } }),
  },
  {
    type: 'visualization', category: 'visualization', label: 'Visualization', packageId, packageLabel,
    tags: ['chart', 'widget', 'view'],
    description: 'Select a runtime dashboard widget for incoming payloads or decision events.',
    build: (id, position) => ({ id, type: 'visualization', category: 'visualization', label: 'Visualization Widget', position, size: baseSize(320, 140), inputs: [port('data', 'Data', 'Any', 'input'), port('events', 'Decisions', 'DecisionEvent', 'input')], outputs: [], config: { package_id: packageId, widget: 'timeseries_line' } }),
  },
  {
    type: 'usage_cost_monitor', category: 'visualization', label: 'Agent Token / Cost Monitor', packageId, packageLabel,
    tags: ['token', 'cost', 'billing', 'usage', 'agent'],
    description: 'Collect provider-reported token usage and estimate cost from user-configured pricing rows.',
    build: (id, position) => ({ id, type: 'usage_cost_monitor', category: 'visualization', label: 'Agent Token / Cost Monitor', position, size: baseSize(360, 198), inputs: [port('usage', 'Usage Event', 'AgentUsageEvent', 'input', true)], outputs: [port('summary', 'Usage Summary', 'UsageSummary', 'output')], config: { package_id: packageId, currency: 'USD', pricing_note: 'Enter current provider pricing per 1M tokens. Provider billing is authoritative.', pricing_rows: [{ provider: 'openai', model_match: '*', input_per_million_usd: null, output_per_million_usd: null }, { provider: 'gemini', model_match: '*', input_per_million_usd: null, output_per_million_usd: null }] } }),
  },
  {
    type: 'storage', category: 'storage', label: 'Database / Storage', packageId, packageLabel,
    tags: ['database', 'sqlite', 'jsonl', 'history'],
    description: 'Write audit events, outcome records or package-specific memory artifacts.',
    build: (id, position) => ({ id, type: 'storage', category: 'storage', label: 'Storage', position, size: baseSize(300, 124), inputs: [port('data', 'Record', 'Any', 'input'), port('start', 'Write', 'Control', 'input')], outputs: [], config: { package_id: packageId, storage: 'sqlite' } }),
  },
  {
    type: 'human_approval', category: 'human', label: 'Human Approval', packageId, packageLabel,
    tags: ['approve', 'human', 'confirmation'],
    description: 'Require explicit user confirmation before an external action is released.',
    build: (id, position) => ({ id, type: 'human_approval', category: 'human', label: 'Human Approval', position, size: baseSize(315, 146), inputs: [port('review_payload', 'Review Payload', 'Any', 'input'), port('start', 'Request', 'Control', 'input')], outputs: [port('approved_payload', 'Approved Payload', 'Any', 'output'), port('approved', 'Approved', 'Control', 'output')], config: { package_id: packageId, required: true, no_action_on_import: true, explicit_submit_required: true } }),
  },
  {
    type: 'credential_manager', category: 'resource', label: 'Credential Manager', packageId, packageLabel,
    tags: ['api', 'key', 'credential', 'provider', 'source'],
    description: 'Manage local secret aliases for agent providers or connectors; exports contain references only.',
    build: (id, position) => ({ id, type: 'credential_manager', category: 'resource', label: 'Credential Manager', position, size: baseSize(330, 110), inputs: [], outputs: [], config: { package_id: packageId, local_only: true, stores_secret_references_only_in_workflow: true } }),
  },
];
