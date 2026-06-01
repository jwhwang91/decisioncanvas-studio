'use client';

import { useEffect, useMemo, useState, type DragEvent } from 'react';
import dynamic from 'next/dynamic';
import { fetchPackages } from '@/lib/api';
import type { WorkflowPackageInfo } from '@/types/workflow';
import { useAllBlocks } from './useAllBlocks';

const PackageManagerModal = dynamic(() => import('./PackageManagerModal'), { ssr: false });

export const BLOCK_DRAG_MIME = 'application/decisioncanvas-block';

const categories = ['all', 'input', 'data', 'transform', 'memory', 'agent', 'validation', 'control', 'execution', 'visualization', 'storage', 'human', 'action', 'resource'];
const builtinFallback: WorkflowPackageInfo[] = [
  { id: 'core_blocks', name: 'Core Blocks', version: '0.1.0', description: 'Generic workflow blocks.', kind: 'core', enabled: true, built_in: true, block_types: [], templates: [], required_credentials: [], capabilities: [] },
];

export default function BlockPalette() {
  const [query, setQuery] = useState('');
  const [category, setCategory] = useState('all');
  const [packages, setPackages] = useState<WorkflowPackageInfo[]>(builtinFallback);
  const [activePackage, setActivePackage] = useState('all');
  const [showPackageManager, setShowPackageManager] = useState(false);
  const allBlocks = useAllBlocks();

  useEffect(() => {
    fetchPackages()
      .then((loaded) => { if (loaded.length) setPackages(loaded.filter((item) => item.enabled)); })
      .catch(() => undefined);
  }, []);

  const filtered = useMemo(() => {
    const needle = query.trim().toLowerCase();
    return allBlocks.filter((block) => {
      const inPackage = activePackage === 'all' || block.packageId === activePackage;
      const inCategory = category === 'all' || block.category === category;
      const text = `${block.label} ${block.packageLabel} ${block.category} ${block.description} ${(block.tags ?? []).join(' ')}`.toLowerCase();
      return inPackage && inCategory && (!needle || text.includes(needle));
    });
  }, [allBlocks, activePackage, category, query]);

  function startDrag(event: DragEvent<HTMLDivElement>, type: string) {
    event.dataTransfer.effectAllowed = 'copy';
    event.dataTransfer.setData(BLOCK_DRAG_MIME, type);
    event.dataTransfer.setData('text/plain', type);
  }

  return (
    <aside className="panel palette">
      <div className="paletteFixedHeader">
        <div className="panelHeader compact">
          <h2>Block Library</h2>
          <span className="muted">{filtered.length}</span>
          <button
            onClick={() => setShowPackageManager(true)}
            title="Manage Packages"
            style={{
              marginLeft: 'auto',
              padding: '2px 8px',
              fontSize: '0.75rem',
              background: '#2a2a3a',
              color: '#a0a0c0',
              border: '1px solid #444460',
              borderRadius: '4px',
              cursor: 'pointer',
              whiteSpace: 'nowrap',
            }}
          >
            Packages &#9881;
          </button>
        </div>
        <div className="packageFilters" aria-label="Workflow packages">
          <button className={`packageChip ${activePackage === 'all' ? 'active' : ''}`} onClick={() => setActivePackage('all')}>All Packs</button>
          {packages.map((item) => (
            <button key={item.id} className={`packageChip ${activePackage === item.id ? 'active' : ''}`} onClick={() => setActivePackage(item.id)} title={item.description}>
              {item.name}
            </button>
          ))}
        </div>
        <input
          className="field blockSearch"
          placeholder="Search blocks: document, ccxt, agent..."
          value={query}
          onChange={(event) => setQuery(event.target.value)}
        />
        <div className="categoryFilters">
          {categories.map((item) => (
            <button key={item} className={`filterChip ${category === item ? 'active' : ''}`} onClick={() => setCategory(item)}>
              {item}
            </button>
          ))}
        </div>
        <p className="muted paletteHelp">Drag a block onto the canvas to add it.</p>
      </div>
      <div className="paletteScrollBody" aria-label="Available blocks">
        <div className="paletteList">
          {filtered.map((block) => (
            <div
              key={`${block.packageId}:${block.type}`}
              draggable
              role="button"
              tabIndex={0}
              aria-label={`Drag ${block.label} to canvas`}
              className={`paletteItem category-${block.category}`}
              onDragStart={(event) => startDrag(event, block.type)}
            >
              <small className="packageBadge">{block.packageLabel}</small>
              <strong>{block.label}</strong>
              <span>{block.description}</span>
            </div>
          ))}
          {filtered.length === 0 && <p className="muted emptyPalette">No matching blocks in this package.</p>}
        </div>
      </div>
      {showPackageManager && (
        <PackageManagerModal
          onClose={() => setShowPackageManager(false)}
          onLoadTemplate={(_templateId: string) => {
            setShowPackageManager(false);
          }}
          onPackageChanged={() => {
            window.location.reload();
          }}
        />
      )}
    </aside>
  );
}
