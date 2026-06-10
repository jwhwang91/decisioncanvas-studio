'use client';

import { useEffect, useMemo, useState, type ChangeEvent, type DragEvent } from 'react';
import type {
  ArtifactFileInfo,
  CredentialSummary,
  KnowledgeFileInfo,
  ProviderInfo,
  ScriptExecutionResult,
  ScriptFileInfo,
  WorkflowNode,
  WorkflowPort,
} from '@/types/workflow';
import {
  executeLocalScript,
  fetchInputArtifacts,
  fetchCredentials,
  fetchKnowledgeFiles,
  fetchScriptFiles,
  saveCredential,
  uploadKnowledgeFile,
  uploadInputArtifact,
  uploadScriptFile,
} from '@/lib/api';

type Props = {
  node: WorkflowNode | null;
  providers: ProviderInfo[];
  onUpdate: (next: WorkflowNode) => void;
  onDelete: (id: string) => void;
};

const roles = ['PROPOSAL_AGENT', 'RISK_GATE_AGENT', 'REVISION_AGENT', 'FINAL_AUTHORITY_AGENT', 'ACTIVE_MONITOR_AGENT', 'POSTMORTEM_AGENT', 'SHADOW_REVIEW_AGENT'];
const widgets = ['candlestick_chart', 'timeseries_line', 'decision_timeline', 'json_inspector', 'risk_metric_cards', 'table_viewer'];
const builtInFields: Record<string, string[]> = {
  openai: ['api_key'], gemini: ['api_key'], anthropic: ['api_key'], binance: ['api_key', 'secret_key'],
  bybit: ['api_key', 'secret_key'], okx: ['api_key', 'secret_key', 'passphrase'], ollama: ['base_url'], custom: ['api_key'],
};
const providerOptions = ['openai', 'gemini', 'anthropic', 'binance', 'bybit', 'okx', 'ollama', 'custom'];
const PREVIEW_TIMEFRAMES = ['1m', '5m', '15m', '30m', '1h', '4h', '1d'];

function port(id: string, label: string, data_type: string, direction: 'input' | 'output'): WorkflowPort {
  return { id, label, data_type, direction, required: false };
}

function HumanInputEditor({ node, artifacts, busy, onUpdate, onUpload }: { node: WorkflowNode; artifacts: ArtifactFileInfo[]; busy: boolean; onUpdate: (next: WorkflowNode) => void; onUpload: (event: ChangeEvent<HTMLInputElement>) => void }) {
  const raw = String(node.config.sample_payload ?? '');
  const mode = String(node.config.input_mode ?? node.config.input_type ?? 'text');
  const isJson = mode === 'json';
  const isDocument = mode === 'document' || mode === 'multiple_files';
  const isValid = useMemo(() => { if (!isJson || !raw.trim()) return null; try { JSON.parse(raw); return true; } catch { return false; } }, [isJson, raw]);
  const acceptedTypes = ((node.config.accepted_types as string[] | undefined) ?? ['.txt', '.md']).join(',');
  const outputType = String(node.config.output_payload_type ?? node.outputs[0]?.data_type ?? 'RawArtifact');

  function setConfig(key: string, value: unknown) { onUpdate({ ...node, config: { ...node.config, [key]: value } }); }
  function setMode(nextMode: string) {
    const defaults: Record<string, { accepts: string[]; output: string }> = {
      text: { accepts: ['.txt', '.md'], output: 'DocumentText' },
      json: { accepts: ['.json'], output: 'StructuredJson' },
      document: { accepts: ['.pdf', '.docx', '.txt', '.md'], output: 'RawArtifact' },
      multiple_files: { accepts: ['.pdf', '.docx', '.txt', '.md', '.json', '.csv'], output: 'ArtifactBundle' },
      form: { accepts: [], output: 'StructuredJson' },
    };
    const selected = defaults[nextMode] ?? defaults.text;
    const dataType = selected.output;
    onUpdate({ ...node, outputs: node.outputs.map((output, index) => index === 0 ? { ...output, label: nextMode === 'json' ? 'Structured Input' : 'Input Artifact', data_type: dataType } : output), config: { ...node.config, input_mode: nextMode, accepted_types: selected.accepts, output_payload_type: dataType } });
  }
  function updateOutputType(value: string) {
    onUpdate({ ...node, outputs: node.outputs.map((output, index) => index === 0 ? { ...output, data_type: value } : output), config: { ...node.config, output_payload_type: value } });
  }

  return <>
    <p className="blockExplanation">Generic user input block. Package templates configure the input mode and output payload type for each workflow.</p>
    <label className="fieldLabel">Input Mode</label>
    <select className="field" value={mode} onChange={(event) => setMode(event.target.value)}>
      <option value="text">Text / Markdown</option>
      <option value="json">Structured JSON</option>
      <option value="document">PDF / DOCX Document</option>
      <option value="multiple_files">Multiple Files</option>
      <option value="form">Form Fields · extension</option>
    </select>
    <label className="fieldLabel">Output Payload Type</label>
    <input className="field" value={outputType} onChange={(event) => updateOutputType(event.target.value)} />
    {isJson && <>
      <label className="fieldLabel">Expected JSON Schema</label>
      <input className="field" value={String(node.config.schema ?? '')} onChange={(event) => setConfig('schema', event.target.value)} />
      <label className="fieldLabel">Runtime JSON Input / Example</label>
      <textarea className="field configTextarea" value={raw} placeholder="Paste structured JSON here..." onChange={(event) => setConfig('sample_payload', event.target.value)} />
      <div className={`inlineStatus ${isValid === false ? 'danger' : isValid ? 'success' : ''}`}>{isValid === null ? 'Waiting for JSON input' : isValid ? 'Valid JSON syntax · payload is ready for downstream validation' : 'Invalid JSON syntax'}</div>
    </>}
    {mode === 'text' && <>
      <label className="fieldLabel">Runtime Text / Instructions</label>
      <textarea className="field configTextarea" value={raw} placeholder="Enter text or markdown content..." onChange={(event) => setConfig('sample_payload', event.target.value)} />
    </>}
    {isDocument && <>
      <label className="fieldLabel">Accepted File Types</label>
      <input className="field" value={acceptedTypes} onChange={(event) => setConfig('accepted_types', event.target.value.split(',').map((value) => value.trim()).filter(Boolean))} />
      <label className="fieldLabel">Artifact Collection</label>
      <input className="field" value={String(node.config.artifact_collection_id ?? `input_${node.id}`)} onChange={(event) => setConfig('artifact_collection_id', event.target.value)} />
      <label className="fileDrop"><input type="file" multiple={mode === 'multiple_files'} accept={acceptedTypes} onChange={onUpload} disabled={busy} />{busy ? 'Uploading...' : 'Upload Input Artifact'}</label>
      <div className="knowledgeList">{artifacts.map((file) => <div key={file.filename}><strong>{file.filename}</strong><span>{file.artifact_type} · {(file.size_bytes / 1024).toFixed(1)} KB</span></div>)}{artifacts.length === 0 && <p className="muted">No artifacts uploaded to this input.</p>}</div>
      <p className="muted">Use a Document Parser block downstream to extract PDF/DOCX text before sending content to an Agent.</p>
    </>}
    {mode === 'form' && <p className="muted">Form-field builder is reserved for a later package UI extension. Use Text or JSON mode now.</p>}
  </>;
}

function PortEditor({ node, direction, onUpdate }: { node: WorkflowNode; direction: 'input' | 'output'; onUpdate: (next: WorkflowNode) => void }) {
  const ports = direction === 'input' ? node.inputs : node.outputs;
  const addPort = () => {
    const index = ports.length + 1;
    const nextPort = port(`${direction}_${index}`, `${direction === 'input' ? 'Input' : 'Output'} ${index}`, 'Any', direction);
    onUpdate(direction === 'input' ? { ...node, inputs: [...node.inputs, nextPort] } : { ...node, outputs: [...node.outputs, nextPort] });
  };
  const updatePort = (index: number, next: WorkflowPort) => {
    if (direction === 'input') onUpdate({ ...node, inputs: node.inputs.map((item, current) => current === index ? next : item) });
    else onUpdate({ ...node, outputs: node.outputs.map((item, current) => current === index ? next : item) });
  };
  const removePort = (index: number) => {
    if (direction === 'input') onUpdate({ ...node, inputs: node.inputs.filter((_item, current) => current !== index) });
    else onUpdate({ ...node, outputs: node.outputs.filter((_item, current) => current !== index) });
  };
  return <div className="subEditor">
    <div className="subEditorTitle"><strong>{direction === 'input' ? 'Input Ports' : 'Output Ports'}</strong><button type="button" className="btn compactButton" onClick={addPort}>+ Add {direction === 'input' ? 'Input' : 'Output'}</button></div>
    {ports.map((item, index) => (
      <div className="portEditorRow" key={item.id}>
        <input className="field" value={item.label} onChange={(event) => updatePort(index, { ...item, label: event.target.value })} />
        <input className="field" value={item.data_type} onChange={(event) => updatePort(index, { ...item, data_type: event.target.value })} />
        <button className="iconButton" type="button" onClick={() => removePort(index)} title="Remove port">×</button>
      </div>
    ))}
  </div>;
}

export default function NodeConfigPanel({ node, providers, onUpdate, onDelete }: Props) {
  const [credentials, setCredentials] = useState<CredentialSummary[]>([]);
  const [knowledgeFiles, setKnowledgeFiles] = useState<KnowledgeFileInfo[]>([]);
  const [scriptFiles, setScriptFiles] = useState<ScriptFileInfo[]>([]);
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  const [credentialEditorOpen, setCredentialEditorOpen] = useState(false);
  const [credentialAlias, setCredentialAlias] = useState('');
  const [credentialProvider, setCredentialProvider] = useState('openai');
  const [customProvider, setCustomProvider] = useState('');
  const [secretValues, setSecretValues] = useState<Record<string, string>>({ api_key: '' });
  const [scriptResult, setScriptResult] = useState<ScriptExecutionResult | null>(null);
  const [artifactFiles, setArtifactFiles] = useState<ArtifactFileInfo[]>([]);
  const [modelCustomMode, setModelCustomMode] = useState(false);

  useEffect(() => { fetchCredentials().then(setCredentials).catch(() => undefined); }, []);
  useEffect(() => {
    setActionError(null); setScriptResult(null); setModelCustomMode(false);
    if (node?.type === 'knowledge_base') {
      fetchKnowledgeFiles(String(node.config.collection_id ?? 'shared_knowledge')).then(setKnowledgeFiles).catch((error) => setActionError(String(error)));
    }
    if (node?.type === 'python_validator' || node?.type === 'python_transform') {
      fetchScriptFiles(String(node.config.collection_id ?? `${node.type}_${node.id}`)).then(setScriptFiles).catch((error) => setActionError(String(error)));
    }
    if (node?.type === 'human_input') {
      fetchInputArtifacts(String(node.config.artifact_collection_id ?? `input_${node.id}`)).then(setArtifactFiles).catch((error) => setActionError(String(error)));
    } else {
      setArtifactFiles([]);
    }
  }, [node?.id, node?.type, node?.config.collection_id]);

  if (!node) return <section className="panel configPanel"><h2>Block Configuration</h2><p className="muted">Select a block to configure ports, data sources, credentials, knowledge, scripts or agent behavior.</p></section>;

  const activeNode = node;
  const updateConfig = (key: string, value: unknown) => onUpdate({ ...activeNode, config: { ...activeNode.config, [key]: value } });
  const credentialAliases = credentials.map((item) => item.alias);
  const credentialStatus = (alias: string) => credentials.find((item) => item.alias === alias)?.configured ? 'Configured ✓' : 'Not configured';
  const resolvedProvider = credentialProvider === 'custom' ? customProvider.trim().toLowerCase() || 'custom' : credentialProvider;
  const fieldNames = Object.keys(secretValues);

  // Agent Block model selector: list models for the currently selected provider, with a
  // Custom… escape hatch for anything not in the curated list (e.g. local Ollama models).
  const agentProvider = String(activeNode.config.provider ?? 'openai');
  const agentModels = providers.find((item) => item.id === agentProvider)?.models ?? [];
  const agentModel = String(activeNode.config.model ?? '');
  const isCustomModel = modelCustomMode || (agentModel !== '' && !agentModels.includes(agentModel));

  function openNewCredential() { setCredentialEditorOpen(true); setCredentialAlias(''); setCredentialProvider('openai'); setCustomProvider(''); setSecretValues({ api_key: '' }); }
  function applyProvider(value: string) { setCredentialProvider(value); setSecretValues(Object.fromEntries((builtInFields[value] ?? ['api_key']).map((field) => [field, '']))); }
  function addSecretField() { let candidate = 'custom_field'; let count = 1; while (candidate in secretValues) candidate = `custom_field_${count++}`; setSecretValues({ ...secretValues, [candidate]: '' }); }
  function renameSecretField(oldKey: string, newKey: string) { const safe = newKey.trim().replace(/[^a-zA-Z0-9_\-]/g, '_'); if (!safe || (safe !== oldKey && safe in secretValues)) return; const next: Record<string, string> = {}; Object.entries(secretValues).forEach(([key, value]) => { next[key === oldKey ? safe : key] = value; }); setSecretValues(next); }
  async function handleCredentialSave() {
    if (!credentialAlias.trim() || !resolvedProvider) { setActionError('Credential alias and provider are required.'); return; }
    setBusy(true); setActionError(null);
    try { const result = await saveCredential({ alias: credentialAlias.trim().toUpperCase(), provider: resolvedProvider, values: secretValues }); setCredentials((items) => [...items.filter((item) => item.alias !== result.alias), result].sort((a, b) => a.alias.localeCompare(b.alias))); setCredentialEditorOpen(false); }
    catch (error) { setActionError(error instanceof Error ? error.message : String(error)); }
    finally { setBusy(false); }
  }
  async function handleArtifactUpload(event: ChangeEvent<HTMLInputElement>) {
    const files = Array.from(event.target.files ?? []); if (files.length === 0) return;
    setBusy(true); setActionError(null);
    try {
      const collection = String(activeNode.config.artifact_collection_id ?? `input_${activeNode.id}`);
      for (const file of files) await uploadInputArtifact(collection, file);
      setArtifactFiles(await fetchInputArtifacts(collection));
    }
    catch (error) { setActionError(error instanceof Error ? error.message : String(error)); }
    finally { setBusy(false); event.target.value = ''; }
  }

  async function handleKnowledgeUpload(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0]; if (!file) return;
    setBusy(true); setActionError(null);
    try { const collection = String(activeNode.config.collection_id ?? 'shared_knowledge'); await uploadKnowledgeFile(collection, file); setKnowledgeFiles(await fetchKnowledgeFiles(collection)); }
    catch (error) { setActionError(error instanceof Error ? error.message : String(error)); }
    finally { setBusy(false); event.target.value = ''; }
  }
  async function handleScriptUpload(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0]; if (!file) return;
    setBusy(true); setActionError(null);
    try { const collection = String(activeNode.config.collection_id ?? `${activeNode.type}_${activeNode.id}`); const uploaded = await uploadScriptFile(collection, file); updateConfig('script', uploaded.filename); setScriptFiles(await fetchScriptFiles(collection)); }
    catch (error) { setActionError(error instanceof Error ? error.message : String(error)); }
    finally { setBusy(false); event.target.value = ''; }
  }
  async function handleScriptTest() {
    const script = String(activeNode.config.script ?? ''); if (!script) { setActionError('Upload and select a Python script first.'); return; }
    let payload: Record<string, unknown>;
    try { payload = JSON.parse(String(activeNode.config.test_payload ?? '{}')) as Record<string, unknown>; }
    catch { setActionError('Test payload must be valid JSON.'); return; }
    setBusy(true); setActionError(null);
    try { const result = await executeLocalScript({ collection_id: String(activeNode.config.collection_id), filename: script, payload, trusted_local_execution: Boolean(activeNode.config.trusted_local_execution) }); setScriptResult(result); }
    catch (error) { setActionError(error instanceof Error ? error.message : String(error)); }
    finally { setBusy(false); }
  }

  return <section className="panel configPanel">
    <div className="panelHeader compact"><h2>Block Configuration</h2><button className="btn danger compactButton" type="button" onClick={() => onDelete(activeNode.id)}>Delete</button></div>
    <label className="fieldLabel">Block Label</label><input className="field" value={activeNode.label} onChange={(event) => onUpdate({ ...activeNode, label: event.target.value })} />
    <div className="readOnlyLine"><span>Type</span><strong>{activeNode.type}</strong></div>

    {activeNode.type === 'human_input' && <HumanInputEditor node={activeNode} artifacts={artifactFiles} busy={busy} onUpdate={onUpdate} onUpload={handleArtifactUpload} />}

{activeNode.type === 'document_parser' && <>
      <p className="blockExplanation">Parser boundary for PDF, DOCX, text, markdown or CSV artifacts. It produces text/context for document-oriented agent workflows.</p>
      <label className="fieldLabel">Parser Strategy</label><select className="field" value={String(activeNode.config.parser ?? 'auto_by_extension')} onChange={(event) => updateConfig('parser', event.target.value)}><option value="auto_by_extension">Auto by extension</option><option value="text_only">Plain Text Only</option><option value="custom_parser">Custom Parser · extension</option></select>
      <label className="fieldLabel">Extraction Runtime</label><input className="field" value={String(activeNode.config.extraction_runtime ?? 'extension_point')} disabled />
      <p className="muted">PDF/DOCX parsing execution will be connected in the Resume Optimization Pack runtime phase.</p>
    </>}

    {activeNode.type === 'schema_validator' && <>
      <p className="blockExplanation">Deterministic JSON parsing and schema enforcement before any agent call.</p>
      <label className="fieldLabel">Schema Resource</label><input className="field" value={String(activeNode.config.schema ?? '')} onChange={(event) => updateConfig('schema', event.target.value)} />
    </>}

    {activeNode.type === 'python_validator' && <>
      <p className="blockExplanation warningBox">A custom validation resource using the process(payload) protocol. Scripts only execute after explicit trusted-local confirmation.</p>
      <ScriptSettings node={activeNode} scriptFiles={scriptFiles} busy={busy} scriptResult={scriptResult} updateConfig={updateConfig} handleUpload={handleScriptUpload} handleTest={handleScriptTest} />
      <PortEditor node={activeNode} direction="input" onUpdate={onUpdate} /><PortEditor node={activeNode} direction="output" onUpdate={onUpdate} />
    </>}

    {activeNode.type === 'python_transform' && <>
      <p className="blockExplanation warningBox">Custom local processing block. Upload a Python script defining <code>process(payload: dict) -&gt; dict</code>; connected input data can be tested locally. External execution authority is disabled: order submission must use a controlled Action Block.</p>
      <ScriptSettings node={activeNode} scriptFiles={scriptFiles} busy={busy} scriptResult={scriptResult} updateConfig={updateConfig} handleUpload={handleScriptUpload} handleTest={handleScriptTest} />
      <PortEditor node={activeNode} direction="input" onUpdate={onUpdate} /><PortEditor node={activeNode} direction="output" onUpdate={onUpdate} />
    </>}

    {activeNode.type === 'transform' && <>
      <p className="blockExplanation">Deterministic processor for mapping, feature calculation or agent-ready packet construction.</p>
      <label className="fieldLabel">Processor</label><select className="field" value={String(activeNode.config.processor ?? 'custom_transform')} onChange={(event) => updateConfig('processor', event.target.value)}><option value="json_mapper">JSON Mapper</option><option value="custom_transform">Custom Transform</option></select>
      <PortEditor node={activeNode} direction="input" onUpdate={onUpdate} /><PortEditor node={activeNode} direction="output" onUpdate={onUpdate} />
    </>}


    {activeNode.type === 'data_source' && <>
      <p className="blockExplanation">Generic source with multiple selectable inputs and visible output contract.</p>
      <label className="fieldLabel">Connector Type</label><select className="field" value={String(activeNode.config.connector ?? 'rest_api')} onChange={(event) => updateConfig('connector', event.target.value)}><option value="rest_api">REST API</option><option value="websocket">WebSocket</option><option value="csv_upload">CSV / JSON Upload</option><option value="database">Database Query</option><option value="local_python">Custom Local Python</option><option value="custom">Custom Connector</option></select>
      <label className="fieldLabel">Connector Name / Endpoint</label><input className="field" value={String(activeNode.config.connector_name ?? '')} onChange={(event) => updateConfig('connector_name', event.target.value)} placeholder="provider, endpoint or local connector name" />
      <label className="fieldLabel">Credential Reference</label><select className="field" value={String(activeNode.config.credential_ref ?? '')} onChange={(event) => updateConfig('credential_ref', event.target.value)}><option value="">No credential</option>{credentialAliases.map((alias) => <option key={alias}>{alias}</option>)}</select>
      <label className="fieldLabel">Output Streams</label><input className="field" value={((activeNode.config.streams as string[] | undefined) ?? ['data']).join(', ')} onChange={(event) => updateConfig('streams', event.target.value.split(',').map((item) => item.trim()).filter(Boolean))} />
      <PortEditor node={activeNode} direction="input" onUpdate={onUpdate} /><PortEditor node={activeNode} direction="output" onUpdate={onUpdate} />
    </>}

    {activeNode.type === 'knowledge_base' && <>
      <p className="blockExplanation">Static instructions and knowledge shared by connected agents. Keep RuntimeMemory in a separate dynamic memory block.</p>
      <label className="fieldLabel">Collection ID</label><input className="field" value={String(activeNode.config.collection_id ?? 'shared_knowledge')} onChange={(event) => updateConfig('collection_id', event.target.value)} />
      <label className="fileDrop"><input type="file" accept=".md,.txt,.pdf,.json,.yaml,.yml" onChange={handleKnowledgeUpload} disabled={busy} />{busy ? 'Uploading...' : 'Upload Knowledge File'}</label>
      <div className="fileList">{knowledgeFiles.map((file) => <div key={file.filename}><strong>{file.filename}</strong><span>{Math.ceil(file.size_bytes / 1024)} KB</span></div>)}{knowledgeFiles.length === 0 && <p className="muted">No files uploaded to this collection.</p>}</div>
    </>}

    {(activeNode.type === 'runtime_memory' || activeNode.type === 'archive_lookup' || activeNode.type === 'memory') && <>
      <p className="blockExplanation">{activeNode.type === 'archive_lookup' ? 'Conditional deep lookup only; do not send the full archive on every decision.' : 'Dynamic runtime outcome memory; feed separately from static knowledge.'}</p>
      <label className="fieldLabel">Source File</label><input className="field" value={String(activeNode.config.source ?? '')} onChange={(event) => updateConfig('source', event.target.value)} />
    </>}

    {activeNode.type === 'manual_route_switch' && <>
      <p className="blockExplanation">Manual physical-style route selector. Use it to keep the workflow in result/paper mode or arm the live-execution branch. Selecting LIVE does not authorize an order by itself.</p>
      <label className="fieldLabel">Selected Route</label>
      <div className="manualSwitchConfigChoices">
        <button type="button" className={`manualSwitchChoice safe ${String(activeNode.config.selected_route ?? 'results_only') === 'results_only' ? 'active' : ''}`} onClick={() => updateConfig('selected_route', 'results_only')}>RESULT / PAPER ONLY</button>
        <button type="button" className={`manualSwitchChoice live ${String(activeNode.config.selected_route ?? 'results_only') === 'live_execute' ? 'active' : ''}`} onClick={() => updateConfig('selected_route', 'live_execute')}>LIVE TRADE ROUTE</button>
      </div>
      <p className="muted">Safe default: <strong>RESULT / PAPER ONLY</strong>. The live branch still requires Final Authority, Application Safety Gate, Human Approval, an execution credential, and runtime confirmation.</p>
    </>}


    {activeNode.type === 'usage_cost_monitor' && <>
      <p className="blockExplanation">Collects provider-reported usage events from connected Agent blocks. Cost is an estimate calculated from your pricing rows; provider billing remains authoritative.</p>
      <label className="fieldLabel">Currency</label><input className="field" value={String(activeNode.config.currency ?? 'USD')} onChange={(event) => updateConfig('currency', event.target.value)} />
      <label className="fieldLabel">Pricing Rows · JSON</label>
      <textarea className="field configTextarea pricingEditor" value={JSON.stringify(activeNode.config.pricing_rows ?? [], null, 2)} onChange={(event) => {
        try { updateConfig('pricing_rows', JSON.parse(event.target.value)); setActionError(null); }
        catch { setActionError('Pricing Rows must be valid JSON. Costs will not update until fixed.'); }
      }} />
      <p className="muted">Values are USD per 1,000,000 tokens. Use <code>model_match: "*"</code> as a provider fallback.</p>
    </>}

    {activeNode.type === 'agent' && <>
      <label className="fieldLabel">Role</label><select className="field" value={String(activeNode.config.role ?? '')} onChange={(event) => updateConfig('role', event.target.value)}>{roles.map((role) => <option key={role}>{role}</option>)}</select>
      <label className="fieldLabel">Provider</label><select className="field" value={agentProvider} onChange={(event) => { setModelCustomMode(false); updateConfig('provider', event.target.value); }}>{providers.map((provider) => <option key={provider.id} value={provider.id}>{provider.label}</option>)}</select>
      <label className="fieldLabel">Credential Reference</label><select className="field" value={String(activeNode.config.credential_ref ?? '')} onChange={(event) => updateConfig('credential_ref', event.target.value)}><option value="">Select credential...</option>{credentialAliases.map((alias) => <option key={alias} value={alias}>{alias} · {credentialStatus(alias)}</option>)}</select>
      <label className="fieldLabel">Model</label>
      <select className="field" value={isCustomModel ? '__custom__' : agentModel} onChange={(event) => { if (event.target.value === '__custom__') { setModelCustomMode(true); } else { setModelCustomMode(false); updateConfig('model', event.target.value); } }}>
        <option value="">Provider default</option>
        {agentModels.map((model) => <option key={model} value={model}>{model}</option>)}
        <option value="__custom__">Custom…</option>
      </select>
      {isCustomModel && <input className="field" value={agentModel} placeholder="Enter model id (e.g. gpt-4o, llama3.1)" onChange={(event) => updateConfig('model', event.target.value)} />}
      <label className="fieldLabel">Prompt Resource</label><input className="field" value={String(activeNode.config.prompt ?? '')} onChange={(event) => updateConfig('prompt', event.target.value)} />
      <label className="fieldLabel">Output Schema</label><input className="field" value={String(activeNode.config.schema ?? '')} onChange={(event) => updateConfig('schema', event.target.value)} />
      <p className="muted">Connect Knowledge Base and RuntimeMemory ports to make context provenance explicit.</p>
    </>}


    {activeNode.type === 'visualization' && <><label className="fieldLabel">Runtime Widget</label><select className="field" value={String(activeNode.config.widget ?? 'timeseries_line')} onChange={(event) => updateConfig('widget', event.target.value)}>{widgets.map((widget) => <option key={widget}>{widget}</option>)}</select></>}
    {activeNode.type === 'storage' && <><label className="fieldLabel">Storage Resource / Path</label><input className="field" value={String(activeNode.config.path ?? '')} onChange={(event) => updateConfig('path', event.target.value)} /></>}

    {activeNode.type === 'credential_manager' && <>
      <p className="blockExplanation warningBox">Manages local credential aliases. Secret values are never included in exported workflow JSON.</p>
      <div className="subEditorTitle"><strong>Configured Credentials</strong><button className="btn compactButton" type="button" onClick={openNewCredential}>+ Add API / Source</button></div>
      <div className="credentialList">{credentials.map((credential) => <button className="credentialRow" key={credential.alias} type="button" onClick={() => { setCredentialEditorOpen(true); setCredentialAlias(credential.alias); applyProvider(providerOptions.includes(credential.provider) ? credential.provider : 'custom'); setCustomProvider(providerOptions.includes(credential.provider) ? '' : credential.provider); }}><strong>{credential.alias}</strong><span>{credential.provider}</span><em className={credential.configured ? 'successText' : ''}>{credential.configured ? 'Configured' : 'Empty'}</em></button>)}</div>
      {credentialEditorOpen && <div className="credentialEditor">
        <label className="fieldLabel">Alias</label><input className="field" value={credentialAlias} onChange={(event) => setCredentialAlias(event.target.value.toUpperCase().replace(/[^A-Z0-9_\-]/g, '_'))} placeholder="MY_DATA_SOURCE" />
        <label className="fieldLabel">Provider / Source Type</label><select className="field" value={credentialProvider} onChange={(event) => applyProvider(event.target.value)}>{providerOptions.map((provider) => <option key={provider}>{provider}</option>)}</select>
        {credentialProvider === 'custom' && <><label className="fieldLabel">Custom Provider ID</label><input className="field" value={customProvider} onChange={(event) => setCustomProvider(event.target.value)} placeholder="my_connector" /></>}
        <div className="subEditorTitle"><strong>Secret Fields</strong><button className="btn compactButton" type="button" onClick={addSecretField}>+ Field</button></div>
        {fieldNames.map((field) => <div className="credentialFieldRow" key={field}><input className="field" value={field} onChange={(event) => renameSecretField(field, event.target.value)} /><input className="field" type={field.includes('key') || field.includes('secret') || field.includes('token') || field.includes('password') ? 'password' : 'text'} value={secretValues[field] ?? ''} onChange={(event) => setSecretValues({ ...secretValues, [field]: event.target.value })} placeholder="value" /><button className="iconButton" type="button" onClick={() => { const next = { ...secretValues }; delete next[field]; setSecretValues(next); }}>×</button></div>)}
        <button className="btn primary fullButton" type="button" disabled={busy} onClick={() => { void handleCredentialSave(); }}>{busy ? 'Saving...' : 'Save Local Credential'}</button>
      </div>}
    </>}

    {actionError && <p className="dangerText reason">{actionError}</p>}
    <details className="configJson"><summary>Raw Config</summary><pre>{JSON.stringify(activeNode.config, null, 2)}</pre></details>
  </section>;
}

function ScriptSettings({ node, scriptFiles, busy, scriptResult, updateConfig, handleUpload, handleTest }: { node: WorkflowNode; scriptFiles: ScriptFileInfo[]; busy: boolean; scriptResult: ScriptExecutionResult | null; updateConfig: (key: string, value: unknown) => void; handleUpload: (event: ChangeEvent<HTMLInputElement>) => void; handleTest: () => Promise<void> }) {
  return <>
    <label className="fieldLabel">Script Collection</label><input className="field" value={String(node.config.collection_id ?? '')} onChange={(event) => updateConfig('collection_id', event.target.value)} />
    <label className="fileDrop"><input type="file" accept=".py" onChange={handleUpload} disabled={busy} />{busy ? 'Uploading...' : 'Upload Python Script'}</label>
    <label className="fieldLabel">Selected Script</label><select className="field" value={String(node.config.script ?? '')} onChange={(event) => updateConfig('script', event.target.value)}><option value="">Select uploaded script...</option>{scriptFiles.map((file) => <option key={file.filename} value={file.filename}>{file.filename}</option>)}</select>
    <label className="checkLine"><input type="checkbox" checked={Boolean(node.config.trusted_local_execution)} onChange={(event) => updateConfig('trusted_local_execution', event.target.checked)} /> Allow trusted local test execution</label>
    <label className="fieldLabel">Test Input Payload</label><textarea className="field compactTextarea" value={String(node.config.test_payload ?? '{\n  "value": 1\n}')} onChange={(event) => updateConfig('test_payload', event.target.value)} />
    <button className="btn primary fullButton" type="button" disabled={busy} onClick={() => { void handleTest(); }}>Test Script</button>
    {scriptResult && <pre className={`miniResult scriptResult ${scriptResult.status}`}>{JSON.stringify(scriptResult.output ?? { status: scriptResult.status, message: scriptResult.message, stderr: scriptResult.stderr }, null, 2)}</pre>}
  </>;
}
