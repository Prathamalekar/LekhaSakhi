"""trust's response shapes, made from its own classes (core.shapes). A flag's and a data
request's detail is sent as an object, not the stored JSON text."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel

from ..approvals.schemas import ProposalOut
from ..core.shapes import model_of
from ..schemas import PhraseOut
from .anchor import DayRoot
from .models import DataRequest, Dispute, TrustFlag

FlagOut = model_of("FlagOut", TrustFlag, exclude=("detail",), detail=dict[str, Any], line=PhraseOut)
DisputeOut = model_of("DisputeOut", Dispute)
DataRequestOut = model_of("DataRequestOut", DataRequest, exclude=("detail",), detail=dict[str, Any])
DayRootOut = model_of("DayRootOut", DayRoot)


class DisputeAnswerOut(BaseModel):
    dispute: DisputeOut                         # type: ignore[valid-type]
    line: PhraseOut
    proposal: ProposalOut | None = None


class DataRequestAnswerOut(BaseModel):
    request: DataRequestOut                     # type: ignore[valid-type]
    line: PhraseOut
    data: dict[str, Any] | None = None          # access: everything kept about her
    proposal: ProposalOut | None = None         # erasure: what two office bearers sign
