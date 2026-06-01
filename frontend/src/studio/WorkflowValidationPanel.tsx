import type { WorkflowValidation } from '@/types/workflow';

type Props = { validation: WorkflowValidation | null; error: string | null };

export default function WorkflowValidationPanel({ validation, error }: Props) {
  return (
    <section className="panel validationPanel">
      <div className="panelHeader compact"><h2>Compiler / Safety Validation</h2>{validation && <span className={`status ${validation.valid ? 'success' : 'danger'}`}>{validation.valid ? 'VALID' : 'INVALID'}</span>}</div>
      {error && <p className="reason dangerText">{error}</p>}
      {!validation && !error && <p className="muted">Run validation to check typed ports, control cycles, missing inputs, and unsafe action blocks.</p>}
      {validation?.errors.map((issue) => <div key={issue.code + issue.edge_id} className="issue error"><strong>{issue.code}</strong><span>{issue.message}</span></div>)}
      {validation?.warnings.map((issue) => <div key={issue.code + issue.node_id} className="issue warning"><strong>{issue.code}</strong><span>{issue.message}</span></div>)}
      {validation?.valid && (
        <div className="compiledOrder"><span className="muted">Static control compile order</span><p>{validation.compiled_order.join(' → ')}</p></div>
      )}
    </section>
  );
}
