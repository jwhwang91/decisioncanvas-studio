'use client';

import { useMemo } from 'react';
import { useDraggablePanel } from './useDraggablePanel';
import EdgeCandleChart from './EdgeCandleChart';

export type EdgePreview = {
  status: 'loading' | 'ready';
  dataType?: string;
  value?: unknown;
  label?: string;
};

type EdgeMeta = {
  edgeId: string;
  edgeType: 'data' | 'control';
  sourceLabel: string;
  targetLabel: string;
  sourcePort: string;
  targetPort: string;
  controlFired?: boolean;
};

type Props = {
  meta: EdgeMeta;
  preview?: EdgePreview;
  onClose: () => void;
};

const PANEL: React.CSSProperties = {
  position: 'fixed',
  right: 16,
  bottom: 210,
  width: 480,
  height: 440,
  minWidth: 320,
  minHeight: 240,
  maxWidth: '92vw',
  maxHeight: '88vh',
  display: 'flex',
  flexDirection: 'column',
  background: '#15151f',
  border: '1px solid #3a3a52',
  borderRadius: 10,
  boxShadow: '0 12px 40px rgba(0,0,0,.55)',
  zIndex: 40,
  overflow: 'hidden',
  resize: 'both', // drag the bottom-right corner to resize (matches the inspector panel)
  fontSize: '0.8rem',
  color: '#d8d8ec',
};

export default function EdgeDataPanel({ meta, preview, onClose }: Props) {
  const body = useMemo(() => renderBody(meta, preview), [meta, preview]);
  const drag = useDraggablePanel<HTMLDivElement>();

  return (
    <div ref={drag.panelRef} style={{ ...PANEL, ...drag.style }} className="nodrag nopan nowheel">
      <div
        {...drag.handleProps}
        style={{ ...drag.handleProps.style, display: 'flex', alignItems: 'center', gap: 8, padding: '8px 10px', background: '#1f1f30', borderBottom: '1px solid #3a3a52' }}
      >
        <span style={{ fontSize: '0.66rem', textTransform: 'uppercase', letterSpacing: 0.5, color: meta.edgeType === 'control' ? '#f5b84b' : '#71a7ff' }}>
          {meta.edgeType === 'control' ? 'Control Signal' : dataTypeLabelFor(preview)}
        </span>
        <strong style={{ fontSize: '0.78rem', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
          {meta.sourceLabel} → {meta.targetLabel}
        </strong>
        <button onClick={onClose} title="Close" style={{ marginLeft: 'auto', background: 'transparent', color: '#9a9ac0', border: 'none', cursor: 'pointer', fontSize: '1rem', lineHeight: 1 }}>×</button>
      </div>
      <div style={{ padding: 10, flex: 1, minHeight: 0, display: 'flex', flexDirection: 'column', gap: 8 }}>
        <div style={{ color: '#7a7aa0', fontSize: '0.7rem', flex: '0 0 auto' }}>
          {meta.sourcePort} ⇒ {meta.targetPort}
        </div>
        <div style={{ flex: 1, minHeight: 0, display: 'flex', flexDirection: 'column', overflow: 'auto' }}>
          {body}
        </div>
      </div>
    </div>
  );
}

function dataTypeLabelFor(preview?: EdgePreview): string {
  return preview?.dataType ?? 'Data';
}

function renderBody(meta: EdgeMeta, preview?: EdgePreview) {
  if (meta.edgeType === 'control') {
    return (
      <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
        <span style={{ width: 9, height: 9, borderRadius: '50%', background: meta.controlFired ? '#3bd18f' : '#555' }} />
        <span>{meta.controlFired ? 'Signal fired — transition taken.' : 'No signal yet. Run the workflow (Start).'}</span>
      </div>
    );
  }
  if (!preview) {
    return <Muted>No data has flowed through this wire yet. Press ▶ Start to execute the workflow.</Muted>;
  }
  if (preview.status === 'loading') {
    return <Loading />;
  }
  return <DataValue dataType={preview.dataType} value={preview.value} />;
}

function Muted({ children }: { children: React.ReactNode }) {
  return <div style={{ color: '#7a7aa0', lineHeight: 1.5 }}>{children}</div>;
}

function Loading() {
  return (
    <div style={{ display: 'flex', alignItems: 'center', gap: 10, color: '#c9c9e6' }}>
      <span className="edgeSpinner" style={{ width: 16, height: 16, border: '2px solid #3a3a52', borderTopColor: '#71a7ff', borderRadius: '50%', display: 'inline-block', animation: 'edgeSpin 0.8s linear infinite' }} />
      <span>Source block is computing… (agent thinking / awaiting response)</span>
      <style>{'@keyframes edgeSpin{to{transform:rotate(360deg)}}'}</style>
    </div>
  );
}

function DataValue({ dataType, value }: { dataType?: string; value: unknown }) {
  if ((dataType === 'MarketTimeSeries' || dataType === 'MarketPacket') && isRecord(value)) {
    const candles = extractCandles(value);
    if (candles.length) {
      return (
        <>
          <div style={{ flex: '1 1 auto', minHeight: 180 }}>
            <EdgeCandleChart
              candles={candles}
              symbol={typeof value.symbol === 'string' ? value.symbol : undefined}
              timeframe={typeof value.timeframe === 'string' ? value.timeframe : undefined}
              live={value.live === true}
              source={typeof value.source === 'string' ? value.source : undefined}
            />
          </div>
          <div style={{ flex: '0 0 auto', marginTop: 8 }}>
            <KeyVals obj={omit(value, ['candles'])} />
          </div>
        </>
      );
    }
    return <KeyVals obj={value} />;
  }
  if (dataType === 'GateDecision' && isRecord(value)) {
    return <Decision value={value} />;
  }
  if (dataType === 'AgentUsageEvent' && isRecord(value)) {
    return <Usage value={value} />;
  }
  if (typeof value === 'string') {
    return <pre style={preStyle}>{value}</pre>;
  }
  return <pre style={preStyle}>{safeJson(value)}</pre>;
}

function Decision({ value }: { value: Record<string, unknown> }) {
  const decision = String(value.decision ?? 'UNKNOWN');
  const color = decision === 'PASS' ? '#3bd18f' : decision === 'HARD_VETO' || decision === 'REJECT' ? '#ff5570' : '#f5b84b';
  const reasons = Array.isArray(value.reasons) ? (value.reasons as unknown[]).map(String) : [];
  return (
    <div>
      <div style={{ display: 'inline-block', padding: '3px 10px', borderRadius: 6, background: color, color: '#0c0c14', fontWeight: 700, marginBottom: 8 }}>{decision}</div>
      {reasons.length > 0 && (
        <ul style={{ margin: '4px 0 8px 16px', padding: 0, color: '#c5c5e0' }}>
          {reasons.map((r, i) => <li key={i} style={{ marginBottom: 3 }}>{r}</li>)}
        </ul>
      )}
      <KeyVals obj={omit(value, ['decision', 'reasons'])} />
    </div>
  );
}

function Usage({ value }: { value: Record<string, unknown> }) {
  const rows: [string, unknown][] = [
    ['provider', value.provider], ['model', value.model], ['agent', value.agent],
    ['input tokens', value.input_tokens], ['output tokens', value.output_tokens], ['total', value.total_tokens],
  ];
  return <KeyVals obj={Object.fromEntries(rows)} />;
}

function KeyVals({ obj }: { obj: Record<string, unknown> }) {
  const entries = Object.entries(obj).filter(([, v]) => v !== undefined && v !== null && typeof v !== 'object');
  if (!entries.length) return null;
  return (
    <table style={{ width: '100%', borderCollapse: 'collapse' }}>
      <tbody>
        {entries.map(([k, v]) => (
          <tr key={k}>
            <td style={{ color: '#8a8ab0', padding: '2px 8px 2px 0', verticalAlign: 'top', whiteSpace: 'nowrap' }}>{k}</td>
            <td style={{ color: '#dcdcf0', padding: '2px 0' }}>{String(v)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

type Candle = { o: number; h: number; l: number; c: number; v?: number; t?: number };

function extractCandles(value: Record<string, unknown>): Candle[] {
  const raw = value.candles;
  if (!Array.isArray(raw)) return [];
  return raw
    .filter(isRecord)
    .map((c) => ({
      o: Number(c.o), h: Number(c.h), l: Number(c.l), c: Number(c.c),
      v: c.v != null ? Number(c.v) : undefined,
      t: c.t != null ? Number(c.t) : undefined, // open time (ms) from real exchange data
    }))
    .filter((c) => [c.o, c.h, c.l, c.c].every((n) => Number.isFinite(n)));
}

const preStyle: React.CSSProperties = {
  margin: 0, whiteSpace: 'pre-wrap', wordBreak: 'break-word',
  fontFamily: 'ui-monospace, SFMono-Regular, Menlo, monospace', fontSize: '0.72rem',
  color: '#cdd6f4', background: '#0e0e17', padding: 8, borderRadius: 6, maxHeight: '34vh', overflow: 'auto',
};

function isRecord(v: unknown): v is Record<string, unknown> {
  return typeof v === 'object' && v !== null && !Array.isArray(v);
}
function omit(obj: Record<string, unknown>, keys: string[]): Record<string, unknown> {
  const out: Record<string, unknown> = {};
  Object.entries(obj).forEach(([k, v]) => { if (!keys.includes(k)) out[k] = v; });
  return out;
}
function safeJson(value: unknown): string {
  try { return JSON.stringify(value, null, 2); } catch { return String(value); }
}
