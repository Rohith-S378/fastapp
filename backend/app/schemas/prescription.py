from typing import Literal, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class BoundingBox(BaseModel):
    ymin: int = Field(ge=0, le=1000)
    xmin: int = Field(ge=0, le=1000)
    ymax: int = Field(ge=0, le=1000)
    xmax: int = Field(ge=0, le=1000)


class MedicineExtraction(BaseModel):
    name: Optional[str] = None

    brand: Optional[str] = None

    strength: Optional[str] = None

    form: Literal["tablet", "capsule", "syrup", "other", "unknown"] = "unknown"
    raw_pattern: Optional[str] = None
    raw_frequency: Optional[str] = None
    raw_instructions: Optional[str] = None
    food_rule: Optional[str] = None
    duration_days: Optional[int] = Field(default=None, ge=1)
    bounding_boxes: list[BoundingBox] = Field(default_factory=list)


class PrescriptionExtraction(BaseModel):
    is_prescription: bool = True
    is_handwritten: bool = True
    medicines: list[MedicineExtraction] = Field(default_factory=list)


class GeminiRxExtraction(PrescriptionExtraction):
    is_prescription: bool = Field()
    is_handwritten: bool = Field()
    medicines: list[MedicineExtraction] = Field(max_length=30)


class UploadResponse(BaseModel):
    rx_id: str
    upload_id: str
    claim_token: str
    status: Literal["success", "flagged_conflict", "rejected_out_of_scope"]
    extracted_medicines: list[dict] = Field(default_factory=list, max_length=0)
    safety_warnings: list[str]
    requires_pharmacist_review: bool = True


class SignedPlanEnvelope(BaseModel):
    model_config = ConfigDict(extra="forbid")

    raw_payload: str = Field(min_length=1)
    signature: str = Field(pattern=r"^[a-fA-F0-9]{128}$")


class PrescriptionStatusResponse(BaseModel):
    rx_id: str
    status: Literal["pending_review", "rejected", "signed"]
    signed_plan: "SignedPlanEnvelope | None" = None


class PharmacistClaimRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rx_id: UUID
    claim_token: str = Field(min_length=32, max_length=128, pattern=r"^[A-Za-z0-9_-]+$")


class PharmacistClaimMedicine(MedicineExtraction):
    row_number: int = Field(ge=1)
    catalog_id: str | None = None
    crop_base64: str | None = None
    triage_flags: list[str] = Field(default_factory=list)
    requires_blind_entry: bool


class PharmacistClaimResponse(BaseModel):
    rx_id: str
    status: Literal["claimed"]
    upload_status: Literal["success"]
    is_handwritten: bool
    medicines: list[PharmacistClaimMedicine]


class SlotAnchor(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scheduled_time: str = Field(pattern=r"^([01][0-9]|2[0-3]):[0-5][0-9]$")
    grace_minutes: int = Field(ge=0, le=1440)
    quantity: int = Field(ge=1, le=2)


ScheduleSlot = Literal["morning", "afternoon", "night", "bedtime"]


class PharmacistApprovalRow(BaseModel):
    model_config = ConfigDict(extra="forbid")

    row_number: int = Field(ge=1)
    catalog_id: str = Field(min_length=1, max_length=64)
    frequency: Literal["OD", "BD", "TDS", "HS"]
    food_rule: Literal["before_food", "after_food", "anytime"]
    duration_days: int = Field(ge=1, le=365)
    dispensed_quantity: int = Field(ge=0, le=10000)
    confirmed: Literal[True]
    high_risk: bool
    slot_anchors: dict[ScheduleSlot, SlotAnchor] = Field(min_length=1, max_length=4)


class PharmacistApprovalRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rx_id: UUID
    claim_token: str = Field(min_length=32, max_length=128, pattern=r"^[A-Za-z0-9_-]+$")
    medicine_count: int = Field(ge=1, le=5)
    medicines: list[PharmacistApprovalRow] = Field(min_length=1, max_length=5)


class QuantityNote(BaseModel):
    row_number: int
    expected_quantity: int
    dispensed_quantity: int
    surplus_quantity: int
    note: str


class PharmacistApprovalResponse(BaseModel):
    rx_id: str
    status: Literal["signed"]
    signed_plan: SignedPlanEnvelope
    quantity_notes: list[QuantityNote]
