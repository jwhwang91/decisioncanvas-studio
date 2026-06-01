'use client';

import { useEffect, useRef } from 'react';
import type { RuntimeLogEvent, RuntimeMode } from '@/types/workflow';

type Props = {
  mode: RuntimeMode;
  events: RuntimeLogEvent[];
  onClear: () => void;
};

function timeLabel(timestamp: string) {
  return new Date(timestamp).toLocaleTimeString([], { hour12: false, hour: '2-digit', minute: '2-digit', second: '2-digit' });
}

export default function RuntimeConsole({ mode, events, onClear }: Props) {
  const bottomRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' });
  }, [events]);

  return (
    <section className="runtimeConsole panel" aria-label="Workflow runtime console">
      <div className="runtimeConsoleHeader">
        <div>
          <span className="consolePrompt">&gt;_</span>
          <strong>Runtime Console</strong>
          <span className={`runtimeModeBadge ${mode}`}>{mode.toUpperCase()}</span>
        </div>
        <button className="btn compactButton" type="button" onClick={onClear}>Clear</button>
      </div>
      <div className="runtimeConsoleBody">
        {events.length === 0 && <div className="consoleEmpty">Run a workflow to inspect data flow, agent decisions, and selected routes.</div>}
        {events.map((event) => (
          <div className={`consoleLine ${event.level}`} key={event.id}>
            <span className="consoleTime">[{timeLabel(event.timestamp)}]</span>
            <span className="consoleLevel">{event.level.toUpperCase()}</span>
            <span className="consoleSource">{event.source}</span>
            <span className="consoleMessage">{event.message}</span>
          </div>
        ))}
        <div ref={bottomRef} />
      </div>
    </section>
  );
}
