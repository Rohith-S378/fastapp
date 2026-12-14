from pydantic import BaseModel, Field
from typing import Optional, List, Literal

class BoundingBox(BaseModel):
    ymin: int = Field(ge = 0, le = 1000)
    xmin: int = Field(ge = 0, le = 1000)

    ymax: int = Field(ge = 0, le = 1000)
    xmax: int = Field(ge = 0, le = 1000)

class MedicineExtraction(BaseModel):
    name: Optional[str] = None

    brand: Optional[str] = None

    strength: Optional[str] = None

    form: Literal[
        "tablet",
        "capsule",
        "syrup",
        "other",
        "unknown"
    ] = "unknown"

    raw_pattern: Optional[str] = None

    raw_frequency: Optional[str] = None

    food_rule: Optional[str] = None

    duration_days: Optional[int] = Field(
        default=None,
        ge=1
    )

    bounding_boxes: List[BoundingBox] = Field(
        default_factory=list
    )

class PrescriptionExtraction(BaseModel):
    medicines: List[MedicineExtraction] = Field(
        default_factory=list
    )