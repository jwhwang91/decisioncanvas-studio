"""Seam test: domain block handlers are package-owned; generic handlers are core-owned.

Guards the incremental plugin boundary (project memory ``ict-orchestrator-plan``): the core
engine must stay generic and resolve domain block behavior from the installed package. Ownership
is asserted via each handler's defining module — package handlers load under the synthetic
``_pkg_handlers_<id>`` module, core handlers under ``app.workflow_engine.runtime``.
``closed_candle_trigger`` is the first handler migrated to the ``trading_ict`` package.
"""
from __future__ import annotations

from app.config import get_settings
from app.workflow_engine import handler_registry


def test_domain_trigger_is_owned_by_the_package() -> None:
    handler_registry.load_package_handlers(get_settings().packages_dir, force=True)

    handler = handler_registry.get("closed_candle_trigger")
    assert handler is not None, "trading_ict must register closed_candle_trigger via blocks/handlers.py"
    assert handler.__module__.startswith("_pkg_handlers_"), (
        "closed_candle_trigger must be owned by a package handler module, not the core engine."
    )


def test_generic_handlers_stay_in_core() -> None:
    handler_registry.load_package_handlers(get_settings().packages_dir, force=True)

    for generic in ("agent", "router", "safety_gate", "storage", "human_approval"):
        handler = handler_registry.get(generic)
        assert handler is not None, f"core must register generic handler '{generic}'"
        assert handler.__module__ == "app.workflow_engine.runtime", (
            f"'{generic}' is a generic block and must remain a core handler."
        )
