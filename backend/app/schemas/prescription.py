from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictInt
from typing import Annotated, Optional, List, Literal
from uuid import UUID

from scripts.ai.triage_secondary import AdaptionTriage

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


UploadStatus = Literal["success", "flagged_conflict", "flagged_out_of_scope", "needs_manual_review"]


class UploadResponse(BaseModel):
    rx_id: str
    upload_id: str
    claim_token: str
    patient_token: str
    status: Literal["success", "flagged_conflict", "rejected_out_of_scope"]
    extracted_medicines: list[dict] = Field(default_factory=list, max_length=0)
    safety_warnings: list[str]
    requires_pharmacist_review: bool = True


class PrescriptionStatusResponse(BaseModel):
    rx_id: str
    status: Literal["pending_review", "rejected", "signed"]
    signed_plan: dict | None = None


class PharmacistClaimRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    rx_id: UUID
    claim_token: str = Field(min_length=32, max_length=128)


class PharmacistClaimMedicine(BaseModel):
    model_config = ConfigDict(extra="forbid")
    row_number: int = Field(ge=1)
    name: str | None = None
    brand: str | None = None
    catalog_id: str | None = None
    crop_base64: str | None
    triage_flags: list[str]
    adaption_triage: AdaptionTriage


class BlindClaimMedicine(PharmacistClaimMedicine):
    requires_blind_entry: Literal[True]


class PrintedClaimMedicine(PharmacistClaimMedicine):
    requires_blind_entry: Literal[False]
    raw_pattern: str | None = None
    raw_frequency: str | None = None
    food_rule: str | None = None
    duration_days: int | None = None


class PharmacistClaimResponse(BaseModel):
    rx_id: str
    status: Literal["claimed"]
    upload_status: UploadStatus | Literal["rejected_out_of_scope"]
    is_handwritten: bool
    medicines: list[Annotated[BlindClaimMedicine | PrintedClaimMedicine, Field(discriminator="requires_blind_entry")]]
    review_flags: list[str] = Field(default_factory=list)
    review_image_base64: str | None = None


class SlotAnchor(BaseModel):
    model_config = ConfigDict(extra="forbid")
    scheduled_time: str = Field(pattern=r"^([01][0-9]|2[0-3]):[0-5][0-9]$")
    grace_minutes: StrictInt = Field(ge=0, le=1440)
    quantity: StrictInt | None = Field(default=None, ge=1, le=2)


class ApprovalRow(BaseModel):
    model_config = ConfigDict(extra="forbid")
    row_number: StrictInt = Field(ge=1)
    catalog_id: str = Field(min_length=1, max_length=64)
    frequency: str = Field(min_length=1, max_length=64)
    food_rule: Literal["before_food", "after_food", "anytime"]
    duration_days: StrictInt = Field(ge=1)
    dispensed_quantity: StrictInt = Field(ge=0)
    confirmed: StrictBool
    high_risk: StrictBool
    slot_anchors: dict[Literal["morning", "afternoon", "night", "bedtime"], SlotAnchor] = Field(min_length=1)


class PharmacistApprovalRequest(PharmacistClaimRequest):
    medicine_count: StrictInt = Field(ge=1)
    medicines: list[ApprovalRow] = Field(min_length=1, max_length=30)
    action: Literal["approved"] = "approved"
    pharmacist_id: str | None = None


class PharmacistReviewDecision(PharmacistClaimRequest):
    action: Literal["rejected", "needs_clarification"]
    # Accept the approval-shaped body used by older clients.
    medicine_count: StrictInt | None = Field(default=None, ge=1)
    medicines: list[ApprovalRow] | None = Field(default=None, max_length=30)
    pharmacist_id: str | None = None


class DispensingSurplus(BaseModel):
    row_number: int
    required: int
    dispensed: int


class PharmacistApprovalResponse(BaseModel):
    status: Literal["approved"]
    raw_payload: str
    signature: str
    surplus: list[DispensingSurplus]


class PharmacistDecisionResponse(BaseModel):
    status: Literal["rejected", "needs_clarification"]
