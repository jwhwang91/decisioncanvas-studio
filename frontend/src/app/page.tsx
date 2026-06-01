'use client';

import WorkflowCanvas from '@/studio/WorkflowCanvas';

export default function Home() {
  return (
    <main className="dashboard">
      <header className="topbar productHeader">
        <div className="titleBlock">
          <div className="productKicker">DECISIONCANVAS STUDIO</div>
          <h1>Visual Multi-Agent Workflow Orchestration</h1>
          <p>Build domain-specific decision workflows with typed blocks, strict gates, human approval, runtime dashboards, and auditable memory loops.</p>
        </div>
      </header>
      <WorkflowCanvas />
    </main>
  );
}
