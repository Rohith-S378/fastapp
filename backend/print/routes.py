from collections.abc import Callable
from dataclasses import dataclass

from fastapi import APIRouter, Depends, HTTPException, Response

from .card_generator import generate_card
from .sticker_generator import generate_stickers


@dataclass(frozen=True)
class ApprovedPrintData:
    plan: dict
    labels: dict[str, tuple[str, str]]


def print_router(load_authorized_approval: Callable[..., ApprovedPrintData]) -> APIRouter:
    """Bind exports to the application's approval lookup and authorization checks."""
    router = APIRouter(prefix="/api/rx/{rx_id}/pdf")

    @router.get("/card", response_class=Response)
    def card(data: ApprovedPrintData = Depends(load_authorized_approval)):
        try:
            pdf = generate_card(data.plan)
        except (KeyError, TypeError, ValueError) as error:
            raise HTTPException(422, "Approved plan cannot be rendered as a pictogram card") from error
        return download(pdf, "maatra-card.pdf")

    @router.get("/stickers", response_class=Response)
    def stickers(data: ApprovedPrintData = Depends(load_authorized_approval)):
        try:
            pdf = generate_stickers(data.plan, data.labels)
        except (KeyError, TypeError, ValueError) as error:
            raise HTTPException(422, "Approved plan cannot be rendered as a sticker sheet") from error
        return download(pdf, "maatra-stickers.pdf")

    return router


def download(pdf: bytes, filename: str) -> Response:
    return Response(pdf, media_type="application/pdf", headers={
        "Cache-Control": "no-store",
        "Content-Disposition": f'attachment; filename="{filename}"',
    })
