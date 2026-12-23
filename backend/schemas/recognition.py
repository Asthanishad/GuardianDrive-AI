"""
Recognition Result Pydantic Schemas for GuardianDrive AI.
"""

from typing import Literal
from pydantic import BaseModel, Field


class FaceBoundingBox(BaseModel):
    x: int
    y: int
    width: int
    height: int
    confidence: float


class MatchedDriver(BaseModel):
    id: str
    name: str
    similarity: float
    match_tier: Literal["AUTHORIZED", "UNCERTAIN", "UNKNOWN"]


class RecognitionResult(BaseModel):
    status: Literal["authorized", "unknown", "uncertain", "no_face", "multiple_faces"]
    driver: MatchedDriver | None = None
    face_boxes: list[FaceBoundingBox] = Field(default_factory=list)
    face_count: int
    thresholds: dict[str, float]
    explanation: str
    timestamp: float
