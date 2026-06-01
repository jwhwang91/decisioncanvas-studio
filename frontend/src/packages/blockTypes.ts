import type { WorkflowNode } from '@/types/workflow';

export type BlockTemplate = {
  type: string;
  label: string;
  category: string;
  description: string;
  packageId: string;
  packageLabel: string;
  tags?: string[];
  build: (id: string, position: { x: number; y: number }) => WorkflowNode;
};

export function port(id: string, label: string, data_type: string, direction: 'input' | 'output', required = false) {
  return { id, label, data_type, direction, required };
}

export function baseSize(width = 290, height = 132) {
  return { width, height };
}
