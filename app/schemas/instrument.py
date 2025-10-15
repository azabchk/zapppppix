"""Pydantic models for tradeable instruments."""

from pydantic import BaseModel, Field


class InstrumentRequest(BaseModel):
    """Payload for creating a new instrument via the admin API."""

    ticker: str = Field(..., pattern=r"^[A-Z]{2,10}$", description="Instrument ticker symbol")
    name: str = Field(..., min_length=1, max_length=64, description="Human friendly name")


class InstrumentResponse(BaseModel):
    """Representation of an instrument returned from the API."""

    ticker: str
    name: str