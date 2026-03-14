"""Tabular response schemas for contract-first data APIs."""

from pydantic import BaseModel, Field


class TabularResponse(BaseModel):
    """Standard tabular JSON payload for new APIs.

    Attributes:
        columns: Ordered column names.
        data: 2D row-major data.
        meta: Auxiliary metadata.
    """

    columns: list[str] = Field(default_factory=list)
    data: list[list] = Field(default_factory=list)
    meta: dict = Field(default_factory=dict)
