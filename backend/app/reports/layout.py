"""The reports' HTML: one stylesheet, a header with the group and the period, tables, and the footer
with the chain head. Every value goes through `esc`, so a name can never become markup."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from datetime import date, datetime
from html import escape

from ..voice.readback import format_rupees

CSS = """
@page { size: A4; margin: 16mm 14mm 18mm;
        @bottom-right { content: "Page " counter(page) " / " counter(pages); font-size: 8pt; color: #78716c; } }
body { font-family: 'Noto Sans', 'Noto Sans Devanagari', sans-serif; font-size: 10pt; color: #1c1917; }
h1 { font-size: 18pt; margin: 0; } h2 { font-size: 12pt; margin: 16pt 0 6pt; color: #065f46; }
.sub { color: #57534e; margin: 2pt 0 10pt; }
table { width: 100%; border-collapse: collapse; margin-bottom: 6pt; }
th, td { border-bottom: 0.5pt solid #d6d3d1; padding: 3pt 4pt; text-align: left; vertical-align: top; }
th { background: #f5f5f4; font-weight: 600; }
td.n, th.n { text-align: right; font-variant-numeric: tabular-nums; white-space: nowrap; }
tr.total td { font-weight: 700; border-top: 1pt solid #44403c; }
.box { border: 0.5pt solid #a8a29e; border-radius: 4pt; padding: 6pt 8pt; margin-top: 14pt; font-size: 8.5pt; }
.hash { font-family: monospace; word-break: break-all; }
"""


def esc(value: object) -> str:
    return escape("" if value is None else str(value))


def money(amount: int | None) -> str:
    return "" if amount is None else format_rupees(amount)


def day(d: date | datetime | None) -> str:
    return "" if d is None else d.strftime("%d-%m-%Y")


def table(headers: Sequence[str], rows: Iterable[Sequence[object]], *, numeric: Sequence[int] = (),
          total: Sequence[object] | None = None) -> str:
    """A table; columns in `numeric` are amounts already formatted, aligned right."""
    right = ' class="n"'

    def cells(values: Sequence[object], tag: str) -> str:
        return "".join(f"<{tag}{right if i in numeric else ''}>{esc(v)}</{tag}>" for i, v in enumerate(values))

    body = "".join(f"<tr>{cells(r, 'td')}</tr>" for r in rows)
    foot = f'<tr class="total">{cells(total, "td")}</tr>' if total is not None else ""
    return f"<table><thead><tr>{cells(headers, 'th')}</tr></thead><tbody>{body}{foot}</tbody></table>"


def section(title: str, body: str) -> str:
    return f"<h2>{esc(title)}</h2>{body}"


def page(*, title: str, group: str, subtitle: str, body: str, chain: tuple[int, str], made: datetime) -> str:
    seq, head = chain
    footer = (f'<div class="box">Hisaab ki jaanch: entry {seq} tak ka hash '
              f'<span class="hash">{esc(head)}</span>. Yeh kaagaz {esc(made.strftime("%d-%m-%Y %H:%M"))} '
              f'par bana. "Hisaab jaanchiye" se milaaiye.</div>')
    return (f'<!DOCTYPE html><html lang="hi"><head><meta charset="utf-8"><title>{esc(title)}</title>'
            f"<style>{CSS}</style></head><body><h1>{esc(title)}</h1>"
            f'<p class="sub">{esc(group)} · {esc(subtitle)}</p>{body}{footer}</body></html>')
