'use client';

import type { RuntimeExecutionStatus, WorkflowNode } from '@/types/workflow';

export type BlockRuntimeOutput = {
  nodeId: string;
  status: RuntimeExecutionStatus;
  capturedAt: string;
  summary: string;
  payload: unknown;
};

type Props = {
  node: WorkflowNode | null;
  output: BlockRuntimeOutput | null;
  status: RuntimeExecutionStatus;
};

function capturedTime(timestamp: string) {
  return new Date(timestamp).toLocaleTimeString([], { hour12: false, hour: '2-digit', minute: '2-digit', second: '2-digit' });
}

function outputHint(node: WorkflowNode) {
  if (node.type === 'ccxt_source') return 'Use Preview Live Candle Flow or start monitoring to inspect emitted market streams.';
  if (node.type === 'agent') return 'Run the workflow to inspect the most recent structured agent response.';
  if (node.type === 'human_json_input') return 'Run Gate Evaluation to emit the imported JSON payload downstream.';
  return 'Run the workflow or preview this block to capture its latest emitted value.';
}

export default function BlockOutputPanel({ node, output, status }: Props) {
  if (!node) {
    return <section className="panel blockOutputPanel"><p className="muted">Select a block to inspect its output.</p></section>;
  }

  return (
    <section className="panel blockOutputPanel">
      <div className="panelHeader compact">
        <h2>Block Output</h2>
        <span className={`outputStatus ${output?.status ?? status}`}>{(output?.status ?? status).toUpperCase()}</span>
      </div>
      <p className="blockExplanation">Latest emitted value from <strong>{node.label}</strong>. Output values are captured during Preview, Run Gate Evaluation, or Monitoring.</p>

      <h3 className="outputSectionTitle">Output Ports</h3>
      <div className="outputPorts">
        {node.outputs.length === 0 && <p className="muted">This resource block has no output port.</p>}
        {node.outputs.map((port) => (
          <div className="outputPortCard" key={port.id}>
            <strong>{port.label}</strong>
            <span>{port.data_type}</span>
          </div>
        ))}
      </div>

      {!output ? (
        <div className="emptyOutput">
          <strong>No runtime output captured</strong>
          <p>{outputHint(node)}</p>
        </div>
      ) : (
        <>
          <div className="outputMeta">
            <span>Captured</span><strong>{capturedTime(output.capturedAt)}</strong>
            <span>Summary</span><strong>{output.summary}</strong>
          </div>
          <h3 className="outputSectionTitle">Latest Payload</h3>
          <pre className="outputPayload">{JSON.stringify(output.payload, null, 2)}</pre>
        </>
      )}
    </section>
  );
}
