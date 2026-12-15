from pydantic import BaseModel, Field
from typing import Optional, List, Literal
from uuid import UUID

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
    raw_instructions: Optional[str] = None

    food_rule: Optional[str] = None

    duration_days: Optional[int] = Field(
        default=None,
        ge=1
    )

    bounding_boxes: List[BoundingBox] = Field(
        default_factory=list
    )

class PrescriptionExtraction(BaseModel):
    is_prescription: bool = True
    is_handwritten: bool = True
    medicines: List[MedicineExtraction] = Field(
        default_factory=list
    )


class GeminiRxExtraction(PrescriptionExtraction):
    is_prescription: bool = Field()
    is_handwritten: bool = Field()
    medicines: List[MedicineExtraction] = Field(max_length=30)


class UploadResponse(BaseModel):
    rx_id: str
    upload_id: str
    claim_token: str
    status: Literal["success", "flagged_conflict", "rejected_out_of_scope"]
    extracted_medicines: list[dict] = Field(default_factory=list, max_length=0)
    safety_warnings: list[str]
    requires_pharmacist_review: bool = True


class PrescriptionStatusResponse(BaseModel):
    rx_id: str
    status: Literal["pending_review", "rejected", "signed"]
    signed_plan: dict | None = None


class PharmacistClaimRequest(BaseModel):
    rx_id: UUID
    claim_token: str = Field(min_length=32, max_length=128)


class PharmacistClaimMedicine(MedicineExtraction):
    catalog_id: str | None = None
    crop_base64: str | None = None
    triage_flags: list[str] = Field(default_factory=list)
    requires_blind_entry: bool


class PharmacistClaimResponse(BaseModel):
    rx_id: str
    status: Literal["claimed"]
    upload_status: Literal["success", "flagged_conflict", "rejected_out_of_scope"]
    is_handwritten: bool
    medicines: list[PharmacistClaimMedicine]
