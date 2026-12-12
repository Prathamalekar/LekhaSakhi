"""`lokos_mapping`: the field map (mapping.yaml) and the one way a LokOS sheet is drawn from it.

An exporter gives rows as {field: value}; `render` puts each value under its LokOS label, in the
map's order, turns our values into LokOS's words through the map's value lists, and adds the
totals row. A field the map does not name, or a value outside a closed list, is refused, so
nothing leaves under a label nobody checked.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

from .xlsx import Cell, Sheet

MAPPING_FILE = Path(__file__).with_name("mapping.yaml")


@dataclass(frozen=True)
class Column:
    label: str
    field: str
    values: str | None
    source: str


@dataclass(frozen=True)
class SheetMap:
    key: str
    name: str
    source: str
    columns: tuple[Column, ...]
    total: tuple[str, ...] = ()
    title: str = ""
    subtitle: str = ""
    notes: tuple[str, ...] = ()

    @property
    def fields(self) -> tuple[str, ...]:
        return tuple(c.field for c in self.columns)


@dataclass(frozen=True)
class ValueList:
    source: str
    labels: dict[str, str]
    open: bool = False


@dataclass(frozen=True)
class Mapping:
    version: int
    checked_against: str
    date_format: str
    sources: dict[str, str]
    values: dict[str, ValueList]
    workbooks: dict[str, tuple[SheetMap, ...]]

    def sheet(self, workbook: str, key: str) -> SheetMap:
        for s in self.workbooks[workbook]:
            if s.key == key:
                return s
        raise KeyError(f"no sheet {key!r} in the {workbook!r} workbook")


class MappingError(ValueError):
    """The map is broken, or an export tried to send something the map does not name."""


def _load(raw: dict[str, Any]) -> Mapping:
    sources = {str(k): str(v) for k, v in raw["sources"].items()}
    values = {name: ValueList(str(v["source"]), {str(k): str(label) for k, label in v["map"].items()},
                              bool(v.get("open", False)))
              for name, v in raw["values"].items()}
    workbooks: dict[str, tuple[SheetMap, ...]] = {}
    for book, body in raw["workbooks"].items():
        sheets = []
        for s in body["sheets"]:
            columns = tuple(Column(str(c["label"]), str(c["field"]), c.get("values"), str(c.get("source", s["source"])))
                            for c in s["columns"])
            sheets.append(SheetMap(str(s["key"]), str(s["name"]), str(s["source"]), columns,
                                   tuple(s.get("total", ())), str(s.get("title", "")), str(s.get("subtitle", "")),
                                   tuple(s.get("notes", ()))))
        workbooks[str(book)] = tuple(sheets)
    mapping = Mapping(int(raw["version"]), str(raw["checked_against"]), str(raw["date_format"]), sources, values,
                      workbooks)
    check(mapping)
    return mapping


def check(mapping: Mapping) -> None:
    """Every sheet's labels and fields are unique; every source and value list it names exists;
    every total is one of its fields."""
    for vl in mapping.values.values():
        if vl.source not in mapping.sources:
            raise MappingError(f"unknown source {vl.source!r}")
    for book, sheets in mapping.workbooks.items():
        if len({s.key for s in sheets}) != len(sheets) or len({s.name for s in sheets}) != len(sheets):
            raise MappingError(f"{book}: sheet keys and names must be unique")
        for s in sheets:
            labels = [c.label for c in s.columns]
            if len(set(labels)) != len(labels) or len(set(s.fields)) != len(s.fields):
                raise MappingError(f"{book}/{s.key}: labels and fields must be unique")
            for c in s.columns:
                if c.source not in mapping.sources:
                    raise MappingError(f"{book}/{s.key}/{c.field}: unknown source {c.source!r}")
                if c.values is not None and c.values not in mapping.values:
                    raise MappingError(f"{book}/{s.key}/{c.field}: unknown value list {c.values!r}")
            if set(s.total) - set(s.fields):
                raise MappingError(f"{book}/{s.key}: totals {sorted(set(s.total) - set(s.fields))} are not fields")


@lru_cache(maxsize=1)
def lokos_mapping() -> Mapping:
    """`lokos_mapping`: the map, loaded once and checked."""
    return _load(yaml.safe_load(MAPPING_FILE.read_text(encoding="utf-8")))


def label_of(mapping: Mapping, list_name: str, value: str) -> str:
    vl = mapping.values[list_name]
    if value in vl.labels:
        return vl.labels[value]
    if vl.open:
        return value.replace("_", " ").title()
    raise MappingError(f"{value!r} is not in the LokOS list {list_name!r}")


def _cell(mapping: Mapping, column: Column, value: Any) -> Cell:
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        raise MappingError(f"{column.field}: say yes or no, not a bool")
    if isinstance(value, date):
        return value.strftime(mapping.date_format)
    if column.values is not None:
        return label_of(mapping, column.values, str(value))
    if isinstance(value, int):
        return value
    return str(value)


def render(mapping: Mapping, sheet_map: SheetMap, rows: list[dict[str, Any]], *,
           context: dict[str, str] | None = None) -> Sheet:
    """One sheet: title lines, the header of LokOS labels, a row per record and a totals row."""
    context = context or {}
    sheet = Sheet(sheet_map.name)
    width = len(sheet_map.columns)
    for line in (sheet_map.title, sheet_map.subtitle):
        if line:
            sheet.add([line.format(**context)] + [None] * (width - 1), bold=True)
    sheet.add([c.label for c in sheet_map.columns], bold=True)
    for row in rows:
        unmapped = set(row) - set(sheet_map.fields)
        if unmapped:
            raise MappingError(f"{sheet_map.key}: fields not in the LokOS map: {sorted(unmapped)}")
        sheet.add([_cell(mapping, c, row.get(c.field)) for c in sheet_map.columns])
    if sheet_map.total:
        totals: list[Cell] = []
        for i, c in enumerate(sheet_map.columns):
            if c.field in sheet_map.total:
                totals.append(sum(int(r.get(c.field) or 0) for r in rows))
            else:
                totals.append("Total" if i == 0 else None)
        sheet.add(totals, bold=True)
    for note in sheet_map.notes:
        sheet.add([note.format(**context)] + [None] * (width - 1))
    sheet.widths = [max(10, min(40, len(c.label) + 2)) for c in sheet_map.columns]
    return sheet
