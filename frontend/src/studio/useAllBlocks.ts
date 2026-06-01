import { useEffect, useMemo, useState } from 'react';
import { fetchPackageBlocks } from '@/lib/api';
import type { BlockTemplate } from '@/packages/blockTypes';
import type { WorkflowPort } from '@/types/workflow';
import { blockCatalog } from './blockCatalog';

export function blockFromApi(raw: Record<string, unknown>): BlockTemplate {
  return {
    type: raw.type as string,
    label: raw.label as string,
    category: raw.category as string,
    description: (raw.description as string) ?? '',
    packageId: raw.packageId as string,
    packageLabel: raw.packageLabel as string,
    tags: raw.tags as string[] | undefined,
    build: (id, position) => ({
      id,
      type: raw.type as string,
      label: raw.label as string,
      category: raw.category as string,
      position,
      size: raw.size as { width: number; height: number } | undefined,
      inputs: ((raw.inputs as WorkflowPort[]) ?? []).map(p => ({ ...p })),
      outputs: ((raw.outputs as WorkflowPort[]) ?? []).map(p => ({ ...p })),
      config: { ...(raw.config as Record<string, unknown>) },
    }),
  };
}

export function useAllBlocks(): BlockTemplate[] {
  const [apiBlocks, setApiBlocks] = useState<BlockTemplate[]>([]);

  useEffect(() => {
    fetchPackageBlocks()
      .then((raw) => setApiBlocks(raw.map(blockFromApi)))
      .catch(() => undefined);
  }, []);

  return useMemo(() => {
    const coreTypes = new Set(blockCatalog.map(b => b.type));
    const extra = apiBlocks.filter(b => !coreTypes.has(b.type));
    return [...blockCatalog, ...extra];
  }, [apiBlocks]);
}
