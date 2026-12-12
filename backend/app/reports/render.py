"""HTML to PDF with WeasyPrint. Loaded only when a PDF is made: it needs Pango, which the Docker
image has and a developer's laptop may not; without it the route says so instead of failing.
WeasyPrint is imported only once Pango is found: a failed import half-loads native libraries."""

from __future__ import annotations

import logging
from ctypes.util import find_library
from functools import lru_cache

from ..core.errors import api_error


@lru_cache(maxsize=1)
def pdf_ready() -> bool:
    if find_library("pango-1.0") is None:
        return False
    try:
        import weasyprint  # noqa: F401
    except (ImportError, OSError):
        return False
    logging.getLogger("fontTools").setLevel(logging.WARNING)      # a line per font subset otherwise
    return True


def render_pdf(html: str) -> bytes:
    """The PDF of one page of our own HTML (built by reports.layout from escaped values only)."""
    if not pdf_ready():
        raise api_error("pdf_not_running", "report_pdf_not_running", 503)
    from weasyprint import HTML

    return HTML(string=html).write_pdf()
