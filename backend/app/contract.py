"""The API contract: /api/v1's OpenAPI document, which the app's client is generated from.

    python -m app.contract             # writes frontend/src/api/openapi.json
    cd frontend && npm run api:types   # writes frontend/src/api/schema.d.ts from it
    python -m app.contract --appendix  # prints docs/ANDROID_APP.md's Appendix A tables

A test fails when the committed document and the server disagree, and CI fails when the
generated types and the document disagree, so the app never calls a route by an old shape.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

DOCUMENT = Path(__file__).resolve().parents[2] / "frontend" / "src" / "api" / "openapi.json"


def document() -> str:
    """The OpenAPI document as stable text: keys sorted, so a diff shows only real changes."""
    from .core.settings import Settings
    from .main import create_app

    spec = create_app(Settings()).openapi()
    return json.dumps(spec, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


# ---- Appendix A of docs/ANDROID_APP.md: every operation, who may call it, what it takes and gives

PREFIX = "/api/v1"
SCALARS = {"string": "str", "integer": "int", "boolean": "bool", "number": "number", "null": "null"}


def _type(schema: dict) -> str:
    if "$ref" in schema:
        return schema["$ref"].rsplit("/", 1)[-1]
    if "enum" in schema:
        return "|".join(str(v) for v in schema["enum"])
    if "anyOf" in schema:
        return " | ".join(_type(s) for s in schema["anyOf"])
    kind = schema.get("type")
    if kind == "array":
        items = schema.get("items")
        if isinstance(items, dict):
            return _type(items) + "[]"
        return "[" + ", ".join(_type(s) for s in schema.get("prefixItems", [])) + "]"
    if kind == "object":
        extra = schema.get("additionalProperties")
        return f"{{[key]: {_type(extra)}}}" if isinstance(extra, dict) else "object"
    return SCALARS.get(kind or "", "any")


def _fields(schema: dict) -> str:
    required = set(schema.get("required", []))
    return ", ".join(f"{name}{'' if name in required else '?'}: {_type(field)}"
                     for name, field in schema.get("properties", {}).items())


def _body(op: dict, components: dict) -> str:
    content = op.get("requestBody", {}).get("content", {})
    if "application/json" in content:
        schema = content["application/json"]["schema"]
        name = _type(schema)
        model = components.get(name)
        return f"`{name}` {{{_fields(model)}}}" if model else name
    if "multipart/form-data" in content:
        name = _type(content["multipart/form-data"]["schema"])
        return "multipart: " + _fields(components.get(name, {}))
    return ""


def _returns(op: dict) -> str:
    for status in ("200", "201", "204"):
        answer = op["responses"].get(status)
        if answer is None:
            continue
        if status == "204":
            return "nothing (204)"
        content = answer.get("content", {})
        schema = content.get("application/json", {}).get("schema")
        if schema:
            return _type(schema)
        if content:
            return "file: " + ", ".join(content)
        return "file"
    return ""


def _who(method: str, path: str) -> str:
    from .routes.access import ADMIN, RULES, SIGNED_IN

    rule = RULES.get(f"{method} {path[len(PREFIX):]}")
    if rule is None:
        return "no token (open)"
    if rule.action == SIGNED_IN:
        return "signed in"
    if rule.action == ADMIN:
        return "admin (local only)"
    return rule.action + (" or her own" if rule.own else "")


def appendix() -> str:
    spec = json.loads(document())
    components = spec.get("components", {}).get("schemas", {})
    by_module: dict[str, list[str]] = {}
    for path, ops in spec["paths"].items():
        for method, op in ops.items():
            module = "sign_in" if op["operationId"].startswith("sign_in_") else op["operationId"].split("_", 1)[0]
            query = ", ".join(p["name"] + ("" if p.get("required") else "?")
                              for p in op.get("parameters", []) if p["in"] == "query")
            flag = " (deprecated)" if op.get("deprecated") else ""
            cells = [f"`{method.upper()} {path}`{flag}", _who(method.upper(), path), query, _body(op, components),
                     _returns(op)]
            by_module.setdefault(module, []).append("| " + " | ".join(c.replace("|", "\\|") for c in cells) + " |")
    out = []
    for module in sorted(by_module):
        out += [f"### `routes/{module}.py`", "", "| Method and path | Who | Query | Body | Returns |",
                "| --- | --- | --- | --- | --- |", *sorted(by_module[module]), ""]
    return "\n".join(out)


def main() -> int:
    if "--appendix" in sys.argv[1:]:
        print(appendix())
        return 0
    DOCUMENT.write_text(document(), encoding="utf-8")
    print(f"wrote {DOCUMENT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
