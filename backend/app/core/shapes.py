"""Response models made from the classes the code already returns, so the API's types (and the
app's generated client) follow them: a dataclass, a table model or a pydantic model, with some
fields left out and some added.

    BookOut = model_of("BookOut", Book, total_in=int, total_out=int)

Every field is required unless it is given as a (type, default) pair.
"""

from __future__ import annotations

from dataclasses import fields as dataclass_fields, is_dataclass
from typing import Any, get_type_hints

from pydantic import BaseModel, create_model


def model_of(name: str, source: type, *, exclude: tuple[str, ...] = (), doc: str = "",
             base: type[BaseModel] | None = None, **extra: Any) -> type[BaseModel]:
    specs: dict[str, Any] = {}
    if is_dataclass(source):
        hints = get_type_hints(source)
        for f in dataclass_fields(source):
            if f.name not in exclude:
                specs[f.name] = (hints[f.name], ...)
    else:
        for field_name, info in source.model_fields.items():
            if field_name not in exclude:
                specs[field_name] = (info.annotation, ...)
    for field_name, spec in extra.items():
        specs[field_name] = spec if isinstance(spec, tuple) else (spec, ...)
    if base is not None:
        return create_model(name, __base__=base, __doc__=doc or source.__doc__, **specs)  # type: ignore[call-overload]
    return create_model(name, __doc__=doc or source.__doc__, **specs)  # type: ignore[call-overload]
