'use client';

import { useCallback, useEffect, useRef, useState } from 'react';

export type DraggablePanel<T extends HTMLElement = HTMLElement> = {
  /** Attach to the panel root element. */
  panelRef: React.RefObject<T | null>;
  /** Spread onto the element that should act as the drag handle (e.g. the header). */
  handleProps: { onPointerDown: (event: React.PointerEvent) => void; style: React.CSSProperties };
  /** Position overrides to spread onto the panel's style. Empty until the user drags. */
  style: React.CSSProperties;
  /** Whether a drag is currently in progress. */
  dragging: boolean;
  /** Clear the dragged position so the panel returns to its CSS-defined anchor. */
  reset: () => void;
};

type DragState = { pointerId: number; offsetX: number; offsetY: number };

/**
 * Makes a floating, fixed-position panel draggable by a handle element.
 * Positions are kept in viewport coordinates, so the panel must be
 * `position: fixed` for the math to line up.
 */
export function useDraggablePanel<T extends HTMLElement = HTMLElement>(): DraggablePanel<T> {
  const panelRef = useRef<T>(null);
  const dragRef = useRef<DragState | null>(null);
  const [pos, setPos] = useState<{ left: number; top: number } | null>(null);
  const [dragging, setDragging] = useState(false);

  const onPointerMove = useCallback((event: PointerEvent) => {
    const state = dragRef.current;
    if (!state || event.pointerId !== state.pointerId) return;
    const el = panelRef.current;
    const width = el?.offsetWidth ?? 0;
    const height = el?.offsetHeight ?? 0;
    const maxLeft = Math.max(0, window.innerWidth - width);
    const maxTop = Math.max(0, window.innerHeight - height);
    const left = Math.min(Math.max(0, event.clientX - state.offsetX), maxLeft);
    const top = Math.min(Math.max(0, event.clientY - state.offsetY), maxTop);
    setPos({ left, top });
  }, []);

  const endDrag = useCallback(() => {
    dragRef.current = null;
    setDragging(false);
    window.removeEventListener('pointermove', onPointerMove);
    window.removeEventListener('pointerup', endDrag);
    window.removeEventListener('pointercancel', endDrag);
  }, [onPointerMove]);

  // Clean up listeners if the component unmounts mid-drag.
  useEffect(() => endDrag, [endDrag]);

  const onPointerDown = useCallback((event: React.PointerEvent) => {
    if (event.button !== 0) return;
    // Let interactive controls in the handle (close button, tabs) work normally.
    if ((event.target as HTMLElement).closest('button, a, input, select, textarea, [role="tab"]')) return;
    const el = panelRef.current;
    if (!el) return;
    const rect = el.getBoundingClientRect();
    dragRef.current = { pointerId: event.pointerId, offsetX: event.clientX - rect.left, offsetY: event.clientY - rect.top };
    // Lock the current on-screen position so right/bottom-anchored panels switch to left/top cleanly.
    setPos({ left: rect.left, top: rect.top });
    setDragging(true);
    window.addEventListener('pointermove', onPointerMove);
    window.addEventListener('pointerup', endDrag);
    window.addEventListener('pointercancel', endDrag);
    event.preventDefault();
  }, [onPointerMove, endDrag]);

  const reset = useCallback(() => setPos(null), []);

  const style: React.CSSProperties = pos
    ? { left: pos.left, top: pos.top, right: 'auto', bottom: 'auto' }
    : {};

  return {
    panelRef,
    handleProps: { onPointerDown, style: { cursor: 'move', touchAction: 'none' } },
    style,
    dragging,
    reset,
  };
}
