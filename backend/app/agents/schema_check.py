"""Minimal, dependency-free JSON Schema validator (subset).

Validates agent LLM responses against the runtime output schemas. Supports the constructs
those schemas use: ``type`` (incl. unions), ``required``, ``enum``, ``const``,
``properties`` (recursive), ``items``, and numeric ``minimum``/``maximum``. Returns a list
of human-readable error strings — empty means valid.

``additionalProperties`` is treated as advisory by default (``check_additional=False``):
real models legitimately add extra keys, and the engine only depends on the required ones,
so an unexpected property should not by itself invalidate an otherwise-usable response.
This is deliberately not full Draft 2020-12 compliance — it's a guard rail, not a spec.
"""
from __future__ import annotations

from typing import Any

_TYPE_CHECKS = {
    "object": lambda v: isinstance(v, dict),
    "array": lambda v: isinstance(v, list),
    "string": lambda v: isinstance(v, str),
    "number": lambda v: isinstance(v, (int, float)) and not isinstance(v, bool),
    "integer": lambda v: isinstance(v, int) and not isinstance(v, bool),
    "boolean": lambda v: isinstance(v, bool),
    "null": lambda v: v is None,
}


def _type_ok(value: Any, type_spec: Any) -> bool:
    types = type_spec if isinstance(type_spec, list) else [type_spec]
    return any(_TYPE_CHECKS.get(t, lambda _v: True)(value) for t in types)


def validate(instance: Any, schema: dict, *, path: str = "$", check_additional: bool = False) -> list[str]:
    errors: list[str] = []
    if not isinstance(schema, dict):
        return errors

    if "type" in schema and not _type_ok(instance, schema["type"]):
        errors.append(f"{path}: expected type {schema['type']}, got {type(instance).__name__}")
        return errors  # remaining checks assume the type holds

    if "const" in schema and instance != schema["const"]:
        errors.append(f"{path}: expected const {schema['const']!r}, got {instance!r}")
    if "enum" in schema and instance not in schema["enum"]:
        errors.append(f"{path}: {instance!r} not in enum {schema['enum']}")

    if isinstance(instance, (int, float)) and not isinstance(instance, bool):
        if "minimum" in schema and instance < schema["minimum"]:
            errors.append(f"{path}: {instance} < minimum {schema['minimum']}")
        if "maximum" in schema and instance > schema["maximum"]:
            errors.append(f"{path}: {instance} > maximum {schema['maximum']}")

    if isinstance(instance, dict):
        for key in schema.get("required", []):
            if key not in instance:
                errors.append(f"{path}: missing required property '{key}'")
        props = schema.get("properties", {})
        for key, subschema in props.items():
            if key in instance:
                errors.extend(validate(instance[key], subschema, path=f"{path}.{key}", check_additional=check_additional))
        if check_additional and schema.get("additionalProperties") is False:
            for key in instance:
                if key not in props:
                    errors.append(f"{path}: unexpected property '{key}'")

    if isinstance(instance, list) and isinstance(schema.get("items"), dict):
        for i, item in enumerate(instance):
            errors.extend(validate(item, schema["items"], path=f"{path}[{i}]", check_additional=check_additional))

    return errors
