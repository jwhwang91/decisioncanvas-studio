import './globals.css';
import '@xyflow/react/dist/style.css';
import type { Metadata } from 'next';

export const metadata: Metadata = {
  title: 'DecisionCanvas Studio | Visual Multi-Agent Workflow Orchestration',
  description: 'Simulink-style canvas for composing gated, auditable multi-agent decision workflows.',
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
