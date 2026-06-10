"""Block-handler registry — the seam between the generic core engine and package-owned behavior.

The core engine dispatches a workflow node to a handler purely by its ``block_type`` string.
*Generic* block types (``agent``, ``router``, ``storage``, ``safety_gate`` …) are registered by
the core. *Domain* block types (``ccxt_source``, ``closed_candle_trigger`` … for ``trading_ict``)
are registered by their package: each installed package may ship ``blocks/handlers.py`` which
calls :func:`register` for the block types it declares in ``package.yaml``.

Dependency direction is one-way and deliberate: a package imports the core SDK (``app.*``) to
build its handlers; the **core never imports a package**. Package handler modules are loaded
dynamically by file path (``importlib``) because ``packages/`` is not on the ``app`` import path
— the same dynamic-load pattern the legacy desktop app used for its history processor.

This is the incremental plugin seam (see project memory ``ict-orchestrator-plan``): new domain
handlers are written here as package-owned code, and the trading handlers still living in the
core engine migrate out one at a time. ``closed_candle_trigger`` is migrated first as the proof.
"""
from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import TYPE_CHECKING, Callable

if TYPE_CHECKING:
    from app.workflow_engine.runtime import HandlerOutput

# Handler signature: (node, inputs, request, settings, router, duplicate_guard) -> HandlerOutput
BlockHandler = Callable[..., "HandlerOutput"]

_REGISTRY: dict[str, BlockHandler] = {}
_PACKAGES_LOADED = False


def register(block_type: str, handler: BlockHandler | None = None):
    """Register a handler for ``block_type``. Usable directly or as a decorator.

    Direct:    ``register("ccxt_source", handle_ccxt_source)``
    Decorator: ``@register("ccxt_source")`` above the handler.
    """
    def _apply(fn: BlockHandler) -> BlockHandler:
        _REGISTRY[block_type] = fn
        return fn

    return _apply(handler) if handler is not None else _apply


def get(block_type: str) -> BlockHandler | None:
    return _REGISTRY.get(block_type)


def registered_types() -> list[str]:
    return sorted(_REGISTRY)


def load_package_handlers(packages_dir: Path, *, force: bool = False) -> list[str]:
    """Import every installed package's ``blocks/handlers.py`` so it can register its handlers.

    Idempotent — runs once per process unless ``force=True``. Returns the list of package ids
    whose handler module loaded. A broken or handler-less package is skipped, never fatal: a bad
    domain package must not take down the core engine.
    """
    global _PACKAGES_LOADED
    if _PACKAGES_LOADED and not force:
        return []

    loaded: list[str] = []
    if packages_dir.exists():
        for handlers_file in sorted(packages_dir.glob("*/blocks/handlers.py")):
            pkg_id = handlers_file.parent.parent.name
            module_name = f"_pkg_handlers_{pkg_id}"
            try:
                spec = importlib.util.spec_from_file_location(module_name, str(handlers_file))
                if spec is None or spec.loader is None:
                    continue
                module = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(module)  # handlers self-register at import
                hook = getattr(module, "register_handlers", None)
                if callable(hook):
                    hook()  # optional explicit hook, in addition to import-time registration
                loaded.append(pkg_id)
            except Exception:
                # Defensive: a malformed package handler module must not crash the engine.
                continue
    _PACKAGES_LOADED = True
    return loaded
